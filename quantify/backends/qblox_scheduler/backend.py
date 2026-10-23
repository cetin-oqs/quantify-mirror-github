# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Direct construction backend for ``qblox-scheduler``.

Builds a ``TimeableSchedule`` directly from the compiled quantify schedule data.
"""

from __future__ import annotations

from copy import deepcopy
import logging
from typing import TYPE_CHECKING, Any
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


def _extract_schedule_info(
    compiled_sched_data: QSchedule | dict[str, Any],
    schedulable_info: dict[str, Schedulable],
    resources_info: dict[str, Any],
    operation_info: dict[str, Any],
) -> tuple[dict[str, Schedulable], dict[str, Any], dict[str, Any]]:
    """
    Flatten a compiled schedule into schedulables, resources and operations.

    Recurses into subschedules to unwrap multiplexed operations, merging everything
    into the three accumulator dicts passed in. A child's ``abs_time`` is relative
    to the subschedule holding it, so the parent's is accumulated into it.
    """
    # merge resources
    resources_info.update(compiled_sched_data["resource_dict"])

    for sched_id, sched_data in compiled_sched_data["schedulables"].items():
        op_id = sched_data.get("operation_id")
        op = compiled_sched_data["operation_dict"].get(op_id)

        # unwrap subschedules
        if isinstance(op, QSchedule):
            # track insertion boundary before recursion
            before_keys = list(schedulable_info.keys())

            _extract_schedule_info(
                op.data,
                schedulable_info,
                resources_info,
                operation_info,
            )

            # keys added by this unwrapped subschedule, in insertion order
            inserted = list(schedulable_info.keys())[len(before_keys) :]
            if not inserted:
                raise ValueError(
                    f"Flattening subschedule '{sched_id}' produced no schedulables."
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

        # rename on collision
        if schedule_id in schedulable_info:
            schedule_id = str(uuid4())
            schedule_data["name"] = schedule_id
            schedule_data["label"] = schedule_id

        # store copied data
        schedulable_info[schedule_id] = schedule_data
        operation_info[op_id] = op_data

    return schedulable_info, resources_info, operation_info


def _ensure_absolute_timing(
    comp_sched_data: QSchedule | dict[str, Any],
) -> QSchedule | dict[str, Any]:
    """
    Give the schedule absolute timing if it does not have it yet.

    A schedule compiled with a device configuration is timed by the time it reaches
    here. One compiled with only a hardware configuration is not, so its timing is
    worked out here instead, from the same timing constraints and by the same
    function the device compilation uses. The times are what this backend hands to
    qblox-scheduler, so they have to exist.
    """
    from quantify.compilation import _determine_absolute_timing  # noqa: PLC0415

    if not isinstance(comp_sched_data, QSchedule):
        return comp_sched_data

    if all(
        "abs_time" in schedulable
        for schedulable in comp_sched_data.schedulables.values()
    ):
        return comp_sched_data

    return _determine_absolute_timing(comp_sched_data, time_unit="physical")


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

    comp_sched_data = _ensure_absolute_timing(comp_sched_data)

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

    # Whatever consumes these constraints works absolute timing out again, and that
    # second pass runs under ASAP. Copying the schedule's own constraints across
    # therefore loses anything the device layer decided that ASAP would not decide
    # again, which is every ALAP shift, and it cannot represent a schedulable that
    # carries more than one constraint at all. Handing over the times instead makes
    # the second pass reproduce the first: one constraint per schedulable, all
    # measured start to start from the earliest one.
    untimed = [
        key for key, entry in schedulable_info.items() if "abs_time" not in entry
    ]
    if untimed:
        raise ValueError(
            "Cannot build a timeable schedule from a schedule that has not been "
            "timed. Absolute timing has to be determined first, which the device "
            f"compilation does. Schedulables without an `abs_time`: {untimed}."
        )

    abs_times = {key: entry["abs_time"] for key, entry in schedulable_info.items()}
    earliest_key = min(abs_times, key=lambda key: abs_times[key])
    target_keys = list(timeable_schedule.data["schedulables"])
    reference_key = target_keys[list(schedulable_info).index(earliest_key)]

    for source_key, target_key in zip(schedulable_info, target_keys, strict=True):
        (timing_constraint,) = timeable_schedule.data["schedulables"][target_key][
            "timing_constraints"
        ]
        timing_constraint.ref_pt = "start"
        timing_constraint.ref_pt_new = "start"
        if target_key == reference_key:
            # The earliest schedulable is the root the rest are measured from.
            timing_constraint.ref_schedulable = None
            timing_constraint.rel_time = 0.0
        else:
            timing_constraint.ref_schedulable = reference_key
            timing_constraint.rel_time = abs_times[source_key] - abs_times[earliest_key]

    return timeable_schedule


def _drop_edges_of_dropped_instruments(
    hardware_configuration: dict[str, Any], dropped: set[str]
) -> None:
    """
    Remove connectivity edges to instruments dropped from the hardware description.

    qblox-scheduler rejects a connectivity node whose instrument is not described, so
    the edges of the non-Qblox instruments dropped from the hardware description
    (for example a current meter configured through ``compiled_settings``) are
    dropped as well. Edges of all other instruments are kept unchanged.
    """
    connectivity = hardware_configuration.get("connectivity")
    if not dropped or not isinstance(connectivity, dict) or "graph" not in connectivity:
        return
    connectivity["graph"] = [
        edge
        for edge in connectivity["graph"]
        if not any(node.split(".")[0] in dropped for node in edge if "." in node)
    ]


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
    non_qblox = set()
    adapter = TypeAdapter(QbloxHardwareDescription)
    for key, value in hardware_configuration["hardware_description"].items():
        try:
            adapter.validate_python(value)
            clean_hd[key] = value
        except ValidationError as error:
            logger.warning(
                f"Hardware description for '{key}' is not valid as "
                "per QbloxHardwareDescription. This entry will be dropped "
                "from the hardware configuration."
            )
            # drop non-qblox entry generically
            # An error at the top level means the instrument type is not a Qblox one,
            # so its connectivity edges are dropped as well. A Qblox instrument with
            # an invalid or missing field keeps its edges on purpose: qblox-scheduler
            # then rejects the config and names that instrument, instead of failing
            # on a port missing from the connectivity, or of losing the instrument
            # with only the warning above.
            if any(detail["loc"] == () for detail in error.errors()):
                non_qblox.add(key)
    hardware_configuration["hardware_description"] = clean_hd
    _drop_edges_of_dropped_instruments(hardware_configuration, non_qblox)

    if "compiled_instructions" not in schedule:
        schedule["compiled_instructions"] = {}
    schedule["compiled_instructions"][COMPONENT_NAME] = {
        "timeable_schedule": timeable_schedule,
        "hardware_configuration": hardware_configuration,
    }
    return schedule
