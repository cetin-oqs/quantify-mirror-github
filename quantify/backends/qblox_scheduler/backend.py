# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Direct construction backend for ``qblox-scheduler``.

Builds a ``TimeableSchedule`` directly from the compiled quantify schedule data.
"""

from __future__ import annotations

from copy import deepcopy
import functools
import logging
from typing import TYPE_CHECKING, Any, cast
from uuid import uuid4
import warnings

from pydantic import TypeAdapter, ValidationError

from quantify.backends.graph_compilation import (
    CompilationConfig,  # noqa: TC001
)
from quantify.backends.qblox_scheduler import COMPONENT_NAME
from quantify.helpers.generate_acq_channels_data import (
    FullSchedulableLabel,
    SchedulableLabelToAcquisitionIndex,
    generate_acq_channels_data,
)
from quantify.operations.operation import Operation
from quantify.schedules.schedule import Schedulable, ScheduleBase
from quantify.schedules.schedule import Schedule as QSchedule

if TYPE_CHECKING:
    from qblox_scheduler import Schedule as TimeableSchedule
    from qblox_scheduler.operations.operation import Operation as QBSOperation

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
        },
    ),
}


# qblox-scheduler 1.0 renamed these acquisition protocols. WeightedIntegratedSeparated
# has no counterpart of its own; qblox-scheduler handled it the same way as
# NumericalSeparatedWeightedIntegration before.
_QBLOX_SCHEDULER_PROTOCOLS: dict[str, str] = {
    "ThresholdedAcquisition": "ThresholdedIQIntegration",
    "NumericalWeightedIntegration": "IQIntegrationMixed",
    "WeightedThresholdedAcquisition": "ThresholdedIQIntegrationMixed",
    "WeightedIntegratedSeparated": "NumericalSeparatedWeightedIntegration",
}


ACQ_INDEX_COORD_PREFIX = "quantify_acq_index_"
"""Prefix of the coordinate that carries quantify's acquisition index to qbs.

qblox-scheduler >= 1.0 averages all acquisitions with equal coords into one point,
quantify keeps every acquisition apart and treats coords as labels only. Adding
quantify's own acquisition index as an extra coordinate keeps them apart in
qblox-scheduler as well. The name includes the acquisition channel, because
qblox-scheduler joins channels that share a coords key into one dimension. The
instrument coordinator component removes it from the dataset again.
"""


def _quantify_acq_indices(
    comp_sched_data: ScheduleBase | dict[str, Any],
) -> SchedulableLabelToAcquisitionIndex:
    """Return the acquisition index quantify gives each binned acquisition."""
    if not isinstance(comp_sched_data, ScheduleBase):
        return {}
    _, acq_indices = generate_acq_channels_data(comp_sched_data)
    return acq_indices


def _pop_t0(info: dict[str, Any]) -> tuple[dict[str, Any], float]:
    """Return a copy of ``info`` without ``t0``, and that ``t0``.

    qblox-scheduler >= 1.0 has no ``t0`` in ``pulse_info``, ``acquisition_info`` or
    ``control_flow_info`` and ignores it if present, so the offset has to be moved
    into the schedulable's start time instead. A copy is returned because the same
    operation can be referenced by several schedulables.
    """
    info = dict(info)
    return info, info.pop("t0", 0.0) or 0.0


@functools.cache
def _warn_reference_magnitude_ignored() -> None:
    """Warn that reference magnitudes are ignored, only once per session."""
    warnings.warn(
        "The qblox-scheduler backend ignores the reference_magnitude of pulses: it "
        "does not set any output attenuation or gain on Qblox hardware. Pulses are "
        "played at their amplitude only.",
        RuntimeWarning,
        stacklevel=2,
    )


def _drop_reference_magnitude(pulse_info: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of ``pulse_info`` without ``reference_magnitude``.

    qblox-scheduler ignored reference magnitudes and removed them in 1.0, where any
    left in a pulse can make compilation fail. Warns the first time one is set.
    """
    if pulse_info.get("reference_magnitude") is not None:
        _warn_reference_magnitude_ignored()
    return {k: v for k, v in pulse_info.items() if k != "reference_magnitude"}


def _translate_pulse_info_for_qblox_scheduler(
    pulse_info: dict[str, Any],
) -> dict[str, Any]:
    """Remap a quantify pulse_info dict to its qblox_scheduler equivalent, if known."""
    remap = _QBLOX_SCHEDULER_LONG_PULSE_REMAP.get(pulse_info.get("wf_func", ""))
    if remap is None:
        return pulse_info
    new_wf_func, key_map = remap
    unknown_keys = pulse_info.keys() - key_map.keys() - {"wf_func"}
    # A zero phase is the default and has no effect, so dropping it loses nothing.
    if pulse_info.get("phase") == 0:
        unknown_keys.discard("phase")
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
    full_labels: dict[str, FullSchedulableLabel] | None = None,
    label_prefix: FullSchedulableLabel = (),
) -> tuple[dict[str, Schedulable], dict[str, Any], dict[str, Any]]:
    """
    Flatten a compiled schedule into schedulables, resources and operations.

    Recurses into subschedules to unwrap multiplexed operations, merging everything
    into the three accumulator dicts passed in. A child's ``abs_time`` is relative
    to the subschedule holding it, so the parent's is accumulated into it.
    ``full_labels``, if given, collects the full schedulable label of each
    flattened schedulable, as used by ``generate_acq_channels_data``.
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
                full_labels,
                label_prefix + (sched_id,),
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
        if full_labels is not None:
            full_labels[schedule_id] = label_prefix + (sched_id,)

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


def _build_qbs_operation(
    operation: dict[str, Any],
    full_label: FullSchedulableLabel,
    acq_indices: SchedulableLabelToAcquisitionIndex,
) -> tuple[QBSOperation, float]:
    """Translate an operation that is not a control flow into a qblox-scheduler one.

    Returns the operation and the ``t0`` taken out of it, see ``_pop_t0``.
    ``full_label`` is the operation's full schedulable label, as used by
    ``generate_acq_channels_data``; it contains ``None`` if the operation is inside
    the body of a control-flow operation.
    """
    from qblox_scheduler.enums import BinMode as QbloxBinMode  # noqa: PLC0415
    from qblox_scheduler.operations.operation import (  # noqa: PLC0415
        Operation as QBSOperation,
    )

    qbs_op = QBSOperation(operation["name"])
    pulse_t0 = None
    t0 = 0.0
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
        operation_pulse_info, pulse_t0 = _pop_t0(pulse_info[0])
        t0 = pulse_t0
        qbs_op["pulse_info"] = _translate_pulse_info_for_qblox_scheduler(
            _drop_reference_magnitude(operation_pulse_info)
        )
    acquisition_info = operation.get("acquisition_info", {})
    if acquisition_info:
        if len(acquisition_info) != 1:
            raise ValueError(
                "Acquisition info limited to one entry for QBlox Scheduler backend "
                f"per Operation. Operation '{operation['name']}' contains "
                f"{len(acquisition_info)} acquisitions."
            )
        operation_acquisition_info, acquisition_t0 = _pop_t0(acquisition_info[0])
        # Both t0 move the same schedulable, so they can only be kept if equal.
        if pulse_t0 is not None and pulse_t0 != acquisition_t0:
            raise ValueError(
                "qblox-scheduler >= 1.0 does not support t0 in pulse_info or "
                "acquisition_info, so the backend moves the whole operation by t0 "
                "instead. This only works if the pulse and the acquisition of an "
                f"operation have the same t0, but operation '{operation['name']}' "
                f"has a pulse t0 of {pulse_t0} s and an acquisition t0 of "
                f"{acquisition_t0} s."
            )
        t0 = acquisition_t0
        # qblox-scheduler >= 1.0 decides whether schedule repetitions are averaged
        # or kept from average_segment_repetitions, not from the bin mode, and
        # only accepts average_append as the bin mode for that.
        bin_mode = operation_acquisition_info["bin_mode"]
        # qblox-scheduler averages over a loop without a domain, so append in a
        # loop body would give one value instead of one per loop repetition. In a
        # conditional body the acquisition would only happen on some shots.
        if None in full_label and bin_mode == "append":
            raise NotImplementedError(
                "The qblox-scheduler backend does not support bin mode append "
                "inside the body of a control-flow operation: in a LoopOperation, "
                "qblox-scheduler would average over the loop repetitions instead of "
                "keeping one value per repetition. "
                f"Operation '{operation['name']}' uses append inside a control flow."
            )
        if (
            "average" in bin_mode or bin_mode == "append"
        ) and "Trace" not in operation_acquisition_info["protocol"]:
            operation_acquisition_info["average_segment_repetitions"] = (
                bin_mode != "append"
            )
            operation_acquisition_info["bin_mode"] = QbloxBinMode.AVERAGE_APPEND
        protocol = operation_acquisition_info["protocol"]
        operation_acquisition_info["protocol"] = _QBLOX_SCHEDULER_PROTOCOLS.get(
            protocol, protocol
        )
        # qblox-scheduler >= 1.0 renamed acq_channel to acq_label.
        operation_acquisition_info["acq_label"] = operation_acquisition_info.pop(
            "acq_channel"
        )
        # An acquisition in a loop body has one index per loop repetition in
        # append mode; the first one keeps it apart from other acquisitions.
        acq_index = acq_indices.get((full_label, 0))
        if isinstance(acq_index, list):
            acq_index = acq_index[0]
        if acq_index is not None:
            acq_label = operation_acquisition_info["acq_label"]
            operation_acquisition_info["coords"] = {
                **(operation_acquisition_info.get("coords") or {}),
                f"{ACQ_INDEX_COORD_PREFIX}{acq_label}": acq_index,
            }
        qbs_op["acquisition_info"] = operation_acquisition_info
    return qbs_op, t0


def _build_control_flow_body(
    body: Operation | QSchedule,
    full_label: FullSchedulableLabel,
    acq_indices: SchedulableLabelToAcquisitionIndex,
) -> QBSOperation | TimeableSchedule:
    """Translate the body of a control-flow operation.

    The body can be a schedule or a bare operation, whichever control-flow operation
    it belongs to. ``full_label`` is the full schedulable label of the body, ending
    in ``None``.
    """
    if not isinstance(body, Operation):
        return _build_timeable_schedule(body, acq_indices, full_label)
    qbs_body, t0 = _build_qbs_operation(body.data, full_label, acq_indices)
    if t0:
        raise ValueError(
            "qblox-scheduler >= 1.0 does not support t0 in pulse_info or "
            "acquisition_info, and the backend can only move an operation by t0 if "
            f"it is in a schedule. Operation '{body.name}' is the bare body of a "
            f"control-flow operation and has a t0 of {t0} s; wrap it in a Schedule."
        )
    return qbs_body


def build_timeable_schedule(
    comp_sched_data: QSchedule | dict[str, Any],
) -> TimeableSchedule:
    """Build a qblox-scheduler ``TimeableSchedule`` from compiled schedule data."""
    comp_sched_data = _ensure_absolute_timing(comp_sched_data)
    return _build_timeable_schedule(
        comp_sched_data, _quantify_acq_indices(comp_sched_data)
    )


def _build_timeable_schedule(
    comp_sched_data: QSchedule | dict[str, Any],
    acq_indices: SchedulableLabelToAcquisitionIndex,
    label_prefix: FullSchedulableLabel = (),
) -> TimeableSchedule:
    """Build a ``TimeableSchedule``, see ``build_timeable_schedule``.

    ``acq_indices`` are the acquisition indices of the whole schedule, so that the
    acquisitions in the body of a loop are numbered within it. ``label_prefix`` is
    only passed when building the body of a loop.
    """

    from qblox_scheduler import Schedule as TimeableSchedule  # noqa: PLC0415
    from qblox_scheduler.backends.qblox import (  # noqa: PLC0415
        constants as qbs_constants,
    )
    from qblox_scheduler.operations.control_flow_library import (  # noqa: PLC0415
        ConditionalOperation as QBSConditionalOperation,
    )
    from qblox_scheduler.operations.control_flow_library import (  # noqa: PLC0415
        LoopOperation as QBSLoopOperation,
    )

    comp_sched_data = _ensure_absolute_timing(comp_sched_data)

    full_labels: dict[str, FullSchedulableLabel] = {}
    schedulable_info, resources_info, operation_info = _extract_schedule_info(
        compiled_sched_data=comp_sched_data,
        schedulable_info={},
        resources_info={},
        operation_info={},
        full_labels=full_labels,
        label_prefix=label_prefix,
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
    # Per-schedulable time offsets taken from the operations' t0, see _pop_t0.
    t0_offsets: dict[str, float] = {}
    for source_key, schedulable_entry in schedulable_info.items():
        op_id = str(schedulable_entry.get("operation_id"))
        operation = operation_info[op_id]

        # Control-flow operations carry their payload in control_flow_info, not
        # pulse_info/acquisition_info. Translate them into the qblox-scheduler
        # equivalent; otherwise they would become empty operations and later fail
        # circuit-to-device with KeyError 'device_elements'.
        control_flow_info = operation.get("control_flow_info")
        if control_flow_info:
            # A qblox-scheduler control-flow operation only plays its body, so
            # anything set on the control-flow operation itself would be lost.
            if operation.get("pulse_info") or operation.get("acquisition_info"):
                raise ValueError(
                    f"Control flow operation '{operation['name']}' has pulse or "
                    "acquisition info of its own, which the qblox-scheduler backend "
                    "cannot pass on. Put it in the body instead."
                )
            _, t0_offsets[source_key] = _pop_t0(control_flow_info)
            # None stands for the body of the control flow.
            body_label = full_labels[source_key] + (None,)
            if (
                operation["name"] == "LoopOperation"
                and "repetitions" in control_flow_info
            ):
                qbs_op = QBSLoopOperation(
                    body=_build_control_flow_body(
                        control_flow_info["body"], body_label, acq_indices
                    ),
                    repetitions=control_flow_info["repetitions"],
                )
            elif operation["name"] == "ConditionalOperation":
                # qblox-scheduler's default buffer is longer than quantify's, so
                # quantify's is passed on; otherwise the operation outlasts the slot
                # quantify timed it in and overlaps whatever follows on the same
                # port. qblox-scheduler needs a minimum buffer to end conditional
                # playback, which quantify's default of 0 does not give.
                hardware_buffer_time = control_flow_info.get(
                    "hardware_buffer_time", 0.0
                )
                min_buffer_ns = qbs_constants.MIN_TIME_BETWEEN_OPERATIONS
                if hardware_buffer_time * 1e9 < min_buffer_ns - 1e-6:
                    raise ValueError(
                        f"Operation '{operation['name']}' has a hardware_buffer_time "
                        f"of {hardware_buffer_time} s, but qblox-scheduler needs at "
                        f"least {min_buffer_ns} ns after a conditional body to end "
                        "conditional playback. Set hardware_buffer_time to at least "
                        f"{min_buffer_ns}e-9."
                    )
                qbs_op = QBSConditionalOperation(
                    body=_build_control_flow_body(
                        control_flow_info["body"], body_label, acq_indices
                    ),
                    feedback_trigger_label=control_flow_info["feedback_trigger_label"],
                    hardware_buffer_time=hardware_buffer_time,
                )
            else:
                raise NotImplementedError(
                    f"Control flow operation '{operation['name']}' is not supported"
                    " by the qblox-scheduler backend."
                )
        else:
            qbs_op, t0_offsets[source_key] = _build_qbs_operation(
                operation, full_labels[source_key], acq_indices
            )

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

    abs_times = {
        key: entry["abs_time"] + t0_offsets.get(key, 0.0)
        for key, entry in schedulable_info.items()
    }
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
    acq_channels_data, acq_indices = generate_acq_channels_data(
        cast("QSchedule", _ensure_absolute_timing(schedule))
    )
    timeable_schedule = _build_timeable_schedule(schedule, acq_indices)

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
            # drop non-qblox entry generically
            # An error at the top level means the instrument type is not a Qblox one,
            # so its connectivity edges are dropped as well. A Qblox instrument with
            # an invalid or missing field keeps its edges on purpose: qblox-scheduler
            # then rejects the config and names that instrument, instead of failing
            # on a port missing from the connectivity, or of losing the instrument
            # with only the warning below.
            if any(detail["loc"] == () for detail in error.errors()):
                non_qblox.add(key)
                # Expected in hybrid setups (e.g. a VNA or SPI rack), and logged on
                # every compile, so not worth a warning.
                logger.debug(
                    f"Hardware description for '{key}' is not a Qblox instrument. "
                    "This entry will be dropped from the hardware configuration."
                )
            else:
                logger.warning(
                    f"Hardware description for '{key}' is not valid as "
                    "per QbloxHardwareDescription. This entry will be dropped "
                    "from the hardware configuration."
                )
    hardware_configuration["hardware_description"] = clean_hd
    _drop_edges_of_dropped_instruments(hardware_configuration, non_qblox)

    if "compiled_instructions" not in schedule:
        schedule["compiled_instructions"] = {}
    schedule["compiled_instructions"][COMPONENT_NAME] = {
        "timeable_schedule": timeable_schedule,
        "hardware_configuration": hardware_configuration,
        # qblox-scheduler reports some protocols under other names in the dataset it
        # returns, see _QBLOX_SCHEDULER_PROTOCOLS; the instrument coordinator
        # component uses these to put the quantify names back.
        "acquisition_protocols": {
            acq_channel: acq_channel_data.protocol
            for acq_channel, acq_channel_data in acq_channels_data.items()
        },
    }
    return schedule
