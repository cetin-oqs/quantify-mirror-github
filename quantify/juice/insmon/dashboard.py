# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Instrument Monitor dashboard integration for OrangeQS Juice."""

from __future__ import annotations

from importlib import resources
from inspect import signature
import logging
from typing import TYPE_CHECKING, Any

from bokeh.models.widgets.markups import Div
from bokeh.themes import Theme
from jinja2 import Environment, FileSystemLoader, select_autoescape

from quantify.visualization.instrument_monitor.app import (
    InstrumentMonitorApp,
)

from ._control import publish_set_parameter_command
from ._subscriber import (
    InstrumentMonitorSubscriber,
)

_logger = logging.getLogger(__name__)

if TYPE_CHECKING:
    from bokeh.document import Document


def _apply_dashboard_chrome(doc: Document, template_variables: dict[str, Any]) -> None:
    """Apply the OrangeQS dashboard template and theme."""
    template_dir: str = str(resources.files("orangeqs.juice.dashboard"))

    env = Environment(
        loader=FileSystemLoader(template_dir), autoescape=select_autoescape("html")
    )
    doc.template = env.get_template("base_juice.html")

    merged_template_variables = dict(template_variables)
    merged_template_variables.setdefault("content", None)
    merged_template_variables.setdefault("page_title", doc.title)
    doc.template_variables.update(merged_template_variables)

    doc.theme = Theme(
        filename=str(resources.files("orangeqs.juice.dashboard").joinpath("theme.yaml"))
    )


def _set_doc_unavailable(doc: Document, message: str) -> None:
    """Set the document to an unavailable state with a given message."""
    doc.clear()
    doc.title = "Instrument Monitor"
    doc.add_root(Div(text=message))


def create_instrument_monitor_doc(
    template_variables: dict[str, Any], doc: Document
) -> None:
    """Embed Quantify's instrument monitor inside the Juice dashboard."""
    subscriber: InstrumentMonitorSubscriber | None = None
    try:

        def _set_value_handler(
            full_name: str, raw_value: str, current_value: object
        ) -> tuple[bool, str]:
            source_identity = None if subscriber is None else subscriber.source_identity
            if source_identity is None:
                return (
                    False,
                    f"Cannot set '{full_name}': monitor source identity is unknown.",
                )
            return publish_set_parameter_command(
                full_name,
                raw_value,
                current_value,
                identity=source_identity,
            )

        monitor_app_ctor: Any = InstrumentMonitorApp
        if "set_value_handler" in signature(InstrumentMonitorApp.__init__).parameters:
            monitor_app = monitor_app_ctor(
                start_poller=False,
                set_value_handler=_set_value_handler,
            )
        else:
            _logger.warning(
                "Quantify InstrumentMonitorApp does not support "
                "'set_value_handler'; UI set operations are disabled in "
                "Juice dashboard mode."
            )
            monitor_app = monitor_app_ctor(start_poller=False)
        subscriber = InstrumentMonitorSubscriber(monitor_app.discovery)
        doc.on_session_destroyed(lambda _: subscriber.stop())
        _logger.info("Instrument monitor subscriber started")

        monitor_app.create_document(doc)
        doc.title = "Instrument Monitor"
    except Exception as exc:
        _logger.error("Failed to initialise instrument monitor", exc_info=exc)
        _set_doc_unavailable(
            doc,
            "<h2>Instrument Monitor unavailable</h2>"
            "<p>Check the dashboard logs for details.</p>",
        )

    _apply_dashboard_chrome(doc, template_variables)
