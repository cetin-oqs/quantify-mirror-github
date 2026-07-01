# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Direct construction backend for ``qblox-scheduler``.

Builds a ``TimeableSchedule`` directly from the compiled quantify schedule data.
"""

from __future__ import annotations

from copy import deepcopy
from uuid import uuid4

from pydantic import Field

from quantify.backends.graph_compilation import (
    CompilationConfig,  # noqa: TC001
    SimpleNodeConfig,  # noqa: TC001
)
from quantify.backends.qblox_scheduler import COMPONENT_NAME
from quantify.backends.qblox_scheduler.types import QbloxHardwareCompilationConfig
from quantify.schedules.schedule import Schedule as QSchedule


def _extract_schedule_info(
    compiled_sched_data, schedulable_info, resources_info, operation_info, renamed=None
):
    # create store for renamed sched_id
    if renamed is None:
        renamed = {}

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
                op.data, schedulable_info, resources_info, operation_info, renamed
            )

            # keys added by this unwrapped subschedule, in insertion order
            inserted = list(schedulable_info.keys())[len(before_keys) :]
            if not inserted:
                raise ValueError(
                    f"Flattening subschedule '{operation_sched_id}'"
                    f" produced no schedulables."
                )

            first_child_key = inserted[0]
            last_child_key = inserted[-1]

            # first unwrapped schedulable inherits subschedule
            # ref_schedulable and timing constraints
            first_tc = schedulable_info[first_child_key]["timing_constraints"][0]
            if schedulable_tc.ref_schedulable is not None:
                first_tc.ref_schedulable = schedulable_tc.ref_schedulable
            first_tc.ref_pt = schedulable_tc.ref_pt
            first_tc.ref_pt_new = schedulable_tc.ref_pt_new
            first_tc.rel_time = schedulable_tc.rel_time

            # external refs to subschedule node should resolve to last child
            renamed[operation_sched_id] = last_child_key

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
        ref = tc.ref_schedulable
        if ref in renamed:
            tc.ref_schedulable = renamed[ref]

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

    return schedulable_info, resources_info, operation_info


def build_timeable_schedule(comp_sched_data):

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
                    "Pulse information is limited to one entry for QBlox"
                    " Scheduler backend per Operation"
                )
            qbs_op["pulse_info"] = operation["pulse_info"][0]
        acquisition_info = operation.get("acquisition_info", {})
        if acquisition_info:
            if len(acquisition_info) != 1:
                raise ValueError(
                    "Acquisition info limited to one entry for QBlox"
                    " Scheduler backend per Operation"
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


class QbloxSchedulerHardwareCompilationConfig(QbloxHardwareCompilationConfig):
    """Hardware compilation config for the ``qblox-scheduler`` backend.

    Example::

        config = QbloxSchedulerHardwareCompilationConfig.model_validate(
            {
                # Identifies this config class (optional, defaults to this class).
                "config_type": (
                    "quantify.backends.qblox_scheduler.backend"
                    ".QbloxSchedulerHardwareCompilationConfig"
                ),
                # Maps instrument names to their type (required).
                "hardware_description": {
                    "cluster0": {"instrument_type": "Cluster"}
                },
                # Per-port signal options such as mixer corrections (required).
                "hardware_options": {},
                # Maps schedule ports/clocks to physical hardware channels (required).
                "connectivity": {"graph": []},
            }
        )

    See :ref:`sec-compilation` for background on hardware compilation configs.
    """

    config_type: type[QbloxSchedulerHardwareCompilationConfig] = Field(  # type: ignore
        default="quantify.backends.qblox_scheduler.backend.QbloxSchedulerHardwareCompilationConfig",
        validate_default=True,
    )
    compilation_passes: list[SimpleNodeConfig] = Field(  # type: ignore
        default=[
            {
                "name": "qblox_scheduler_prepare_execution",
                "compilation_func": (
                    "quantify.backends.qblox_scheduler.backend."
                    "prepare_qblox_scheduler_execution_program"
                ),
            }
        ],
        validate_default=True,
    )


def prepare_qblox_scheduler_execution_program(
    schedule: QSchedule, config: CompilationConfig
) -> QSchedule:
    """Build a ``TimeableSchedule`` and store it in ``compiled_instructions``."""
    if config.hardware_compilation_config is None:
        raise ValueError("hardware_compilation_config is required.")

    backend_config = config.hardware_compilation_config
    timeable_schedule = build_timeable_schedule(schedule)

    hardware_configuration = backend_config.model_dump(
        mode="json", exclude={"compilation_passes"}
    )
    hardware_configuration["config_type"] = "QbloxHardwareCompilationConfig"

    if "compiled_instructions" not in schedule:
        schedule["compiled_instructions"] = {}
    schedule["compiled_instructions"][COMPONENT_NAME] = {
        "timeable_schedule": timeable_schedule,
        "hardware_configuration": hardware_configuration,
    }
    return schedule


QbloxSchedulerHardwareCompilationConfig.model_rebuild()
