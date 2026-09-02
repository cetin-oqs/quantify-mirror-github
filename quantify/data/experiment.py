# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Utilities for managing experiment data."""

from __future__ import annotations

import os
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal
import warnings

from quantify.data.constants import METADATA_FILENAME, SNAPSHOT_FILENAME
from quantify.data.handling import (
    DATASET_NAME,
    create_exp_folder,
    load_dataset,
    locate_experiment_container,
    write_dataset,
)
from quantify.data.handling import snapshot as create_snapshot
from quantify.data.types import TUID
from quantify.utilities.general import (
    compression_openers,
    compression_suffixes,
    load_json,
    save_json,
)

if TYPE_CHECKING:
    import xarray as xr

JSONType = dict[str, Any] | list[Any] | str | int | float | bool | None


class QuantifyExperiment:
    """
    Class which represents all data related to an experiment. This allows the user to
    run experiments and store data without the
    `quantify.measurement.control.MeasurementControl`. The class serves as an
    initial interface for other data storage backends.
    """

    def __init__(self, tuid: str | None, dataset: xr.Dataset | None = None) -> None:
        """
        Creates an instance of the QuantifyExperiment.

        Parameters
        ----------
        tuid
            TUID to use
        dataset
            If the TUID is None, use the TUID from this dataset

        """
        if tuid is None:
            self.tuid = TUID(dataset.tuid)  # type: ignore
            self.dataset = dataset
        else:
            self.tuid = TUID(tuid)
            self.dataset = None
        self.tuid = TUID(self.tuid)

    def __repr__(self) -> str:
        classname = ".".join([self.__module__, self.__class__.__qualname__])
        idx = f"{id(self)}x"
        return f"<{classname} at %x{idx}>: TUID {self.tuid}"

    @property
    def experiment_directory(self) -> Path:
        """
        Returns a path to the experiment directory containing the TUID set within
        the class.

        Returns
        -------
        :

        """
        experiment_directory = locate_experiment_container(tuid=self.tuid)
        return Path(experiment_directory)

    @property
    def experiment_name(self) -> str:
        """The name of the experiment."""
        location = locate_experiment_container(tuid=self.tuid)
        name = location[location.find(self.tuid) + len(self.tuid) + 1 :]
        return name

    def _get_or_create_experiment_directory(self, name: str = "") -> Path:
        """
        Create the experiment directory containing the TUID set within the class,
        if it does not exist already.

        To be used by methods that write/save. The experiment directory will be
        created on the first write/save, not before. Methods that load should not
        create an experiment directory.

        name:
            Readable name given to the datafile

        Returns
        -------
        :
            The path to the experiment directory.

        """
        try:
            experiment_directory = self.experiment_directory
        except FileNotFoundError:
            experiment_directory = create_exp_folder(tuid=self.tuid, name=name)

        return Path(experiment_directory)

    def load_dataset(self) -> xr.Dataset:
        """
        Loads the quantify dataset associated with the TUID set within
        the class.

        Returns
        -------
        :

        Raises
        ------
        FileNotFoundError
            If no file with a dataset can be found

        """
        self.dataset = load_dataset(self.tuid)
        return self.dataset

    def write_dataset(self, dataset: xr.Dataset) -> None:
        """
        Writes the quantify dataset to the directory specified by
        `~.experiment_directory`.

        Parameters
        ----------
        dataset
            The dataset to be written to the directory

        """
        name = dataset.attrs.get("name", "")
        path = self._get_or_create_experiment_directory(name=name) / DATASET_NAME
        write_dataset(path, dataset)

    def load_snapshot(self) -> JSONType:
        """
        Loads the snapshot from the directory specified by
        `~.experiment_directory`.

        Returns
        -------
        :
            The loaded snapshot from disk

        Raises
        ------
        FileNotFoundError
            If no file with a snapshot can be found

        """
        return load_json(full_path=self.experiment_directory / SNAPSHOT_FILENAME)

    def save_snapshot(
        self,
        snapshot: dict[str, Any] | None = None,
        compression: Literal[None, "none", "bz2", "gzip", "lzma"] = None,
    ) -> None:
        """
        Writes the snapshot to disk as specified by
        `~.experiment_directory`.

        Parameters
        ----------
        snapshot
            The snapshot to be written to the directory
        compression
            The compression type to use. Can be one of 'gzip', 'bz2', 'lzma',
            'none' (no compression).
            Defaults to None, which means no compression.

        """
        if snapshot is None:
            snapshot = create_snapshot()
        save_json(
            directory=self._get_or_create_experiment_directory(),
            filename=SNAPSHOT_FILENAME,
            data=snapshot,
            compression=compression,  # type: ignore
        )

    def set_metadata(
        self,
        categories: list[str],
        title: str | None = None,
        description: str | None = None,
        override: bool = False,
    ) -> str:
        """
        Sets metadata for the experiment, labelling it with categories, an
        optional title, and an optional description.

        Parameters
        ----------
        categories
            List of categories that label the experiment (e.g. "worth_reporting").
        title
            Title for the experiment.
        description
            Description/note/comment for the experiment.
        override
            If True, replaces any existing metadata. If False, merges with any
            existing metadata (categories are merged without duplicates).
            Defaults to False, since replacing is destructive; a warning is
            emitted when explicitly set to True.

        Returns
        -------
        :
            The metadata file path.

        Raises
        ------
        ValueError
            If the resulting metadata would be empty.

        """
        tuid_metadata = {}
        if override:
            warnings.warn(
                "override=True will replace any existing metadata for this experiment. "
                "Use override=False (the default) to merge with existing metadata "
                "instead.",
                UserWarning,
                stacklevel=2,
            )
        if not override:
            try:
                tuid_metadata = self.load_metadata()
                if categories:
                    for category in categories:
                        if category not in tuid_metadata["categories"]:
                            tuid_metadata["categories"].append(category)
                if title:
                    tuid_metadata["title"] = title
                if description:
                    tuid_metadata["description"] = description
            except FileNotFoundError:
                pass

        if not tuid_metadata:
            tuid_metadata = {
                "tuid": self.tuid,
                "categories": categories,
                "title": title,
                "description": description,
            }

        if tuid_metadata:
            self.save_metadata(tuid_metadata)
        else:
            raise ValueError("Unable to save metadata due to empty metadata.")
        return str(self.experiment_directory / METADATA_FILENAME)

    def load_metadata(self) -> dict[str, Any]:
        """
        Loads the metadata from the directory specified by
        `~.experiment_directory`.

        Returns
        -------
        :
            The loaded metadata from disk. None if no file is found.

        Raises
        ------
        FileNotFoundError
            If no file with metadata can be found

        """
        metadata = load_json(full_path=self.experiment_directory / METADATA_FILENAME)
        if not isinstance(metadata, dict):
            raise TypeError(
                f"Expected metadata to be a dict, got {type(metadata).__name__}"
            )
        return metadata

    def save_metadata(
        self,
        metadata: dict[str, Any] | None = None,
        compression: Literal[None, "none", "bz2", "gzip", "lzma"] = "none",
    ) -> None:
        """
        Writes the metadata to disk as specified by
        `~.experiment_directory`.

        Parameters
        ----------
        metadata
            The metadata to be written to the directory
        compression
            Compression to be used. For details see `~.save_json`.

        """
        save_json(
            directory=self._get_or_create_experiment_directory(),
            filename=METADATA_FILENAME,
            data=metadata,
            compression=compression,
        )

    def load_text(self, rel_path: str) -> str:
        """
        Loads a string from a text file from the path specified by
        `~.experiment_directory` / rel_path.

        Parameters
        ----------
        rel_path
            path relative to the base directory of the experiment,
            e.g. "data.json" or "my_folder/data.txt"

        Returns
        -------
        :
            The loaded text from disk

        Raises
        ------
        FileNotFoundError
            If no file can be found at `rel_path`

        """
        file_path = self.experiment_directory / rel_path

        for compression, opener in compression_openers.items():
            compressed_path = Path(str(file_path) + compression_suffixes[compression])
            if compressed_path.exists():
                with opener(compressed_path, "rt", encoding="utf-8") as file:
                    text = file.read()
                return text

        raise FileNotFoundError(
            "File not found in any format:\n"
            + "\n".join(
                f"  {file_path!s}{compression_suffixes[compression]}"
                for compression in compression_openers
            )
        )

    def save_text(
        self,
        text: str,
        rel_path: str,
        compression: Literal[None, "none", "bz2", "gzip", "lzma"] = "none",
    ) -> None:
        """
        Saves a string to a text file in the path specified by
        `~.experiment_directory` / rel_path.

        Parameters
        ----------
        text
            text to be saved
        rel_path
            path relative to the base directory of the experiment,
            e.g. "data.json" or "my_folder/data.txt"
        compression
            Compression to be used. For details see `~.save_json`.

        """
        if compression is None:
            compression = "none"

        directory = (self._get_or_create_experiment_directory() / rel_path).parent
        os.makedirs(directory, exist_ok=True)
        file_path = self.experiment_directory / (
            rel_path + compression_suffixes[compression]
        )

        with compression_openers[compression](
            file_path, "wt", encoding="utf-8"
        ) as file:
            file.write(text)
