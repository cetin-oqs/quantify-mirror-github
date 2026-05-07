# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Page for the experiment browser."""

import logging
import traceback
from typing import Any

from orangeqs.juice.dashboard.utils import JuiceEnvironment
from panel.template import Template

from quantify.juice.data_handling.quantify_experiment_browser.widgets import (  # noqa: E501
    QuantifyExperimentBrowserWidget,
)

logger = logging.getLogger(__name__)

environment = JuiceEnvironment(
    extra_template_paths=[
        "quantify.juice.data_handling.quantify_experiment_browser.pages.templates"
    ]
)


def create_experiment_browser_doc(template_variables: dict[str, Any]) -> Template:
    """Create the experiment browser page."""
    template = environment.get_panel_template("quantify_experiment_browser.html")

    try:
        widget = QuantifyExperimentBrowserWidget()

        logger.debug("Adding title")
        template.add_panel("title", widget.title_root)

        logger.debug("Adding filebrowser")
        template.add_panel("filebrowser", widget.filebrowser_root)

    except Exception:
        template.add_variable("load_failed", True)
        template.add_variable("traceback", traceback.format_exc())

    template.add_variable("page_title", "Quantify Experiment Browser")
    for k, v in template_variables.items():
        template.add_variable(k, v)
    return template
