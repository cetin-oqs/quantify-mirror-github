# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
Backend-specific compatibility shims for Qblox QRC hardware.

Compensates for a gap in `qblox_scheduler`'s hardware compilation: QRC modules don't
support automatic, grid-aligned LO assignment the way other module types do, and
Qblox does not plan to add this upstream.

QRC users configure a concrete LO (`ro_lo_freq`/`mw_lo_freq`) on the `QRC_LO_GRID_HZ`
grid, never an intermediate frequency (IF) -- the hardware sweeps the IF in real time,
one `SetClockFrequency` instruction per point, with the LO held fixed. For sweeps
spanning multiple batches, {func}`~.apply_qrc_workarounds` re-aligns the LO to each
batch's own grid-aligned midpoint (`_qrc_lo_freq_for_batch`) before compiling it, so
every batch reduces to that same single-LO case. This "IF" is unrelated to the
`ro_interm_freq`/`mw_interm_freq` configured for QRM-RF/QCM-RF modules (a fixed value
the compiler resolves an LO from) -- QRC users never configure an IF directly.

The `element` passed to functions here must expose the same QCoDeS-parameter-backed
`ports`/`hardware_options` that
`superconducting_qubit_tools.device_under_test.device_element.DeviceElement` adds on
top of quantify's own base `DeviceElement` (not yet part of the base class).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Literal

import numpy as np
from qcodes.instrument import Instrument

if TYPE_CHECKING:
    from collections.abc import Callable

    from numpy.typing import NDArray
    from qcodes.parameters import Parameter

    from quantify.device_under_test.device_element import DeviceElement
    from quantify.gettables import ScheduleGettable

logger = logging.getLogger(__name__)


QRC_LO_GRID_HZ = 100e6
"""QRC modules only accept LO frequencies on this grid."""

QRC_NCO_SWEEP_BANDWIDTH = 1e9
"""The total bandwidth of NCO sweeps that can be performed using the QRC modules
(i.e. +/- half of this around whatever LO is configured)."""


def _resolve_element_ports(
    signal_type: Literal["microwave", "readout"],
    element: DeviceElement,
) -> list[str]:
    """
    Resolve the hardware port name(s) associated with `signal_type` on `element`.

    Most elements expose a single port per signal type. A feedline-style element is
    an exception: it has no single `readout` port, only separate `input`/`output`
    ports for its shared readout line -- both are returned in that case.

    Parameters
    ----------
    signal_type
        Signal path to resolve.
    element
        Device element associated with the signal path.

    Returns
    -------
    :
        The port name(s) for `signal_type` on `element`.
    """
    try:
        return [element.ports.parameters[signal_type]()]
    except KeyError:
        port_names = set(element.ports.parameters)
        if signal_type == "readout" and {"input", "output"} <= port_names:
            return [element.ports.input(), element.ports.output()]
        raise


def _is_qrc_channel(
    signal_type: Literal["microwave", "readout"],
    element: DeviceElement,
) -> bool:
    """
    Determine whether a signal path is connected to a Qblox QRC module.

    Resolves the hardware connectivity for `signal_type` and inspects the
    corresponding cluster module.

    Parameters
    ----------
    signal_type
        Signal path to inspect.
    element
        Device element associated with the signal path.

    Returns
    -------
    :
        True when the signal path is connected to a QRC module.
    """
    element_ports = _resolve_element_ports(signal_type, element)
    quantum_device = Instrument.find_instrument(element.quantum_device())
    connectivity = quantum_device.generate_hardware_config()["connectivity"]["graph"]

    # An edge endpoint may itself be a list of ports (connectivity syntax for wiring
    # one hardware channel to several qubits, e.g. a multiplexed QRC feedline).
    cluster_module_channel = None
    for source, target in connectivity:
        source_ports = source if isinstance(source, list) else [source]
        target_ports = target if isinstance(target, list) else [target]
        # A port should only ever appear in one edge of a valid hardware config, so
        # stop at the first match -- the rest of the graph can't also match.
        if any(port in target_ports for port in element_ports):
            cluster_module_channel = source
            break
        if any(port in source_ports for port in element_ports):
            cluster_module_channel = target
            break

    if cluster_module_channel is None or not isinstance(cluster_module_channel, str):
        return False

    cluster_name, module_name, _channel_name = tuple(cluster_module_channel.split("."))
    cluster = Instrument.find_instrument(cluster_name)
    mod = cluster.submodules[module_name]

    return mod.is_qrc_type  # pyright: ignore


def _is_qrc_channel_safe(
    signal_type: Literal["microwave", "readout"],
    element: DeviceElement,
) -> bool:
    """
    Exception-safe wrapper around `_is_qrc_channel`.

    Parameters
    ----------
    signal_type
        Signal path to inspect.
    element
        Device element associated with the signal path.

    Returns
    -------
    :
        True when the signal path is connected to a QRC module, `False` if
        connected to a non-QRC module or if the module type can't be determined.
    """
    try:
        return _is_qrc_channel(signal_type=signal_type, element=element)
    except Exception:
        logger.debug(
            "Could not determine QRC module type; treating as not connected to a QRC "
            "module.",
            exc_info=True,
        )
        return False


def _qrc_lo_freq_for_batch(frequencies: NDArray[np.floating]) -> float:
    """
    Compute the grid-aligned LO to use for a QRC channel's current batch.

    The midpoint of the batch's frequency span, rounded to the nearest
    `QRC_LO_GRID_HZ` grid point, so the NCO only needs to sweep within
    `QRC_NCO_SWEEP_BANDWIDTH` of that LO to cover the whole batch.

    Parameters
    ----------
    frequencies
        The frequencies in the batch about to be compiled.

    Returns
    -------
    :
        The grid-aligned LO frequency to use for this batch.
    """
    midpoint = (float(np.min(frequencies)) + float(np.max(frequencies))) / 2
    return round(midpoint / QRC_LO_GRID_HZ) * QRC_LO_GRID_HZ


def _qrc_max_batch_size(
    element: DeviceElement,
    frequencies: NDArray[np.floating],
    signal_type: Literal["readout", "microwave"],
    max_batch_size_fn: Callable[..., int],
    if_bandwidth: float = QRC_NCO_SWEEP_BANDWIDTH / 2,
    if_minimum: float = 0.0,
) -> int | None:
    """
    Compute a QRC-aware maximum batch size, or `None` if not applicable.

    Meant to be called from a generic, backend-agnostic "max batch size" utility,
    which should clamp its own result down to this for QRC channels. Since the LO is
    re-aligned to the grid for every batch (`_qrc_lo_freq_for_batch`), the starting IF
    is bounded to at most half a grid step from zero, regardless of `ro_interm_freq`/
    `mw_interm_freq` -- batch width must respect the NCO's hardware range instead of
    the caller's generic per-backend defaults.

    Parameters
    ----------
    element
        The device element for which to compute the max batch size.
    frequencies
        The frequencies measured in the spectroscopy experiment.
    signal_type
        Signal path to inspect.
    max_batch_size_fn
        The caller's own generic max-batch-size function, taking `frequencies`,
        `if_freq`, `if_bandwidth`, and `if_minimum` keyword arguments. Injected
        rather than imported so this module never depends on the caller's package.
    if_bandwidth
        Override for the maximum allowed IF magnitude. Defaults to half of
        `QRC_NCO_SWEEP_BANDWIDTH` (the QRC NCO's real hardware range).
    if_minimum
        Override for the minimum allowed IF magnitude. Defaults to `0.0` -- QRC has
        no near-zero-IF constraint.

    Returns
    -------
    :
        The suggested maximum batch size, or `None` if `element`'s `signal_type`
        port isn't connected to a QRC module (fall back to generic batch-size logic).
    """
    if not _is_qrc_channel_safe(signal_type=signal_type, element=element):
        return None

    # The grid-aligned LO lands within half a grid step of the batch's first
    # frequency (see `_qrc_lo_freq_for_batch`), so half a grid step is the worst-case
    # distance the first point's IF could end up starting from zero; its sign follows
    # the sweep direction, matching what `max_batch_size_fn` expects.
    worst_case_start_if = QRC_LO_GRID_HZ / 2
    sweeping_up = frequencies[0] < frequencies[1]
    if_freq = worst_case_start_if if sweeping_up else -worst_case_start_if

    return max_batch_size_fn(
        frequencies,
        if_freq=if_freq,
        if_bandwidth=if_bandwidth,
        if_minimum=if_minimum,
    )


def _initial_clock_freq_for_qrc(
    first_frequency: float,
    interm_freq: float,
) -> float:
    """
    Calculate a QRC-compatible initial clock frequency.

    QRC modules require LO frequencies to lie on a 100 MHz grid. This
    helper adjusts the initial ClockResource frequency such that the
    resulting LO falls on the nearest valid grid point.

    Assumes:
        LO = RF - IF
        RF = LO + IF

    Parameters
    ----------
    first_frequency
        First spectroscopy frequency of the current batch.
    interm_freq
        Configured intermediate frequency.

    Returns
    -------
    float
        Initial ClockResource frequency that produces a valid QRC LO
        frequency.
    """
    lo_ideal = first_frequency - interm_freq
    lo_grid = round(lo_ideal / 100e6) * 100e6

    return lo_grid + interm_freq


def _resolve_qrc_lo_param(
    element: DeviceElement, signal_type: Literal["readout", "microwave"]
) -> Parameter | None:
    """
    Resolve the LO parameter to re-align for a QRC channel's current batch.

    Parameters
    ----------
    element
        The device element whose LO parameter should be resolved.
    signal_type
        Signal path being swept.

    Returns
    -------
    :
        The LO parameter, or `None` if `signal_type`'s signal path isn't on a
        QRC module.
    """
    if not _is_qrc_channel_safe(signal_type=signal_type, element=element):
        return None

    lo_method = "ro_lo_freq" if signal_type == "readout" else "mw_lo_freq"
    return getattr(element.hardware_options.modulation_frequencies, lo_method)


def pop_swept_signal_type(
    schedule_kwargs: dict[str, Any] | None,
) -> Literal["readout", "microwave"] | None:
    """
    Pop and return the `"_swept_signal_type"` tag from `schedule_kwargs`, if present.

    Identifies which signal path the genuinely-swept kwarg belongs to -- kwarg names
    like `"frequencies"` are reused for both readout and microwave sweeps and can't be
    told apart by name alone. Call this once from a
    `~quantify.gettables.ScheduleGettable` subclass's `__init__`, **before**
    `schedule_kwargs` is first evaluated, and pass the result into
    `apply_qrc_workarounds` on every `compile()`/`_compile()` call -- `initialize()`
    evaluates `schedule_kwargs` before calling `compile()`, so popping any later would
    let this tag reach the schedule function as an unexpected keyword argument.

    Parameters
    ----------
    schedule_kwargs
        The gettable's schedule kwargs.

    Returns
    -------
    :
        `"readout"` or `"microwave"`, or `None` if untagged.
    """
    return (schedule_kwargs or {}).pop("_swept_signal_type", None)


def apply_qrc_workarounds(
    gettable: ScheduleGettable,
    swept_signal_type: Literal["readout", "microwave"] | None,
) -> None:
    """
    Re-align a QRC channel's LO to the grid for the batch about to compile, and
    inject a matching grid-aligned initial clock frequency for the schedule
    function to use.

    Call from a `~quantify.gettables.ScheduleGettable` subclass's own
    `compile()`/`_compile()` override, right before delegating to the base class.
    Each `.get()` call maps to one `initialize()` -> `compile()` cycle for one batch
    of setpoints, so this re-derives a grid-aligned LO from whichever batch is about
    to compile and writes it to the device beforehand, reducing that batch's
    compilation to the plain single-LO case.

    Best-effort: a gap in `qblox_scheduler`'s own hardware compilation, so any
    failure here falls back to whatever LO and clock frequency are already set
    rather than breaking compilation.

    Parameters
    ----------
    gettable
        The gettable about to compile.
    swept_signal_type
        Whatever `pop_swept_signal_type` returned from `gettable`'s `__init__`.
    """
    try:
        evaluated_kwargs = gettable._evaluated_sched_kwargs  # type: ignore[attr-defined]
    except AttributeError:
        logger.debug(
            "compile() called before initialize(); no batch to realign to yet."
        )
        return

    try:
        if swept_signal_type is None:
            return

        schedule_kwargs = gettable.schedule_kwargs
        # `swept_signal_type` is only ever non-None when `schedule_kwargs` was
        # provided (see `pop_swept_signal_type`), so it's guaranteed to be a dict
        # here.
        assert schedule_kwargs is not None

        # The genuinely swept kwarg -- whatever its name, it belongs to
        # `swept_signal_type`'s signal path (see `pop_swept_signal_type`).
        frequency_key = next(
            (
                key
                for key, value in schedule_kwargs.items()
                if getattr(value, "batched", False)
            ),
            None,
        )
        if frequency_key is None:
            return

        batch_frequencies = np.atleast_1d(evaluated_kwargs[frequency_key])
        qubit_name = schedule_kwargs["qubit_name"]
        element = gettable.quantum_device.get_element(qubit_name)

        lo_freq_param = _resolve_qrc_lo_param(element, swept_signal_type)
        if lo_freq_param is None:
            return

        lo_freq_param(_qrc_lo_freq_for_batch(batch_frequencies))

        mod_freqs = element.hardware_options.modulation_frequencies
        interm_method = (
            "ro_interm_freq" if swept_signal_type == "readout" else "mw_interm_freq"
        )
        interm_freq = getattr(mod_freqs, interm_method)()

        if interm_freq is not None and not np.isnan(interm_freq):
            evaluated_kwargs["initial_clock_freq"] = _initial_clock_freq_for_qrc(
                first_frequency=float(batch_frequencies[0]),
                interm_freq=float(interm_freq),
            )
    except Exception:
        logger.debug(
            "Could not apply QRC workarounds for this batch; compiling with "
            "the LO and clock frequency as currently set.",
            exc_info=True,
        )
