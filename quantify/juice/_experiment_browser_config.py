# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Configuration for the Quantify experiment browser dashboard page."""

from pathlib import Path
from typing import ClassVar, Self

from orangeqs.juice.settings import Configurable
from pydantic import model_validator

DEFAULT_DISPLAYED_DATA_DIRS: dict[str, str] = {
    "Default": "/home/user/shared/data/quantify"
}
"""Data directories shown when none are configured."""


class QuantifyExperimentBrowserConfig(Configurable):
    """Configuration of the Quantify experiment browser.

    Loaded from files matching ``<priority>-quantify-experiment-browser.toml``, e.g.

    .. code-block:: toml

        [displayed_data_dirs]
        "Default" = "/home/user/shared/data/quantify"
        "Other setup" = "/home/user/shared/data/other_setup"

        preview_figure_patterns = ["*/figs_mpl/*.png", "*.png", "*.svg"]
    """

    filename: ClassVar[str] = "quantify-experiment-browser"
    """The name of the experiment browser configuration file."""

    displayed_data_dirs: dict[str, str] = DEFAULT_DISPLAYED_DATA_DIRS
    """Data directories selectable in the experiment browser, keyed by display label.

    The first entry is selected by default. If empty, falls back to
    ``{"Default": "/home/user/shared/data/quantify"}``.
    """

    preview_figure_patterns: list[str] = ["*/figs_mpl/*.png"]
    """Glob patterns for the preview figure of a container; the first match wins.

    Patterns are relative to the experiment container; invalid ones are ignored.
    """

    @model_validator(mode="after")
    def validate_displayed_data_dirs(self) -> Self:
        dirs = self.displayed_data_dirs or DEFAULT_DISPLAYED_DATA_DIRS
        self.displayed_data_dirs = {
            label: str(Path(path).expanduser()) for label, path in dirs.items()
        }
        return self
