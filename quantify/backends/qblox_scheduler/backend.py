# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Direct construction backend for ``qblox-scheduler``.

Builds a ``TimeableSchedule`` directly from the compiled quantify schedule data.
"""

from __future__ import annotations

from copy import deepcopy
import logging
from typing import TYPE_CHECKING, Any, Literal
from uuid import uuid4
import warnings

from pydantic import TypeAdapter, ValidationError

from quantify.backends.graph_compilation import (
    CompilationConfig,  # noqa: TC001
)
from quantify.backends.qblox_scheduler import COMPONENT_NAME
from quantify.schedules.schedule import Schedulable
from quantify.schedules.schedule import Schedule as QSchedule

if TYPE_CHECKING:
    from qblox_scheduler import Schedule as TimeableSchedule

logger = logging.getLogger(__name__)

# qblox_scheduler's compile_long_pulses_to_awg_offsets only recognizes its own
# pulse wf_funcs, so this remaps the equivalent quantify pulse shapes. Unrecognized
# keys warn and are dropped -- qblox_scheduler's pulse factories have no slot for them.
_QBLOX_SCHEDULER_LONG_PULSE_REMAP: dict[str, tuple[str, dict[str, str]]] = {
    "quantify.waveforms.square": (
        "qblox_scheduler.waveforms.square",
        {
            "amp": "amplitude",
            "duration": "duration",
            "port": "port",
            "clock": "clock",
            "t0": "t0",
            "reference_magnitude": "reference_magnitude",
        },
    ),
}


def _translate_pulse_info_for_qblox_scheduler(
    pulse_info: dict[str, Any],
) -> dict[str, Any]:
    """Remap a quantify pulse_info dict to its qblox_scheduler equivalent, if known."""
    remap = _QBLOX_SCHEDULER_LONG_PULSE_REMAP.get(pulse_info.get("wf_func", ""))
    if remap is None:
        return pulse_info
    new_wf_func, key_map = remap
    unknown_keys = pulse_info.keys() - key_map.keys() - {"wf_func"}
    if unknown_keys:
        warnings.warn(
            f"Cannot translate {sorted(unknown_keys)} to {new_wf_func!r}: "
            f"qblox_scheduler does not support these arguments. They will be dropped.",
            RuntimeWarning,
        )
    translated = {
        new_key: pulse_info[old_key]
        for old_key, new_key in key_map.items()
        if old_key in pulse_info
    }
    translated["wf_func"] = new_wf_func
    return translated


def _resolve_ref(
    ref: str,
    ref_pt: Literal["start", "center", "end"] | None,
    renamed: dict[str, str],
    flattened: dict[str, tuple[str, str]],
) -> str:
    """
    Point a reference at the right child once its target has been flattened away.

    Once a subschedule is flattened, a reference to it must point at one of its
    children instead: the first one (``ref_pt="start"``) or the one that
    finishes last (``ref_pt="end"``). By the time this runs, ``ref_pt`` is
    normally already set by the device-layer timing pass ("end" under ASAP,
    "start" under ALAP); ``None`` is treated as the ASAP default ("end").

    ``ref_pt="center"`` is rejected: no single child spans the whole
    subschedule, so resolving it to an edge would silently mistime the
    referring operation (e.g. 0.5 us late for a subschedule of two back-to-back
    1 us pulses).
    """
    if ref not in flattened:
        return renamed.get(ref, ref)

    start_key, end_key = flattened[ref]
    if ref_pt == "start":
        return start_key
    if ref_pt is None or ref_pt == "end":
        return end_key
    raise NotImplementedError(
        f'ref_pt="{ref_pt}" is not supported for a reference to a sub-schedule by'
        " the qblox-scheduler backend, because the sub-schedule is flattened and no"
        ' single inner operation spans it. Use ref_pt="start" or ref_pt="end".'
    )


def _subschedule_edges(
    inserted: list[str],
    schedulable_info: dict[str, Schedulable],
    durations: dict[str, float],
) -> tuple[str, str]:
    """
    Find the first-starting and last-finishing child of a flattened subschedule.

    Multiplexed children all start together but can have different durations,
    so the last-inserted child isn't necessarily the last to finish.
    """
    if not all("abs_time" in schedulable_info[key] for key in inserted):
        # Without absolute timing the finishing order of the children is unknown,
        # so insertion order is all that is left. This is the behaviour this
        # function exists to replace: an "end" reference resolves to the last
        # inserted child, which is not necessarily the last one to finish.
        logger.warning(
            "Flattening sub-schedule with %d children that have no absolute timing;"
            " falling back to insertion order. A reference to the end of this"
            " sub-schedule may resolve to a child that is not the last to finish."
            " Determine absolute timing before building the timeable schedule to"
            " avoid this.",
            len(inserted),
        )
        return inserted[0], inserted[-1]

    start_key = min(inserted, key=lambda key: schedulable_info[key]["abs_time"])
    end_key = max(
        inserted,
        key=lambda key: schedulable_info[key]["abs_time"] + durations.get(key, 0.0),
    )
    return start_key, end_key


def _extract_schedule_info(  # noqa: PLR0913
    compiled_sched_data: QSchedule | dict[str, Any],
    schedulable_info: dict[str, Schedulable],
    resources_info: dict[str, Any],
    operation_info: dict[str, Any],
    renamed: dict[str, str] | None = None,
    flattened: dict[str, tuple[str, str]] | None = None,
    durations: dict[str, float] | None = None,
) -> tuple[dict[str, Schedulable], dict[str, Any], dict[str, Any]]:
    """
    Flatten a compiled schedule into schedulables, resources and operations.

    Recurses into subschedules to unwrap multiplexed operations, merging
    everything into the three accumulator dicts passed in, and remaps any
    reference that pointed at a now-flattened subschedule via ``_resolve_ref``.
    """
    # create store for renamed sched_id
    if renamed is None:
        renamed = {}
    # subschedule sched_id -> (start child, end child) it was flattened into
    if flattened is None:
        flattened = {}
    # schedulable id -> duration of its operation, used to find the end child
    if durations is None:
        durations = {}

    # merge resources
    resources_info.update(compiled_sched_data["resource_dict"])

    for sched_id, sched_data in compiled_sched_data["schedulables"].items():
        op_id = sched_data.get("operation_id")
        op = compiled_sched_data["operation_dict"].get(op_id)

        # ref_schedulable of subschedule
        schedulable_tc = sched_data["timing_constraints"][0]

        # unwrap subschedules
        if isinstance(op, QSchedule):
            operation_sched_id = sched_id

            # track insertion boundary before recursion
            before_keys = list(schedulable_info.keys())

            _extract_schedule_info(
                op.data,
                schedulable_info,
                resources_info,
                operation_info,
                renamed,
                flattened,
                durations,
            )

            # keys added by this unwrapped subschedule, in insertion order
            inserted = list(schedulable_info.keys())[len(before_keys) :]
            if not inserted:
                raise ValueError(
                    f"Flattening subschedule '{operation_sched_id}'"
                    f" produced no schedulables."
                )

            # first unwrapped schedulable inherits subschedule
            # ref_schedulable and timing constraints
            first_tc = schedulable_info[inserted[0]]["timing_constraints"][0]
            if schedulable_tc.ref_schedulable is not None:
                # The subschedule's own ref may point at a sibling subschedule that
                # was already flattened. Without resolving it, a multiplexed
                # operation (e.g. multi-element Reset/Measure) leaves a dangling ref
                # that later fails the index lookup in build_timeable_schedule.
                first_tc.ref_schedulable = _resolve_ref(
                    schedulable_tc.ref_schedulable,
                    schedulable_tc.ref_pt,
                    renamed,
                    flattened,
                )
            first_tc.ref_pt = schedulable_tc.ref_pt
            first_tc.ref_pt_new = schedulable_tc.ref_pt_new
            first_tc.rel_time = schedulable_tc.rel_time

            # external refs to the subschedule node resolve to the child holding
            # the referenced edge of the subschedule
            flattened[operation_sched_id] = _subschedule_edges(
                inserted, schedulable_info, durations
            )

            # child-only abs_time shift by parent's abs_time
            parent_abs_time = sched_data.get("abs_time", 0.0)
            for k in inserted:
                child_abs = schedulable_info[k].get("abs_time", 0.0)
                schedulable_info[k]["abs_time"] = child_abs + parent_abs_time

            continue

        # deepcopy so compiled_sched_data is untouched
        schedule_id = sched_id
        schedule_data = deepcopy(sched_data)
        op_data = deepcopy(op.data)

        # remap timing ref on copied sched_data only
        tc = schedule_data["timing_constraints"][0]
        if tc.ref_schedulable is not None:
            tc.ref_schedulable = _resolve_ref(
                tc.ref_schedulable, tc.ref_pt, renamed, flattened
            )

        # rename on collision, store mapping
        if schedule_id in schedulable_info:
            new_id = str(uuid4())
            renamed[schedule_id] = new_id
            schedule_id = new_id
            schedule_data["name"] = new_id
            schedule_data["label"] = new_id

        # store copied data
        schedulable_info[schedule_id] = schedule_data
        operation_info[op_id] = op_data
        if "abs_time" in schedule_data:
            # Only meaningful once absolute timing has been determined; an
            # untimed control-flow operation has no duration yet.
            durations[schedule_id] = op.duration

    return schedulable_info, resources_info, operation_info


def build_timeable_schedule(
    comp_sched_data: QSchedule | dict[str, Any],
) -> TimeableSchedule:
    """Build a qblox-scheduler ``TimeableSchedule`` from compiled schedule data."""

    from qblox_scheduler import Schedule as TimeableSchedule  # noqa: PLC0415
    from qblox_scheduler.enums import BinMode as QbloxBinMode  # noqa: PLC0415
    from qblox_scheduler.operations.control_flow_library import (  # noqa: PLC0415
        LoopOperation as QBSLoopOperation,
    )
    from qblox_scheduler.operations.operation import (  # noqa: PLC0415
        Operation as QBSOperation,
    )

    schedulable_info, resources_info, operation_info = _extract_schedule_info(
        compiled_sched_data=comp_sched_data,
        schedulable_info={},
        resources_info={},
        operation_info={},
    )
    # building a timeable schedule from above information
    timeable_schedule = TimeableSchedule(
        comp_sched_data["name"],
        repetitions=comp_sched_data["repetitions"],
    )
    # Quantify stores N scheduled instances pointing to M unique operations (N >= M).
    # QBS TimeableSchedule does NOT deduplicate: every add() creates one schedulable.
    # So we must call add() N times (once per instance), not M times (per unique op).
    # We look up op_data from operation_info by op_id for each instance.
    #
    # Example for a 21-point frequency sweep (4 ops/point = 84 schedulables):
    #   operation_dict: { hash_A: IdlePulse, hash_B: SquarePulse, ... }  <- ~44 unique
    #   schedulables:   { "inst_0": {op_id: hash_A}, "inst_1": {op_id: hash_B} } <- 84
    #   → we loop over schedulables (84 iters), not operation_dict (44 iters)
    for schedulable_entry in schedulable_info.values():
        op_id = str(schedulable_entry.get("operation_id"))
        operation = operation_info[op_id]

        # Control-flow operations carry their payload in control_flow_info, not
        # pulse_info/acquisition_info. Translate them into the qblox-scheduler
        # equivalent; otherwise they would become empty operations and later fail
        # circuit-to-device with KeyError 'device_elements'.
        control_flow_info = operation.get("control_flow_info")
        if control_flow_info:
            if "repetitions" not in control_flow_info:
                raise NotImplementedError(
                    f"Control flow operation '{operation['name']}' is not supported"
                    " by the qblox-scheduler backend."
                )
            timeable_schedule.add(
                QBSLoopOperation(
                    body=build_timeable_schedule(control_flow_info["body"]),
                    repetitions=control_flow_info["repetitions"],
                    t0=control_flow_info.get("t0", 0.0),
                )
            )
            continue

        qbs_op = QBSOperation(operation["name"])
        # as required by QBS, we now insist that there is only one pulse info
        # entry per operation
        pulse_info = operation.get("pulse_info", {})
        if pulse_info:
            if len(pulse_info) != 1:
                raise ValueError(
                    "Pulse information is limited to one entry for QBlox Scheduler "
                    f"backend per Operation. Operation '{operation['name']}' contains "
                    f"{len(pulse_info)} pulses."
                )
            qbs_op["pulse_info"] = _translate_pulse_info_for_qblox_scheduler(
                operation["pulse_info"][0]
            )
        acquisition_info = operation.get("acquisition_info", {})
        if acquisition_info:
            if len(acquisition_info) != 1:
                raise ValueError(
                    "Acquisition info limited to one entry for QBlox Scheduler backend "
                    f"per Operation. Operation '{operation['name']}' contains "
                    f"{len(acquisition_info)} acquisitions."
                )
            operation_acquisition_info = operation["acquisition_info"][0]
            if (
                "average" in operation_acquisition_info["bin_mode"]
                and "Trace" not in operation_acquisition_info["protocol"]
            ):
                operation_acquisition_info["bin_mode"] = QbloxBinMode.AVERAGE_APPEND
            qbs_op["acquisition_info"] = operation_acquisition_info

        timeable_schedule.add(qbs_op)

    # adding clock resources -> directly passing in the dict from quantify compiled
    # sched cause these entries are purely strings
    # maybe QBS under the hood does some weird importing python api from string
    timeable_schedule.data["resource_dict"] = resources_info

    # add index to ref_schedulabes from extracted schedule info

    for item in schedulable_info.values():
        item["index_of_ref_schedulable"] = None

    for item in schedulable_info.values():
        if len(item["timing_constraints"]) != 1:
            raise ValueError("Only one timing constraints entry is permitted")
        ref_schedulable = item["timing_constraints"][0].ref_schedulable
        if ref_schedulable is not None:
            item["index_of_ref_schedulable"] = list(schedulable_info).index(
                ref_schedulable
            )
    # adding timing constraints - order of schedulables within quantify compiled sched
    # and timeable sched are the same
    for src_entry, tgt_entry in zip(
        schedulable_info.values(),
        timeable_schedule.data["schedulables"].values(),
        strict=True,
    ):
        if len(tgt_entry["timing_constraints"]) != 1:
            raise ValueError("Only one timing constraints entry is permitted")
        if len(src_entry["timing_constraints"]) != 1:
            raise ValueError("Only one timing constraints entry is permitted")
        tgt_entry["timing_constraints"][0].ref_pt = src_entry["timing_constraints"][
            0
        ].ref_pt
        tgt_entry["timing_constraints"][0].ref_pt_new = src_entry["timing_constraints"][
            0
        ].ref_pt_new
        tgt_entry["timing_constraints"][0].rel_time = src_entry["timing_constraints"][
            0
        ].rel_time
        if src_entry["index_of_ref_schedulable"] is not None:
            tgt_entry["timing_constraints"][0].ref_schedulable = list(
                timeable_schedule.data["schedulables"]
            )[src_entry["index_of_ref_schedulable"]]

    return timeable_schedule


def prepare_qblox_scheduler_execution_program(
    schedule: QSchedule, config: CompilationConfig
) -> QSchedule:
    """Build a ``TimeableSchedule`` and store it in ``compiled_instructions``."""

    from qblox_scheduler.backends.types.qblox import (  # noqa: PLC0415
        QbloxHardwareDescription,
    )

    if config.hardware_compilation_config is None:
        raise ValueError("hardware_compilation_config is required.")

    backend_config = config.hardware_compilation_config
    timeable_schedule = build_timeable_schedule(schedule)

    hardware_configuration = backend_config.model_dump(
        mode="json", exclude={"compilation_passes"}, exclude_none=True
    )
    hardware_configuration["config_type"] = "QbloxHardwareCompilationConfig"

    # ignore entries not part of QbloxHardwareDescription
    clean_hd = {}
    adapter = TypeAdapter(QbloxHardwareDescription)
    for key, value in hardware_configuration["hardware_description"].items():
        try:
            adapter.validate_python(value)
            clean_hd[key] = value
        except ValidationError:
            logger.warning(
                f"Hardware description for '{key}' is not valid as "
                "per QbloxHardwareDescription. This entry will be dropped "
                "from the hardware configuration."
            )
            # drop non-qblox entry generically
    hardware_configuration["hardware_description"] = clean_hd

    if "compiled_instructions" not in schedule:
        schedule["compiled_instructions"] = {}
    schedule["compiled_instructions"][COMPONENT_NAME] = {
        "timeable_schedule": timeable_schedule,
        "hardware_configuration": hardware_configuration,
    }
    return schedule
