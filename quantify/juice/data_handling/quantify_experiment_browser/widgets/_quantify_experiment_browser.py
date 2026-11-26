# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""File explorer widget for the experiment_browser module."""

from collections.abc import Sequence
import logging
import os
from pathlib import Path

from orangeqs.juice.dashboard.utils import get_stylesheet
import panel as pn

from quantify.juice._experiment_browser_config import QuantifyExperimentBrowserConfig
from quantify.juice.data_handling._experiment_containers import (
    exp_container_filebrowser_url,
)

from ._experiment_container_entry import (
    ExperimentContainer,
    ExperimentContainerCard,
)

logger = logging.getLogger(__name__)


class QuantifyExperimentBrowserWidget:
    """Panel widget for browsing experiment directories as cards."""

    max_days: int = 5
    """The maximum number of historical days to show."""

    def __init__(
        self, root_dir: str | None = None, root_dirs: dict[str, str] | None = None
    ) -> None:
        config = QuantifyExperimentBrowserConfig.load()
        self.preview_figure_patterns = config.preview_figure_patterns
        if root_dirs is None:
            if root_dir is not None:
                root_dirs = {"Default": root_dir}
            else:
                root_dirs = config.displayed_data_dirs
        self.root_dirs = root_dirs
        self.root_dir = root_dir or next(iter(root_dirs.values()))

        # Dropdown shows display labels, value is the folder path
        self.selector = pn.widgets.Select(
            options=self.root_dirs,
            value=self.root_dir,
            width=250,
            margin=(0, 5),
            align="center",
        )
        self.selector.param.watch(self._on_select, "value")

        self.title_pane = self.create_title(
            self.root_dir,
            display_label=self.display_label,
            max_days=self.max_days,
            max_entries_per_day=SingleDateRow.max_experiment_containers_per_day,
        )
        self.title_root = pn.Column(
            pn.Row(
                pn.pane.HTML(
                    "<b>Browse Data Directory:</b>",
                    margin=(0, 5),
                    align="center",
                    styles={"font-size": "1.25em"},
                ),
                self.selector,
            ),
            self.title_pane,
        )
        self.filebrowser_root = self.create_browser(
            self.list_date_dirs(self.root_dir, self.max_days),
            preview_figure_patterns=self.preview_figure_patterns,
        )

    def _on_select(self, event) -> None:  # noqa: ANN001
        self.root_dir = event.new
        self.title_pane.object = self.create_title(
            self.root_dir,
            display_label=self.display_label,
            max_days=self.max_days,
            max_entries_per_day=SingleDateRow.max_experiment_containers_per_day,
        ).object
        self.filebrowser_root.objects = self.create_browser(
            self.list_date_dirs(self.root_dir, self.max_days),
            preview_figure_patterns=self.preview_figure_patterns,
        ).objects

    @property
    def display_label(self) -> str:
        """Display label of the currently selected data directory."""
        for label, path in self.root_dirs.items():
            if path == self.root_dir:
                return label
        return ""

    @staticmethod
    def list_date_dirs(root_dir: str, limit: int) -> list[str]:
        """List absolute paths to directories in quantify data directory.

        These directories are the unique for each date on which an experiment was
        performed.

        Returned entries are sorted by date (newest first).
        """
        try:
            entries = os.scandir(os.path.abspath(root_dir))
            # This filter is taken from `quantify.data.handling.get_tuids_containing`
            entries = filter(
                lambda x: (
                    os.path.basename(x).isdigit() and len(os.path.basename(x)) == 8
                ),
                entries,
            )
            return sorted(
                (entry.path for entry in entries),
                reverse=True,  # new to old
            )[:limit]

        except Exception:
            return list()

    @staticmethod
    def create_title(
        root_dir: str, max_days: int, max_entries_per_day: int, display_label: str = ""
    ) -> pn.pane.HTML:
        """Create HTML of the title."""
        html = f"""
        <div>
            <b>{display_label}</b>: <a href={exp_container_filebrowser_url(root_dir)}>{root_dir}</a>
        </div>
        <div>
            <i>(Showing latest {max_entries_per_day} experiments of last {max_days} days.)</i>
        </div>
        """  # noqa: E501  (lines can be too long)
        logger.debug(f"Generated HTML: {html}")
        return pn.pane.HTML(html)

    @staticmethod
    def create_browser(
        date_dirs: list[str],
        spacing: int = 5,
        preview_figure_patterns: Sequence[str] | None = None,
    ) -> pn.Column:
        entries: list[pn.Column | pn.layout.Spacer] = []
        for date_dir in date_dirs:
            entries.append(SingleDateRow(date_dir, preview_figure_patterns).root)
            entries.append(pn.layout.Spacer(height=spacing))
        return pn.Column(*entries)


class SingleDateRow:
    """Panel widget for a single row of experiment containers for a single date."""

    max_experiment_containers_per_day: int = 20
    """The maximum number of experiments to show in a row."""

    title_style_html = """
        <style>
        a {
            color: inherit;
            text-decoration: none;
        }
        h2 {
            margin: auto;
            text-align: center
            transition: transform 0.05s
        }
        h2:hover {
            transform: scale(1.05)
        }
        </style>
    """

    row_style = {
        "box-shadow": "inset 0px 1px 2px #fbfbfb4f",
        "border-radius": "1em",
    }

    scrollable_row_style = {
        # Small margin prevents overlap of shadow and scrollbar
        "margin": "0px 1em 6px 1em",
    }

    def __init__(
        self, date_dir: str, preview_figure_patterns: Sequence[str] | None = None
    ) -> None:
        self.date_dir = date_dir
        # Root dir is just the parent of each date dir
        self.root_dir = str(Path(date_dir).parent)
        self.exp_containers = self.get_exp_containers(
            self.date_dir,
            self.max_experiment_containers_per_day,
            preview_figure_patterns,
        )

        self.root = self.create_single_date_row()

    @property
    def title_root(self) -> pn.pane.HTML:
        """HTML of the title, which redirects to the directory."""
        ref_html = f"""
        <a href={exp_container_filebrowser_url(self.date_dir)}>
            <h2>{os.path.basename(self.date_dir)}</h2>
        </a>
        """
        html = self.title_style_html + ref_html
        logger.debug(f"Generated HTML: {html}")
        return pn.pane.HTML(html)

    def create_single_date_row(self) -> pn.Column:
        """Panel view of the row."""
        row_entries: list[ExperimentContainerCard | pn.layout.Spacer] = []
        for container in self.exp_containers:
            row_entries.append(container.root)
            row_entries.append(pn.layout.Spacer(width=5))
        return pn.Column(
            self.title_root,
            pn.Row(
                *row_entries,
                scroll=True,
                sizing_mode="stretch_width",
                styles=self.scrollable_row_style,
            ),
            pn.layout.Spacer(height=6),
            sizing_mode="stretch_width",
            styles=self.row_style,
            stylesheets=[get_stylesheet("base.css")],
            css_classes=["block"],
        )

    @staticmethod
    def get_exp_containers(
        date_dir: str, limit: int, preview_figure_patterns: Sequence[str] | None = None
    ) -> list[ExperimentContainer]:
        """Return a list of card dicts for the template."""
        cards: list[ExperimentContainer] = []
        try:
            entries = os.listdir(date_dir)
            subdirs = [
                os.path.join(date_dir, entry)
                for entry in entries
                if os.path.isdir(os.path.join(date_dir, entry))
            ]
            subdirs = sorted(subdirs, reverse=True)[:limit]
        except Exception:
            subdirs = []
        for subdir in subdirs:
            cards.append(ExperimentContainer(subdir, preview_figure_patterns))
        return cards
