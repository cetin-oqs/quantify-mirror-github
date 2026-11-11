# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Bokeh server management for startup."""

from __future__ import annotations

from collections.abc import Iterable
import contextlib
import queue
import socket
import threading
from typing import Any, Literal, Self, TypeAlias
import webbrowser

from bokeh.server.server import Server

from quantify.visualization.instrument_monitor.app import create_instrument_monitor_app
from quantify.visualization.instrument_monitor.config import (
    IngestionConfig,
)
from quantify.visualization.instrument_monitor.logging_setup import (
    get_logger,
    setup_logging,
)

logger = get_logger(__name__)


# Message tuple types for inter-thread handoff
MsgOk: TypeAlias = tuple[Literal["ok"], Server, int, str]
MsgErr: TypeAlias = tuple[Literal["error"], Exception]
Msg: TypeAlias = MsgOk | MsgErr


def _coerce_origin_list(origins: object) -> list[str]:
    """Normalize websocket-origin input into a list of non-empty strings."""
    if origins is None:
        return []
    if isinstance(origins, str):
        stripped = origins.strip()
        return [stripped] if stripped else []
    if isinstance(origins, Iterable):
        normalized: list[str] = []
        for item in origins:
            as_text = str(item).strip()
            if as_text:
                normalized.append(as_text)
        return normalized
    as_text = str(origins).strip()
    return [as_text] if as_text else []


def _merge_unique_origins(*groups: object) -> list[str]:
    """Merge websocket-origin groups while preserving insertion order."""
    merged: list[str] = []
    seen: set[str] = set()
    for group in groups:
        for origin in _coerce_origin_list(group):
            if origin in seen:
                continue
            seen.add(origin)
            merged.append(origin)
    return merged


def _default_websocket_origins(host: str, port: int) -> list[str]:
    """Build safe defaults for websocket-origin validation."""
    defaults = [f"localhost:{port}", f"127.0.0.1:{port}"]
    host_clean = (host or "").strip()
    if host_clean:
        defaults.append(f"{host_clean}:{port}")
    if host_clean in {"::", "[::]"}:
        defaults.append(f"[::1]:{port}")
    return _merge_unique_origins(defaults)


def find_free_port() -> int:
    """Return an OS-assigned ephemeral free port."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(("localhost", 0))
            return int(sock.getsockname()[1])
    except Exception as e:
        raise RuntimeError("Failed to acquire an ephemeral port") from e


def _ingestion_config(kwargs: dict[str, Any]) -> IngestionConfig:
    """Build the ingestion options; options that are not given keep the defaults.

    Raises ``pydantic.ValidationError`` for a value that is out of range.
    """
    config_overrides = {
        k: v
        for k, v in {
            "warmup_total_passes": kwargs.get("warmup_total_passes"),
            "warmup_interval_s": kwargs.get("warmup_interval_s"),
            "event_batch_limit": kwargs.get("event_batch_limit"),
        }.items()
        if v is not None
    }
    return IngestionConfig(**config_overrides)


def _create_server(
    *, host: str, port: int | None, kwargs: dict[str, Any]
) -> tuple[Server, int, str]:
    """Create a configured Bokeh ``Server`` and return it with port and URL.

    This consolidates the common logic used by instrument monitor server creation.
    """
    actual_port = port or find_free_port()
    logger.debug("Using port %s", actual_port)

    app_option_keys = {
        "event_batch_limit",
        "set_value_handler",
        "warmup_interval_s",
        "warmup_total_passes",
    }
    set_value_handler = kwargs.get("set_value_handler")

    config = _ingestion_config(kwargs)

    def _build_app() -> Any:
        """Create app while tolerating simple test doubles with varied signatures."""
        if set_value_handler is not None:
            try:
                return create_instrument_monitor_app(
                    config=config,
                    set_value_handler=set_value_handler,
                )
            except TypeError as keyword_exc:
                if "unexpected keyword argument" not in str(keyword_exc):
                    raise
            try:
                return create_instrument_monitor_app(
                    config,
                    set_value_handler=set_value_handler,
                )
            except TypeError as fallback_exc:
                if "unexpected keyword argument" not in str(fallback_exc):
                    raise
        try:
            return create_instrument_monitor_app(config=config)
        except TypeError as keyword_exc:
            if "unexpected keyword argument 'config'" not in str(keyword_exc):
                raise
        try:
            return create_instrument_monitor_app(config)
        except TypeError:
            return create_instrument_monitor_app()

    app = _build_app()

    server_kwargs = {
        k: v
        for k, v in kwargs.items()
        if k not in {"address", "num_procs", "port", *app_option_keys}
    }
    extra_origins = server_kwargs.pop("websocket_origins", None)
    explicit_origins = server_kwargs.get("allow_websocket_origin")
    if explicit_origins is None:
        server_kwargs["allow_websocket_origin"] = _merge_unique_origins(
            _default_websocket_origins(host, actual_port),
            extra_origins,
        )
    elif extra_origins is not None:
        server_kwargs["allow_websocket_origin"] = _merge_unique_origins(
            explicit_origins,
            extra_origins,
        )

    server_config = {
        "port": actual_port,
        "address": host,
        "num_procs": 1,
        **server_kwargs,
    }

    logger.debug("Starting server", extra=server_config)

    server = Server(
        {"/": app},
        **server_config,
        show=False,
        session_token_expiration=3600000,
    )

    url = f"http://{host}:{actual_port}/"
    return server, actual_port, url


class MonitorHandle:
    """Handle for a background instrument monitor server.

    Provides a minimal API to stop the server and can be used as a context manager.
    """

    def __init__(
        self,
        *,
        host: str,
        port: int,
        url: str,
        _server: Server,
        _thread: threading.Thread,
    ) -> None:
        """Initialize the monitor handle."""
        self.host = host
        self.port = port
        self.url = url
        self._server = _server
        self._thread = _thread
        self._stopped = False

    def stop(self, timeout: float | None = 5.0) -> None:
        """Stop the background server and its poller, and join the thread.

        Parameters
        ----------
        timeout:
            Maximum time in seconds to wait for the server thread to finish. If
            ``None``, wait indefinitely.

        """
        if self._stopped:
            return
        self._stopped = True

        def _shutdown() -> None:
            try:
                self._server.stop()
            finally:
                with contextlib.suppress(Exception):
                    self._server.io_loop.stop()

        # Schedule a clean shutdown on the server's IOLoop (thread-safe)
        try:
            self._server.io_loop.add_callback(_shutdown)
        except Exception:
            # Fallback: try direct shutdown (best effort)
            with contextlib.suppress(Exception):
                _shutdown()

        if timeout is not None:
            self._thread.join(timeout)
        else:
            self._thread.join()

    @property
    def running(self) -> bool:
        """Whether the background server thread is still running."""
        return self._thread.is_alive() and not self._stopped

    def wait(self, timeout: float | None = None) -> None:
        """Block until the server thread terminates.

        Parameters
        ----------
        timeout:
            Maximum time in seconds to wait. If ``None``, wait indefinitely.

        """
        if timeout is not None:
            self._thread.join(timeout)
        else:
            self._thread.join()

    def __enter__(self) -> Self:
        """Enter the context manager."""
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        """Exit the context manager."""
        self.stop()


def launch_instrument_monitor(
    *,
    port: int | None = None,
    host: str = "localhost",
    open_browser: bool = True,
    log_level: str = "INFO",
    **kwargs: Any,
) -> MonitorHandle:
    """Launch the instrument monitor in a background thread and return a handle.

    This is the recommended, non-blocking API for interactive use (scripts,
    notebooks, and REPL). To block the current thread until the server stops,
    call :meth:`MonitorHandle.wait` on the returned handle.

    Additional keyword arguments are forwarded to :class:`bokeh.server.server.Server`.
    For remote access, prefer passing ``websocket_origins=[...]`` (or
    ``allow_websocket_origin=[...]``) so browser-visible hostnames/IPs are
    explicitly allowed.

    Common keyword arguments include:

    - ``warmup_total_passes`` / ``warmup_interval_s`` / ``event_batch_limit``:
      configure ingestion behavior.
    - ``websocket_origins``: extend allowed browser-visible websocket origins.
    - ``set_value_handler``: override how inline UI parameter edits are applied.

      Expected signature:
      ``(full_name: str, raw_value: str, current_value: object) -> tuple[bool, str]``

      ``full_name`` uses the dotted path shown in the UI, for example
      ``cluster.module.parameter``. Return ``(True, message)`` for a successful
      write or ``(False, message)`` to show a user-facing error in the UI.

    Raises
    ------
    pydantic.ValidationError
        If an ingestion option is out of range, for example
        ``warmup_total_passes=0``. Nothing is started in that case.
    RuntimeError
        If the server does not start.
    """
    # Check the options first, so the caller sees which option is wrong instead of
    # a generic start failure from the server thread, and a rejected call changes
    # nothing.
    _ingestion_config(kwargs)

    setup_logging(log_level)
    logger.debug("Launching instrument monitor (background)")

    # Use a small handoff queue to pass the Server instance back to the caller
    q: queue.Queue[Msg] = queue.Queue(maxsize=1)

    def _server_thread() -> None:
        try:
            server, actual_port, url = _create_server(
                host=host, port=port, kwargs=kwargs
            )
            server.start()

            if open_browser:
                with contextlib.suppress(Exception):
                    webbrowser.open_new_tab(url)

            # Signal readiness to the main thread before entering the IOLoop
            q.put(("ok", server, actual_port, url))

            # Always run the Tornado IOLoop in the background thread
            logger.debug("Starting Tornado IOLoop (background)")
            try:
                server.io_loop.start()
            finally:
                logger.debug("IOLoop exited (background)")
        except Exception as e:
            logger.exception("Background server failed to start: %s", e)
            with contextlib.suppress(Exception):
                q.put(("error", e))

    thread = threading.Thread(
        target=_server_thread,
        name="InstrumentMonitorServer",
        daemon=True,
    )
    thread.start()

    # Wait for server to report readiness or error
    try:
        msg = q.get(timeout=10.0)
    except queue.Empty as e:
        raise RuntimeError("Instrument monitor did not start within 10 seconds") from e

    if msg[0] == "error":
        err = msg[1]
        # Ensure thread terminates soon-ish
        with contextlib.suppress(Exception):
            thread.join(timeout=1.0)
        raise RuntimeError("Instrument monitor failed to start") from err

    # Success tuple shape: ("ok", server, actual_port, url)
    _, server, actual_port, url = msg  # type: ignore[misc]
    handle = MonitorHandle(
        host=host, port=actual_port, url=url, _server=server, _thread=thread
    )
    logger.info("🚀 Instrument Monitor running at %s", url)
    return handle
