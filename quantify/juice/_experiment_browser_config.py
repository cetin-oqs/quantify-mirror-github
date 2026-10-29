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
    """

    filename: ClassVar[str] = "quantify-experiment-browser"
    """The name of the experiment browser configuration file."""

    displayed_data_dirs: dict[str, str] = DEFAULT_DISPLAYED_DATA_DIRS
    """Data directories selectable in the experiment browser, keyed by display label.

    The first entry is selected by default. If empty, falls back to
    ``{"Default": "/home/user/shared/data/quantify"}``.
    """

    @model_validator(mode="after")
    def validate_displayed_data_dirs(self) -> Self:
        dirs = self.displayed_data_dirs or DEFAULT_DISPLAYED_DATA_DIRS
        self.displayed_data_dirs = {
            label: str(Path(path).expanduser()) for label, path in dirs.items()
        }
        return self
