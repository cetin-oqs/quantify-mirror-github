# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""
Widget for a single experiment container entry.

An experiment container represents a single experiment with a single TUID, and is a
single directory in the quantify data store.
"""

from collections.abc import Callable, Sequence
from html import escape
import itertools
import os
from pathlib import Path

from orangeqs.juice.dashboard.utils import get_stylesheet
from panel.pane import HTML
from panel.reactive import ReactiveHTML
import param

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


class ExperimentContainerCard(ReactiveHTML):
    """
    Card showing a figure, TUID and name of an experiment container.

    Clicking the card opens the container in the file browser. If the container has
    more than one figure, triangles on the left and right of the figure browse
    through them: clicking one calls `on_step` with -1 or +1.
    """

    figure = param.ClassSelector(
        class_=HTML,
        doc="Pane with the HTML of the figure shown, a pane as it renders raw HTML.",
    )
    href_url = param.String(default="", doc="URL opened when clicking the card.")
    tuid = param.Parameter()
    exp_name = param.Parameter()
    card_width = param.Integer(default=250, doc="Width of the card, in pixels.")
    card_height = param.Integer(default=275, doc="Height of the card, in pixels.")
    nav_display = param.Selector(
        default="none",
        objects=["none", "flex"],
        doc="CSS display of the triangles, 'none' to hide them.",
    )

    # The triangles are outside the link, so clicking them does not open the card
    _template = """
    <div id="card" class="card"
        style="width: ${card_width}px; height: ${card_height}px;">
        <a id="link" href="${href_url}">
            <div class="card-content">
                <div id="figure" class="figure">${figure}</div>
                <div id="tuid" class="tuid">${tuid}</div>
                <div id="exp_name" class="exp-name">${exp_name}</div>
            </div>
        </a>
        <button id="previous" class="nav previous" title="Previous figure"
            aria-label="Previous figure" style="display: ${nav_display};"
            onclick="${_show_previous}">◀</button>
        <button id="next" class="nav next" title="Next figure"
            aria-label="Next figure" style="display: ${nav_display};"
            onclick="${_show_next}">▶</button>
    </div>
    """

    css: str = """
    .card {
        position: relative;
    }
    .card-content {
        position: relative;
        display: flex;
        flex-direction: column;
        height: 100%;
        justify-items: center;
        transition: transform .05s;
    }
    /* Zoom only the content, the triangles stay within the card */
    .card-content:hover {
        transform: scale(1.05);
    }
    .figure {
        /* The space above the TUID, in which the figure is centered */
        position: absolute;
        top: 0;
        left: 0;
        right: 0;
        bottom: 5.5em;
        display: flex;
        flex-direction: column;
        justify-content: center;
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
        text-decoration: none;
    }
    .nav {
        /* Strips along the full left and right side of the card, up to its border
           (the card has a padding of 6px) */
        position: absolute;
        top: -6px;
        bottom: -6px;
        align-items: center;
        justify-content: center;
        width: 28px;
        padding: 0;
        border: none;
        background: transparent;
        color: #999;
        font-size: 14px;
        cursor: pointer;
        z-index: 1;
    }
    .nav:hover {
        background: #0000000d;
        color: #000;
    }
    .previous {
        left: -6px;
        border-radius: 16px 0 0 16px;
    }
    .next {
        right: -6px;
        border-radius: 0 16px 16px 0;
    }
    """
    """Style of the card, in a separate stylesheet as the template is a shadow DOM."""

    def __init__(
        self, on_step: Callable[[int], None] | None = None, **params: object
    ) -> None:
        super().__init__(**params)
        self._on_step = on_step

    def _show_previous(self, _event: object) -> None:
        if self._on_step is not None:
            self._on_step(-1)

    def _show_next(self, _event: object) -> None:
        if self._on_step is not None:
            self._on_step(1)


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

    nav_margin: int = 22
    """Horizontal margin around the figure, in pixels, for the triangles to browse
    figures. Only applied if there is more than one figure."""

    icon_html_template: str = """
    <div style="display: flex; justify-content: center;">{icon}</div>
    """
    """Centers the folder icon horizontally, the card centers it vertically."""

    def __init__(
        self, exp_container: str, preview_figure_patterns: Sequence[str] | None = None
    ) -> None:
        self.exp_container = exp_container
        self.preview_figure_patterns = preview_figure_patterns

        # Extract the TUID and experiment name from the directory name
        name = os.path.basename(exp_container)
        self.tuid = name[: self.tuid_length]
        self.exp_name = name[self.tuid_length + 1 :]

        # Find the first two figures only: the first is shown, the second tells
        # whether there is more than one to browse through. The others are found
        # when browsing, see `step_figure`.
        self.fig_paths = self.find_fig_paths(max_count=2)
        self.fig_index = 0
        """Index in `fig_paths` of the figure that is shown."""

        # Generate the URL for opening the file browser
        self.href_url = exp_container_filebrowser_url(exp_container)

        # Make a root, of which the figure pane is updated when browsing figures
        self.figure_pane = HTML(
            self.figure_html,
            sizing_mode="stretch_width",
            margin=(0, self.nav_margin if self.has_multiple_figures else 0),
        )
        self.root = self.create_html()

    @property
    def has_multiple_figures(self) -> bool:
        """Whether the container has more than one figure to browse through."""
        return len(self.fig_paths) > 1

    @property
    def img_srcs(self) -> list[str]:
        """URLs of the figures found so far, in the same order as `fig_paths`."""
        return [dashboard_displayable_fig_url(path) for path in self.fig_paths]

    def find_fig_paths(self, max_count: int | None = 1) -> list[str]:
        """Find the figure paths for this experiment container.

        Limits the number of opened and returned figures to `max_count` to avoid
        performance issues, or returns all of them if `max_count` is None.
        """
        paths = fig_paths_from_exp_container(
            self.exp_container, preview_figure_patterns=self.preview_figure_patterns
        )
        return [str(path) for path in itertools.islice(paths, max_count)]

    def step_figure(self, step: int) -> None:
        """Show the figure `step` positions further, wrapping around at the ends.

        Only the figures needed are looked up: all of them only when wrapping around
        from the first to the last figure, or from the last to the first. The figure
        itself is only loaded by the browser once it is shown.
        """
        if not self.fig_paths:
            return
        index = self.fig_index + step
        if index < 0:
            self.fig_paths = self.find_fig_paths(max_count=None)
            index = index % len(self.fig_paths) if self.fig_paths else 0
        elif index >= len(self.fig_paths):
            self.fig_paths = self.find_fig_paths(max_count=index + 1)
            if index >= len(self.fig_paths):
                index = 0
        self.fig_index = index
        self.figure_pane.object = self.figure_html

    @property
    def figure_html(self) -> str:
        """HTML of the figure in the container.

        This is implemented as either the HTML of the figure that is shown, passed to
        {func}`.create_figure_div`, or the raw SVG HTML of a folder icon if no figures
        are found.
        """
        if self.fig_paths:
            url = dashboard_displayable_fig_url(self.fig_paths[self.fig_index])
            return create_figure_div(url=url).text
        with open(self.folder_icon_path) as f:
            return self.icon_html_template.format(icon=f.read())

    def create_html(self) -> ExperimentContainerCard:
        """Card representing the container, showing its figure."""
        styles = {
            "padding": "6px",
            "border": "1px solid #e8ecf2",
            "border-radius": "16px",
            "box-shadow": "inset 0 1px 2px #ffffff50, 0 2px 4px #00000030",
        }
        return ExperimentContainerCard(
            on_step=self.step_figure,
            figure=self.figure_pane,
            href_url=self.href_url,
            tuid=HTML(escape(self.tuid), margin=0),
            exp_name=HTML(escape(self.exp_name), margin=0),
            card_width=self.width,
            card_height=self.height,
            nav_display="flex" if self.has_multiple_figures else "none",
            styles=styles,
            stylesheets=[get_stylesheet("base.css"), ExperimentContainerCard.css],
        )
