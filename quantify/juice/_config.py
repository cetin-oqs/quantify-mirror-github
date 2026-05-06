# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Configuration class for device and instruments settings. To be expanded later."""

from pathlib import Path
from typing import ClassVar

from orangeqs.juice.settings import Configurable
from pydantic import model_validator
from typing_extensions import Self


class DeviceAndInstrumentsConfig(Configurable):
    """
    General configuration file for the Device and Instruments extension.

    This configuration file is still experimental, it will be exposed in the future.
    """

    filename: ClassVar[str] = "device-and-instruments"
    """The name of the device and instruments configuration file."""

    quantify_data_dir: str = "~/shared/data/quantify"
    """Path to the Quantify data directory.

    This entry does *not* set the quantify data directory. To set the quantify data
    directory, use {func}`quantify.data.handling.set_datadir`.
    """

    @model_validator(mode="after")
    def validate_quantify_data_dir(self) -> Self:
        self.quantify_data_dir = str(Path(self.quantify_data_dir).expanduser())
        return self
