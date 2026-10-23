# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Compiler for the quantify."""

from __future__ import annotations

from itertools import chain
import logging
import math
from typing import TYPE_CHECKING, Literal, overload

import networkx as nx

from quantify.enums import SchedulingStrategy
from quantify.json_utils import load_json_schema, validate_json
from quantify.operations.control_flow_library import (
    ControlFlowOperation,
)
from quantify.operations.gate_library import Rz
from quantify.operations.operation import Operation
from quantify.operations.pulse_compensation_library import PulseCompensation
from quantify.operations.pulse_library import IdlePulse
from quantify.schedules.schedule import (
    Schedulable,
    Schedule,
    ScheduleBase,
    TimingConstraint,
)

if TYPE_CHECKING:
    from collections.abc import Generator, Iterator

    from quantify.backends.graph_compilation import (
        CompilationConfig,
    )
    from quantify.operations.operation import Operation

logger = logging.getLogger(__name__)


@overload
def _determine_absolute_timing(
    schedule: Schedule,
    time_unit: Literal["physical", "ideal", None] = "physical",
    config: CompilationConfig | None = None,
) -> Schedule: ...
@overload
def _determine_absolute_timing(
    schedule: Operation,
    time_unit: Literal["physical", "ideal", None] = "physical",
    config: CompilationConfig | None = None,
) -> Operation | Schedule: ...
def _determine_absolute_timing(
    schedule: Operation | Schedule,
    time_unit: Literal[
        "physical", "ideal", None
    ] = "physical",  # should be included in CompilationConfig
    config: CompilationConfig | None = None,
):
    """
    Determine the absolute timing of a schedule based on the timing constraints.

    This function determines absolute timings for every operation in the
    :attr:`~.ScheduleBase.schedulables`. It does this by:

        1. iterating over all and elements in the :attr:`~.ScheduleBase.schedulables`.
        2. determining the absolute time of the reference operation
           - reference point :code:`"ref_pt"` of the reference operation defaults to
           :code:`"end"`, in case it is not set (i.e., is :code:`None`).
        3. determining the start of the operation based on the :code:`rel_time` and
           :code:`duration` of operations
           - reference point :code:`"ref_pt_new"` of the added operation defaults to
           :code:`"start"`, in case it is not set.

    Every operation ends up as early as its references allow. Under
    :attr:`~quantify.enums.SchedulingStrategy.ALAP` a further pass then advances
    each one into idle time it cannot otherwise use, which leaves the schedule the
    same length but moves a parallel branch's waiting behind what comes before
    the branch rather than in front of what comes after it.


    Parameters
    ----------
    schedule
        The schedule for which to determine timings.
    config
        Compilation config for
        :class:`~quantify.backends.graph_compilation.QuantifyCompiler`.
    time_unit
        Whether to use physical units to determine the absolute time or ideal time.
        When :code:`time_unit == "physical"` the duration attribute is used.
        When :code:`time_unit == "ideal"` the duration attribute is ignored and treated
        as if it is :code:`1`.
        When :code:`time_unit == None` it will revert to :code:`"physical"`.

    Returns
    -------
    :
        The modified ``schedule`` where the absolute time for each operation has been
        determined.

    Raises
    ------
    ValueError
        If :code:`time_unit` is not :code:`"physical"`, :code:`"ideal"` or
        :code:`None`.

    """
    time_unit = time_unit or "physical"
    if time_unit not in (valid_time_units := ("physical", "ideal")):
        raise ValueError(
            f"Undefined time_unit '{time_unit}'! Must be one of {valid_time_units}"
        )

    if isinstance(schedule, ScheduleBase):
        return _determine_absolute_timing_schedule(schedule, time_unit, config)
    elif isinstance(schedule, ControlFlowOperation):
        schedule.body = _determine_absolute_timing(schedule.body, time_unit, config)
        return schedule
    elif schedule.duration is None:
        raise RuntimeError(
            f"Cannot determine timing for operation {schedule.name}.\n"
            f"Operation data: {schedule!r}\n"
        )
    else:
        return schedule


def _determine_absolute_timing_schedule(
    schedule: Schedule,
    time_unit: Literal["physical", "ideal", None],
    config: CompilationConfig | None,
) -> Schedule:
    scheduling_strategy = _determine_scheduling_strategy(config)

    if not schedule.schedulables:
        raise ValueError(f"schedule '{schedule.name}' contains no schedulables.")

    for op_key in schedule.operations:
        if isinstance(schedule.operations[op_key], Schedule):
            if schedule.operations[op_key].get("duration", None) is None:
                schedule.operations[op_key] = _determine_absolute_timing(
                    schedule=schedule.operations[op_key],
                    time_unit=time_unit,
                    config=config,
                )

        elif isinstance(schedule.operations[op_key], ControlFlowOperation):
            schedule.operations[op_key] = _determine_absolute_timing(
                schedule=schedule.operations[op_key],
                time_unit=time_unit,
                config=config,
            )

        # Note: type checker cannot reason that schedule.operations[op_key] can only be
        # an Operation after the `or`.
        elif isinstance(schedule.operations[op_key], Schedule) or (
            time_unit == "physical"
            and not schedule.operations[op_key].valid_pulse  # type: ignore
            and not schedule.operations[op_key].valid_acquisition  # type: ignore
        ):
            # Gates do not have a defined duration, so only ideal timing is defined
            raise RuntimeError(
                f"Operation {schedule.operations[op_key].name} is not a valid pulse or "
                f"acquisition. Please check whether the device compilation has been "
                f"performed. Operation data: {schedule.operations[op_key]!r}"
            )

    _make_timing_constraints_explicit(schedule)
    references_graph = _populate_references_graph(schedule)
    _validate_schedulable_references(schedule, references_graph)

    schedulables_sorted_by_reference = nx.topological_sort(references_graph)
    schedulables_sorted_by_reference = _apply_operation_delays(
        schedule, schedulables_sorted_by_reference
    )
    for i, schedulable_name in enumerate(schedulables_sorted_by_reference):
        i: int
        schedulable_name: str
        schedulable: Schedulable = schedule.schedulables[schedulable_name]
        timing_constraints: list[TimingConstraint] = schedulable.data[
            "timing_constraints"
        ]
        operation: Operation | Schedule = schedule.operations[
            schedulable.data["operation_id"]
        ]

        if i == 0:
            schedulable.data["abs_time"] = 0.0
            continue

        # Start once every reference allows it: the latest candidate decides.
        schedulable.data["abs_time"] = max(
            _get_start_time(schedule, timing_constraint, operation, time_unit)
            for timing_constraint in timing_constraints
        )

    if scheduling_strategy == SchedulingStrategy.ALAP:
        _shift_schedulables_as_late_as_possible(schedule, references_graph, time_unit)

    schedule = _normalize_absolute_timing(schedule)
    schedule["duration"] = schedule.get_schedule_duration()
    if time_unit == "ideal":
        schedule["depth"] = schedule["duration"] + 1
    return schedule


def _determine_scheduling_strategy(
    config: CompilationConfig | None = None,
) -> SchedulingStrategy:
    if config is not None and config.device_compilation_config is not None:
        return config.device_compilation_config.scheduling_strategy

    return SchedulingStrategy.ASAP


def _validate_schedulable_references(
    schedule: Schedule, references_graph: nx.DiGraph
) -> None:
    """Check the schedulable references for circular references."""
    for node in references_graph.nodes:
        if node not in schedule.schedulables:
            raise ValueError(f"Node {node} not found in schedulables.")

    if not nx.is_directed_acyclic_graph(references_graph):
        cycle = nx.find_cycle(references_graph)
        cycle_names = [edge[0] for edge in cycle] + [cycle[-1][1]]
        raise TypeError(
            "`schedulable_references` is not a Directed Acyclic Graph. "
            "This is most likely caused by a circular reference "
            "in the Timing Constraints, for example: " + " -> ".join(cycle_names)
        )


def _apply_operation_delays(
    schedule: Schedule,
    schedulables_sorted_by_reference: Iterator[str],
) -> Generator[str, None, None]:
    # A schedulable's timing constraint describes its relation to the schedulable
    # added before it, so a delay recorded for `ref_schedulable` describes the gap
    # between that reference and this schedulable.
    delays = {}
    for schedulable_name in schedulables_sorted_by_reference:
        schedulable: Schedulable = schedule.schedulables[schedulable_name]
        operation = schedule.operations[schedulable.data["operation_id"]]
        if "next_operation_delay" in operation.data:
            delays[schedulable_name] = operation.data["next_operation_delay"]
        for timing_constraint in schedulable.data["timing_constraints"]:
            if timing_constraint.ref_schedulable in delays:
                timing_constraint.rel_time += delays[timing_constraint.ref_schedulable]
        yield schedulable_name


def _populate_references_graph(schedule: Schedule) -> nx.DiGraph:
    """Add nodes and edges to the graph containing schedulable references."""
    graph = nx.DiGraph()

    # Add nodes
    graph.add_nodes_from(schedule.schedulables.keys())

    # Add edges
    for schedulable_name, schedulable in schedule.schedulables.items():
        schedulable_name: str
        schedulable: Schedulable

        graph.add_edges_from(
            (timing_constraint.ref_schedulable, schedulable_name)
            for timing_constraint in schedulable.data["timing_constraints"]
            if timing_constraint.ref_schedulable is not None
        )

    return graph


def _operation_order_from_device_elements(
    schedule: Schedule,
    explicit_references_graph: nx.DiGraph,
    durations: dict[str, float],
) -> set[tuple[str, str]]:
    """
    Work out which operations may not be advanced past which others.

    Two operations that share a device element and do not overlap in the ASAP
    result are in a fixed order, whether or not the schedule says so. That is the
    only thing the ALAP pass is missing when a schedule leaves a parallel branch
    with nothing after it pointing back at it.

    Two operations that do overlap are left alone. Putting them in an order would
    be guesswork, and it would let one be pulled away from the other. Only the
    next operation gets an edge, since the order carries over.

    An edge is only added forward along the order `nx.topological_sort` gives the
    explicit references. A constraint with a negative `rel_time` can place its
    reference later than the schedulable that names it, and an added edge the
    other way would close a cycle. If `earlier` comes before `later` in one valid
    sort order there is no explicit path back, so no added edge can close one.
    """
    position_in_explicit_order = {
        schedulable_name: position
        for position, schedulable_name in enumerate(
            nx.topological_sort(explicit_references_graph)
        )
    }
    device_elements_by_schedulable = {
        schedulable_name: _device_elements_of_operation(
            schedule.operations[schedulable["operation_id"]]
        )
        for schedulable_name, schedulable in schedule.schedulables.items()
    }

    order_pairs: set[tuple[str, str]] = set()
    all_device_elements = {
        device_element
        for device_elements in device_elements_by_schedulable.values()
        for device_element in device_elements
    }
    for device_element in all_device_elements:
        on_this_element = sorted(
            (
                schedulable_name
                for schedulable_name, device_elements in (
                    device_elements_by_schedulable.items()
                )
                if device_element in device_elements
            ),
            key=lambda name: (schedule.schedulables[name]["abs_time"], name),
        )
        for position, earlier in enumerate(on_this_element):
            end_of_earlier = (
                schedule.schedulables[earlier]["abs_time"] + durations[earlier]
            )
            for later in on_this_element[position + 1 :]:
                # Exact arithmetic on purpose. Both sides come out of the same
                # forward pass, so two operations meant to be back to back compare
                # equal. A tolerance would order operations that genuinely overlap
                # by a rounding error, which is the error that loses alignment.
                if end_of_earlier > schedule.schedulables[later]["abs_time"]:
                    continue
                if (
                    position_in_explicit_order[earlier]
                    < position_in_explicit_order[later]
                ):
                    order_pairs.add((earlier, later))
                break

    return order_pairs


def _shift_schedulables_as_late_as_possible(
    schedule: Schedule,
    explicit_references_graph: nx.DiGraph,
    time_unit: Literal["physical", "ideal", None],
) -> None:
    """
    Advance every operation into idle time it cannot otherwise use.

    Run after the forward pass, which has already placed every operation as early
    as its references allow. A timing constraint is a lower bound, so a gap may
    open in front of an operation but never close, and the schedule's total length
    does not change.

    Operations tied to each other at a fixed offset move together, so they are
    shifted as one group. `nx.condensation` finds those groups: a fixed offset
    adds an edge in both directions, so its two schedulables land in one group,
    and anything held between two members of a group joins them, which is right,
    because it has to move with them.

    An operation with nothing after it outside its own group stays where the
    forward pass put it. Advancing it to the end of the schedule, which is what
    textbook ALAP does, would move a gate past the measurement.
    """
    durations = {
        schedulable_name: _operation_duration(
            schedule.operations[schedulable["operation_id"]], time_unit
        )
        for schedulable_name, schedulable in schedule.schedulables.items()
    }
    order_pairs = _operation_order_from_device_elements(
        schedule, explicit_references_graph, durations
    )

    movement_graph = nx.DiGraph()
    movement_graph.add_nodes_from(schedule.schedulables)
    constraints_by_edge: dict[tuple[str, str], list[TimingConstraint]] = {}
    for schedulable_name, schedulable in schedule.schedulables.items():
        for timing_constraint in schedulable.data["timing_constraints"]:
            reference_name = timing_constraint.ref_schedulable
            if reference_name is None:
                continue

            movement_graph.add_edge(reference_name, schedulable_name)
            constraints_by_edge.setdefault(
                (reference_name, schedulable_name), []
            ).append(timing_constraint)
            if timing_constraint.ref_pt == timing_constraint.ref_pt_new:
                # A fixed offset ties the pair together in both directions.
                movement_graph.add_edge(schedulable_name, reference_name)

    movement_graph.add_edges_from(order_pairs)

    groups = nx.condensation(movement_graph)
    group_of = {
        schedulable_name: group
        for group, data in groups.nodes(data=True)
        for schedulable_name in data["members"]
    }

    shift_by_group: dict[int, float] = {}
    for group in reversed(list(nx.topological_sort(groups))):
        shift_by_group[group] = _largest_shift_the_group_allows(
            schedule=schedule,
            members=groups.nodes[group]["members"],
            group=group,
            group_of=group_of,
            movement_graph=movement_graph,
            constraints_by_edge=constraints_by_edge,
            order_pairs=order_pairs,
            durations=durations,
            shift_by_group=shift_by_group,
        )

    for schedulable_name, schedulable in schedule.schedulables.items():
        schedulable.data["abs_time"] += shift_by_group[group_of[schedulable_name]]


def _largest_shift_the_group_allows(  # noqa: PLR0913
    schedule: Schedule,
    members: set[str],
    group: int,
    group_of: dict[str, int],
    movement_graph: nx.DiGraph,
    constraints_by_edge: dict[tuple[str, str], list[TimingConstraint]],
    order_pairs: set[tuple[str, str]],
    durations: dict[str, float],
    shift_by_group: dict[int, float],
) -> float:
    """
    How far a group may be advanced before one of its members runs into an
    operation after it that sits outside the group. Zero if there is none.
    """
    allowed = math.inf
    for member in members:
        member_time = schedule.schedulables[member]["abs_time"]
        for successor in movement_graph.successors(member):
            if group_of[successor] == group:
                continue

            target = (
                schedule.schedulables[successor]["abs_time"]
                + shift_by_group[group_of[successor]]
            )
            for timing_constraint in constraints_by_edge.get((member, successor), []):
                anchor_on_successor = (
                    _ANCHOR_OFFSET_FRACTION[timing_constraint.ref_pt_new]
                    * durations[successor]
                )
                anchor_on_member = (
                    _ANCHOR_OFFSET_FRACTION[timing_constraint.ref_pt]
                    * durations[member]
                )
                allowed = min(
                    allowed,
                    target
                    - timing_constraint.rel_time
                    + anchor_on_successor
                    - anchor_on_member
                    - member_time,
                )

            if (member, successor) in order_pairs:
                allowed = min(allowed, target - durations[member] - member_time)

    if allowed == math.inf:
        return 0.0
    return max(0.0, allowed)


def _make_timing_constraints_explicit(schedule: Schedule) -> None:
    for (
        schedulable_name,
        default_reference_schedulable_name,
    ) in _determine_default_ref_schedulables_by_schedulable(schedule):
        _make_timing_constraints_explicit_for_schedulable(
            schedule=schedule,
            schedulable_name=schedulable_name,
            default_reference_schedulable_name=default_reference_schedulable_name,
        )


def _make_timing_constraints_explicit_for_schedulable(
    schedule: Schedule,
    schedulable_name: str,
    default_reference_schedulable_name: str | None,
) -> None:
    schedulable: Schedulable = schedule.schedulables[schedulable_name]
    given_timing_constraints: list[TimingConstraint] = schedulable.data[
        "timing_constraints"
    ]

    # `_get_start_time` falls back to these same anchors for a missing `ref_pt`, so
    # every constraint needs its own, not only the first.
    for timing_constraint in given_timing_constraints:
        if timing_constraint.ref_pt is None:
            timing_constraint.ref_pt = "end"

        if timing_constraint.ref_pt_new is None:
            timing_constraint.ref_pt_new = "start"

        if timing_constraint.rel_time is None:
            timing_constraint.rel_time = 0.0

    # The default reference comes from add order, one per schedulable, so only the
    # first constraint can take it. Every later constraint has to name its own, and
    # one that does not is caught by the assert in `_get_start_time`.
    first_timing_constraint = given_timing_constraints[0]
    if first_timing_constraint.ref_schedulable is None:
        first_timing_constraint.ref_schedulable = default_reference_schedulable_name


def _determine_default_ref_schedulables_by_schedulable(
    schedule: Schedule,
) -> list[tuple[str, str | None]]:
    # A schedulable refers by default to the one added before it. The first one
    # added refers to nothing, which makes it the root of the reference graph.
    schedulable_names: list[str] = list(schedule.schedulables)
    default_schedulable_names: list[str | None] = [None] + schedulable_names[:-1]

    return list(zip(schedulable_names, default_schedulable_names))


# `_get_start_time` implements this same mapping inline, and keeps its own
# `NotImplementedError` for an unknown anchor. The two have to agree.
_ANCHOR_OFFSET_FRACTION: dict[str, float] = {"start": 0.0, "center": 0.5, "end": 1.0}


def _operation_duration(
    operation: Operation | Schedule,
    time_unit: Literal["physical", "ideal", None],
) -> float:
    """
    Measure an operation the way the time unit asks for.

    Physical timing uses the operation's own duration. Any other time unit counts
    operations instead, one each unless the operation says otherwise, which is what
    lays a circuit diagram out one column per operation.
    """
    if time_unit == "physical":
        duration = operation.duration
    elif isinstance(operation, ControlFlowOperation):
        duration = operation.body.get("depth", 1)
    else:
        duration = operation.get("depth", 1)

    # Type checker does not know that `duration` is not None when time_unit is
    # "physical".
    assert duration is not None
    return duration


def _walk_operations(operation: Operation | Schedule) -> Iterator[Operation]:
    """Yield every plain operation inside `operation`, recursing into schedules."""
    if isinstance(operation, ScheduleBase):
        for inner_operation in operation.operations.values():
            yield from _walk_operations(inner_operation)
    elif isinstance(operation, ControlFlowOperation):
        yield from _walk_operations(operation.body)
    else:
        yield operation


def _static_settings_occurrences(
    operation: Operation | ScheduleBase, in_control_flow: bool = False
) -> Iterator[tuple[dict, bool]]:
    """
    Yield the ``"static_settings"`` of each `StaticSettings`, once per schedulable.

    Each placement counts separately, so a `StaticSettings` scheduled twice is
    yielded twice. The second item of each pair is `True` if the entry is inside a
    control flow operation.
    """
    if isinstance(operation, ScheduleBase):
        for schedulable in operation.schedulables.values():
            inner_operation = operation.operations[schedulable["operation_id"]]
            yield from _static_settings_occurrences(inner_operation, in_control_flow)
    elif isinstance(operation, ControlFlowOperation):
        yield from _static_settings_occurrences(operation.body, in_control_flow=True)
    elif isinstance(operation, PulseCompensation):
        yield from _static_settings_occurrences(operation.body, in_control_flow)
    else:
        for pulse_info in operation.data["pulse_info"]:
            if "static_settings" in pulse_info:
                yield pulse_info["static_settings"], in_control_flow


def _raise_on_repeated_static_settings(occurrences: list[tuple[dict, bool]]) -> None:
    """Raise if one `StaticSettings` entry is played by more than one schedulable."""
    seen: set[int] = set()
    for static_settings, _ in occurrences:
        if id(static_settings) in seen:
            raise ValueError(
                f"`StaticSettings` on port '{static_settings['port']}' is scheduled "
                "more than once, but static settings are applied once per run and "
                "give one value per run."
            )
        seen.add(id(static_settings))


def _instrument_port_of(
    static_settings: dict, in_control_flow: bool, graph: nx.Graph
) -> tuple[str, str]:
    """Return the ``(instrument, port)`` connected to the port of a `StaticSettings`."""
    port = static_settings["port"]
    if in_control_flow:
        raise ValueError(
            f"`StaticSettings` on port '{port}' cannot be inside a control flow "
            "operation, because static settings are applied once per run."
        )
    nodes = list(graph[port]) if port in graph else []
    if len(nodes) != 1 or "." not in nodes[0]:
        raise ValueError(
            f"Port '{port}' of a `StaticSettings` must be connected to exactly one "
            f"instrument port in the connectivity graph, found {nodes}."
        )
    instrument, instrument_port = nodes[0].split(".", maxsplit=1)
    return instrument, instrument_port


def _compile_static_settings(
    schedule: Schedule,
    config: CompilationConfig | None = None,
) -> Schedule:
    """
    Collect the settings of every `StaticSettings` in ``schedule["compiled_settings"]``.

    Each port is resolved through the connectivity graph to an ``"instrument.port"``
    node, and its settings are stored as ``compiled_settings[instrument][port]``.
    ``compiled_settings`` is rebuilt on every call, and is empty without a hardware
    configuration or without `StaticSettings`. The operations are left unchanged:
    the pulse entry of a `StaticSettings` is already idle.

    Raises
    ------
    ValueError
        If an instrument port is set more than once, if a `StaticSettings` is inside a
        control flow operation, or if its port is not connected to exactly one
        instrument port.
    TypeError
        If the connectivity uses the legacy dictionary format.
    """
    schedule["compiled_settings"] = {}
    hardware_config = getattr(config, "hardware_compilation_config", None)
    if hardware_config is None:
        return schedule
    occurrences = list(_static_settings_occurrences(schedule))
    if not occurrences:
        return schedule
    if isinstance(hardware_config.connectivity, dict):
        raise TypeError(
            "`StaticSettings` requires a connectivity graph, not the legacy "
            "dictionary format."
        )
    _raise_on_repeated_static_settings(occurrences)

    compiled_settings: dict[str, dict[str, dict]] = {}
    for static_settings, in_control_flow in occurrences:
        instrument, instrument_port = _instrument_port_of(
            static_settings, in_control_flow, hardware_config.connectivity.graph
        )
        instrument_settings = compiled_settings.setdefault(instrument, {})
        if instrument_port in instrument_settings:
            raise ValueError(
                f"Instrument port '{instrument}.{instrument_port}' is set by more "
                "than one `StaticSettings`."
            )
        instrument_settings[instrument_port] = static_settings["settings"]

    schedule["compiled_settings"] = compiled_settings
    return schedule


def _raise_on_uncompiled_static_settings(schedule: ScheduleBase) -> None:
    """
    Raise if a compiled schedule has `StaticSettings` but no compiled settings.

    The ``compile_static_settings`` pass compiles every `StaticSettings` or raises,
    so a `StaticSettings` next to empty ``compiled_settings`` means that the pass
    did not run: there was no hardware configuration, or the device configuration
    lists its own ``compilation_passes`` without it.
    """
    if schedule.get("compiled_settings") or not any(
        _static_settings_occurrences(schedule)
    ):
        return
    raise ValueError(
        f"Schedule '{schedule.name}' contains `StaticSettings`, but its "
        "`compiled_settings` are empty, so the settings would never be applied. "
        "`StaticSettings` are compiled by the `compile_static_settings` device "
        "compilation pass, which needs a hardware configuration."
    )


def _device_elements_of_operation(operation: Operation | Schedule) -> set[str]:
    """
    The device elements an operation touches.

    A gate names them directly. A pulse or acquisition only carries a port, and the
    element is its prefix, the same convention the circuit diagram uses to lay out
    one row per element. An operation on no port belongs to no element, so an
    `IdlePulse` returns an empty set.
    """
    device_elements: set[str] = set()
    for inner_operation in _walk_operations(operation):
        if inner_operation.valid_gate:
            device_elements.update(inner_operation["gate_info"]["device_elements"])
            continue

        for operation_info in chain(
            inner_operation.data.get("pulse_info") or (),
            inner_operation.data.get("acquisition_info") or (),
        ):
            # Can be None, for example for an NCO operation or an idle pulse.
            if (port := operation_info.get("port")) is not None:
                device_elements.add(port.split(":")[0])

    return device_elements


def _get_start_time(
    schedule: Schedule,
    t_constr: TimingConstraint,
    curr_op: Operation | Schedule,
    time_unit: Literal["physical", "ideal", None],
) -> float:
    assert t_constr.ref_schedulable is not None

    ref_schedulable: Schedulable = schedule.schedulables[t_constr.ref_schedulable]
    ref_op: Operation | Schedule = schedule.operations[ref_schedulable["operation_id"]]

    duration_ref_op = _operation_duration(ref_op, time_unit)

    ref_pt = t_constr.ref_pt or "end"
    if ref_pt == "start":
        t0 = ref_schedulable["abs_time"]
    elif ref_pt == "center":
        t0 = ref_schedulable["abs_time"] + duration_ref_op / 2
    elif ref_pt == "end":
        t0 = ref_schedulable["abs_time"] + duration_ref_op
    else:
        raise NotImplementedError(f'Timing "{ref_pt=}" not supported by backend.')

    duration_new_op = _operation_duration(curr_op, time_unit)

    ref_pt_new = t_constr.ref_pt_new or "start"
    if ref_pt_new == "start":
        abs_time = t0 + t_constr.rel_time
    elif ref_pt_new == "center":
        abs_time = t0 + t_constr.rel_time - duration_new_op / 2
    elif ref_pt_new == "end":
        abs_time = t0 + t_constr.rel_time - duration_new_op
    else:
        raise NotImplementedError(f'Timing "{ref_pt_new=}" not supported by backend.')
    return abs_time


def _normalize_absolute_timing(
    schedule: Schedule,
    config: CompilationConfig | None = None,  # noqa: ARG001
) -> Schedule:
    # TODO: Support normalization of absolute timing in subschedules
    min_time = min(
        schedulable["abs_time"] for schedulable in schedule.schedulables.values()
    )
    if min_time < 0:
        for schedulable in schedule.schedulables.values():
            schedulable["abs_time"] -= min_time
    return schedule


@overload
def _merge_rz_gates(
    schedule: Schedule,
    config: CompilationConfig | None = None,
) -> Schedule: ...
@overload
def _merge_rz_gates(
    schedule: Operation,
    config: CompilationConfig | None = None,
) -> Operation | Schedule: ...
def _merge_rz_gates(
    schedule: Schedule | Operation,
    config: CompilationConfig | None = None,
):
    # This is a recursive function, the argument `schedule` is not always a `Schedule`
    # type, so we rename it at the beginning to not cause confusion.
    op = schedule

    if isinstance(op, Schedule):
        # First, process operations
        for inner_op_key, inner_op in op.operations.items():
            op.operations[inner_op_key] = _merge_rz_gates(
                schedule=inner_op,
                config=config,
            )

        last_op = None
        # Copy list so we can modify it while iterating
        for inner_sched_key in list(op.schedulables):
            inner_sched = op.schedulables[inner_sched_key]
            inner_op = op.operations[inner_sched["operation_id"]]

            # Merge Rz gates if possible
            if (
                isinstance(inner_op, Rz)
                and isinstance(last_op, Rz)
                and inner_op.qubit == last_op.qubit
            ):
                last_op.theta += inner_op.theta
                noop = IdlePulse(0)
                noop_id = noop.hash
                op.operations[noop_id] = noop
                inner_sched["operation_id"] = noop_id
                continue

            # Record last
            last_op = inner_op

        return op
    elif isinstance(op, ControlFlowOperation):
        op.body = _merge_rz_gates(
            schedule=op.body,
            config=config,
        )
        return op
    else:
        return op


def validate_config(config: dict, scheme_fn: str) -> bool:
    """
    Validate a configuration using a schema.

    Parameters
    ----------
    config
        The configuration to validate
    scheme_fn
        The name of a json schema in the quantify.schemas folder.

    Returns
    -------
    :
        True if valid

    """
    scheme = load_json_schema(__file__, scheme_fn)
    validate_json(config, scheme)
    return True


def plot_schedulable_references_graph(schedule: Schedule) -> None:
    """
    Show the schedulable reference graph.

    Can be used as a debugging tool to spot any circular references.
    """
    graph = _populate_references_graph(schedule)
    nx.draw(graph, with_labels=True)
