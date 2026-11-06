# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
Widget for a single experiment container entry.

An experiment container represents a single experiment with a single TUID, and is a
single directory in the quantify data store.
"""

from collections.abc import Sequence
import os
from pathlib import Path

from orangeqs.juice.dashboard.utils import get_stylesheet
from panel.pane import HTML

from quantify.data.handling import gen_tuid
from quantify.juice.data_handling import (
    dashboard_displayable_fig_url,
    exp_container_filebrowser_url,
    fig_paths_from_exp_container,
    quantify_experiment_browser,
)
from quantify.juice.data_handling.widgets import (
    create_figure_div,
)


class ExperimentContainer:
    """Represents all data required for a single experiment container."""

    tuid_length: int = len(gen_tuid())
    """Length of a TUID that is used in experiments."""

    folder_icon_path: str = str(
        Path(quantify_experiment_browser.__file__).parent / "assets" / "folder_icon.svg"
    )
    """Simple icon of a folder as placeholder if no figures are found."""

    width: int = 250
    """Width of each card representing a container, in pixels."""

    height: int = 275
    """Height of each card representing a container, in pixels."""

    html_template: str = """
    <a href={href_url}>
        <div class="card-content" style="width:{width}px;height:{height}px;">
            {figure_html}
            <div class="tuid">{tuid}</div>
            <div class="exp-name">{exp_name}</div>
        </div>
    </a>
    """

    style: str = """
    <style>
    .card-content {
        position: relative;
        display: flex;
        flex-direction: column;
        padding: 6px;
        transition: transform .05s;
        justify-items: center;
    }
    .card-content:hover {
        transform: scale(1.05);
    }
    .tuid {
        margin: 1em auto;
        font-color: black;
        font-size: 1em;
        text-align: center;
        justify-text: center;
        position: absolute;
        bottom: 3em;
        width: 100%;
    }
    .exp-name {
        margin: auto auto 8px auto;
        font-color: black;
        font-weight: bold;
        font-size: 1.25em;
        text-align: center;
        vertical-align: top;
        min-height: 2.3em;
        padding: 0px 5%;
        line-height: 1.2em;
        display: -webkit-box;
        -webkit-line-clamp: 2;
        -webkit-box-orient: vertical;
        overflow: hidden;
    }
    a {
        color: inherit;
        vertical-align: bottom;
        margin:4px auto 8px auto;
        text-decoration: none;
    }
    </style>
    """

    def __init__(
        self, exp_container: str, preview_figure_patterns: Sequence[str] | None = None
    ) -> None:
        self.exp_container = exp_container
        self.preview_figure_patterns = preview_figure_patterns

        # Extract the TUID and experiment name from the directory name
        name = os.path.basename(exp_container)
        self.tuid = name[: self.tuid_length]
        self.exp_name = name[self.tuid_length + 1 :]

        # Find all figures for this experiment container
        self.fig_paths = self.find_fig_paths()

        # Prepare image sources for JS
        self.img_srcs = [
            dashboard_displayable_fig_url(fig_path) for fig_path in self.fig_paths
        ]

        # Generate the URL for opening the file browser
        self.href_url = exp_container_filebrowser_url(exp_container)

        # Make a root
        self.root = self.create_html()

    def find_fig_paths(self, max_count: int = 1) -> list[str]:
        """Find all figure paths for this experiment container.

        Limits the number of opened and returned figures to `max_count` to avoid
        performance issues.
        """
        figs: list[str] = []
        for path in fig_paths_from_exp_container(
            self.exp_container, preview_figure_patterns=self.preview_figure_patterns
        ):
            figs.append(str(path))
            if len(figs) >= max_count:
                break
        return figs

    @property
    def figure_html(self) -> str:
        """HTML of the figure in the container.

        This is implemented as either the HTML of the first figure, passed to
        {func}`.create_figure_div`, or the raw SVG HTML of a folder icon if no figures
        are found.
        """
        if len(self.img_srcs) > 0:
            return create_figure_div(url=self.img_srcs[0]).text
        else:
            with open(self.folder_icon_path) as f:
                return f.read()

    def create_html(self) -> HTML:
        """HTML representation of the figure of the container."""
        html = self.html_template.format(
            href_url=self.href_url,
            width=self.width,
            height=self.height,
            figure_html=self.figure_html,
            tuid=self.tuid,
            exp_name=self.exp_name,
        )
        styles = {
            "padding": "6px",
            "border": "1px solid #e8ecf2",
            "border-radius": "16px",
            "box-shadow": "inset 0 1px 2px #ffffff50, 0 2px 4px #00000030",
        }
        return HTML(
            self.style + html, styles=styles, stylesheets=[get_stylesheet("base.css")]
        )
