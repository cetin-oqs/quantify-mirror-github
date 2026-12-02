# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
# pylint: disable=all
"""Module containing the analysis abstract base class and several basic analyses."""

from __future__ import annotations

from abc import ABCMeta
from concurrent.futures import Future, ThreadPoolExecutor
import contextlib
from copy import deepcopy
from dataclasses import dataclass
from enum import Enum
from functools import cached_property, wraps
import json
import logging
import os
from pathlib import Path
from textwrap import wrap
import threading
from typing import TYPE_CHECKING, Any, Self, overload
import warnings

from IPython.display import display
import lmfit
import matplotlib
from matplotlib.collections import QuadMesh
import matplotlib.pyplot as plt
from methodtools import lru_cache
import numpy as np
from qcodes.utils import NumpyJSONEncoder
from uncertainties import ufloat
import xarray as xr

from quantify.data.handling import (
    DATASET_NAME,
    MC_POINT_DIM,
    PROCESSED_DATASET_NAME,
    QUANTITIES_OF_INTEREST_NAME,
    _settable_names_v2,
    create_exp_folder,
    extract_parameter_from_snapshot,
    get_datadir,
    get_latest_tuid,
    is_dataset_v2,
    load_dataset,
    load_snapshot,
    locate_experiment_container,
    split_complex,
    to_gridded_dataset,
    write_dataset,
)
from quantify.data.types import TUID
from quantify.visualization import mpl_plotting as qpl
from quantify.visualization.SI_utilities import adjust_axeslabels_SI, set_cbarlabel

from .types import AnalysisSettings

if TYPE_CHECKING:
    from collections.abc import Hashable

    from matplotlib.colors import Colormap

FIGURES_LRU_CACHE_SIZE = 8

# Figures and fit results are saved to disk (slow I/O) on this shared background
# executor so that `save_figures_mpl`/`save_fit_results` don't block the calling
# (e.g. experiment) thread.
_BACKGROUND_SAVE_EXECUTOR = ThreadPoolExecutor(
    max_workers=2, thread_name_prefix="quantify-background-save"
)
# Matplotlib's Agg renderer (and `plt.close`, which mutates the global
# figure-manager registry) is not safe to use concurrently from multiple
# threads: rendering/saving two figures at once on different worker threads
# can corrupt the resulting images. Serialize all rendering/saving/closing of
# matplotlib figures through this lock, regardless of how many worker threads
# `_BACKGROUND_SAVE_EXECUTOR` has.
_PYPLOT_LOCK = threading.Lock()

# Tracks every future submitted to `_BACKGROUND_SAVE_EXECUTOR`, across all analysis
# instances, so `wait_for_all_background_saves` can be used without needing a
# reference to a particular analysis object (e.g. before deleting/moving the
# data directory, or at the end of a test session).
_ALL_BACKGROUND_SAVE_FUTURES: list[Future] = []
_ALL_BACKGROUND_SAVE_FUTURES_LOCK = threading.Lock()


def _track_background_save_future(future: Future) -> None:
    """
    Registers `future` in `_ALL_BACKGROUND_SAVE_FUTURES` and removes it once done.

    This function ensures that every future submitted to
    ``_ALL_BACKGROUND_SAVE_FUTURES`` is also removed from the list once it is
    done, preventing this memory leak.
    """
    with _ALL_BACKGROUND_SAVE_FUTURES_LOCK:
        _ALL_BACKGROUND_SAVE_FUTURES.append(future)

    def _discard(future: Future) -> None:
        # already removed, e.g. by `wait_for_all_background_saves`
        with _ALL_BACKGROUND_SAVE_FUTURES_LOCK, contextlib.suppress(ValueError):
            _ALL_BACKGROUND_SAVE_FUTURES.remove(future)

    # Registered outside the lock above: if `future` is already done, this
    # callback fires synchronously, right here, and would otherwise deadlock
    # trying to re-acquire the same (non-reentrant) lock.
    future.add_done_callback(_discard)


def wait_for_all_background_saves() -> None:
    """
    Blocks until all background figure- and fit-result-saving tasks submitted
    so far (by any analysis instance) have completed.

    Call this before code that depends on the saved files being present and
    stable on disk, e.g. before deleting or moving the data directory, or at
    the end of a test session.
    """
    with _ALL_BACKGROUND_SAVE_FUTURES_LOCK:
        futures = list(_ALL_BACKGROUND_SAVE_FUTURES)
        _ALL_BACKGROUND_SAVE_FUTURES.clear()
    for future in futures:
        future.result()


@dataclass
class _FiguresMplCache:
    __slots__ = ["axes", "figs", "initialized"]
    figs: dict[str, matplotlib.figure.Figure]  # type: ignore
    axes: dict[str, matplotlib.axes.Axes]  # type: ignore
    initialized: bool


# global configurations at the level of the analysis module
settings = AnalysisSettings(
    {
        "mpl_dpi": 450,  # define resolution of some matplotlib output formats
        # svg is superior but at least OneNote does not support it
        "mpl_fig_formats": ["png", "svg"],
        "mpl_exclude_fig_titles": False,
        "mpl_transparent_background": True,
        "save_fit_results": True,
        "save_figures_blocking": True,
        "save_fit_results_blocking": True,
    }
)
"""
For convenience the analysis framework provides a set of global settings.

For available settings see :class:`~BaseAnalysis`.
These can be overwritten for each instance of an analysis.

Examples
--------
>>> from quantify.analysis import base_analysis as ba
... ba.settings["mpl_dpi"] = 300  # set resolution of matplotlib figures
"""


class AnalysisSteps(Enum):
    """
    An enumerate of the steps executed by the :class:`~BaseAnalysis` (and the default
    for subclasses).

    The involved steps are:

    - ``AnalysisSteps.STEP_1_PROCESS_DATA`` (:meth:`BaseAnalysis.process_data`)
    - ``AnalysisSteps.STEP_2_RUN_FITTING``  (:meth:`BaseAnalysis.run_fitting`)
    - ``AnalysisSteps.STEP_3_ANALYZE_FIT_RESULTS`` (:meth:`BaseAnalysis.analyze_fit_results`)
    - ``AnalysisSteps.STEP_4_CREATE_FIGURES`` (:meth:`BaseAnalysis.create_figures`)
    - ``AnalysisSteps.STEP_5_ADJUST_FIGURES``  (:meth:`BaseAnalysis.adjust_figures`)
    - ``AnalysisSteps.STEP_6_SAVE_FIGURES``  (:meth:`BaseAnalysis.save_figures`)
    - ``AnalysisSteps.STEP_7_SAVE_QUANTITIES_OF_INTEREST`` (:meth:`BaseAnalysis.save_quantities_of_interest`)
    - ``AnalysisSteps.STEP_8_SAVE_PROCESSED_DATASET``  (:meth:`BaseAnalysis.save_processed_dataset`)
    - ``AnalysisSteps.STEP_9_SAVE_FIT_RESULTS`` (:meth:`BaseAnalysis.save_fit_results`)

    A custom analysis flow (e.g. inserting new steps) can be created by implementing
    an object similar to this one and overriding the
    :obj:`~BaseAnalysis.analysis_steps`.
    """  # noqa: E501

    # Variables must start with a letter but we want them to have sorted names
    # for auto-complete to indicate the execution order
    STEP_1_PROCESS_DATA = "process_data"
    STEP_2_RUN_FITTING = "run_fitting"
    STEP_3_ANALYZE_FIT_RESULTS = "analyze_fit_results"
    STEP_4_CREATE_FIGURES = "create_figures"
    STEP_5_ADJUST_FIGURES = "adjust_figures"
    STEP_6_SAVE_FIGURES = "save_figures"
    STEP_7_SAVE_QUANTITIES_OF_INTEREST = "save_quantities_of_interest"
    STEP_8_SAVE_PROCESSED_DATASET = "save_processed_dataset"
    STEP_9_SAVE_FIT_RESULTS = "save_fit_results"


class AnalysisMeta(ABCMeta):
    r"""Metaclass, whose purpose is to avoid storing large amount of figure in memory.

    By convention, analysis object stores figures in ``self.figs_mpl`` and
    ``self.axs_mpl`` dictionaries. This causes troubles for long-running operations,
    because figures are all in memory and eventually this uses all available memory of
    the PC. In order to avoid it, :meth:`BaseAnalysis.create_figures` and its
    derivatives are patched so that all the figures are put in LRU cache and
    reconstructed upon request to :code:`BaseAnalysis.figs_mpl` or
    :code:`BaseAnalysis.axs_mpl` if they were removed from the cache.

    Provided that analyses subclasses follow convention of figures being created in
    :meth:`BaseAnalysis.create_figures`, this approach should solve the memory issue
    and preserve reverse compatibility with present code.
    """

    def __new__(
        cls, name: str, bases: tuple[type, ...], namespace: dict, /, **kwargs
    ) -> AnalysisMeta:
        if "create_figures" in namespace:
            namespace = dict(namespace)
            create_figures_orig = namespace.pop("create_figures")

            @wraps(create_figures_orig)
            def create_figures_patched(self, *args, **kwargs) -> None:
                self._analyses_figures_cache().initialized = True
                self._creating_figures = True
                create_figures_orig(self, *args, **kwargs)
                self._creating_figures = False

            def _figs_axs_mpl(self):
                cache = self._analyses_figures_cache()
                if not cache.initialized and not self._creating_figures:
                    create_figures_patched(self)
                return cache

            def figs_mpl(self):
                return self._figs_axs_mpl.figs

            def axs_mpl(self):
                return self._figs_axs_mpl.axes

            namespace["_creating_figures"] = False
            namespace["_figs_axs_mpl"] = property(_figs_axs_mpl)
            namespace["figs_mpl"] = property(figs_mpl)
            namespace["axs_mpl"] = property(axs_mpl)
            namespace["create_figures"] = create_figures_patched

        return super().__new__(cls, name, bases, namespace, **kwargs)


class BaseAnalysis(metaclass=AnalysisMeta):
    """A template for analysis classes."""

    html_header_template = (
        '<h1>{name}</h1><p style="font-family: monospace">TUID: {tuid}</p>'
    )

    def _repr_html_(self) -> str:
        """
        An html representation of the analysis class.

        Shows the name of the analysis and TUID as well as the
        (.svg) figures generated by this analysis. Figures are saved on a
        background thread (see :meth:`save_figures_mpl`), so while that save
        is still in progress this shows a placeholder message instead;
        re-evaluating the repr (e.g. by re-displaying the object) once saving
        has completed will show the figures.
        """
        html = self.html_header_template.format(name=self.name, tuid=self.tuid)

        if any(not future.done() for future in self._figure_save_futures):
            return (
                html
                + "<p><i>Figures are still being saved. "
                + "Use `wait_for_figure_saves()` to wait for completion, or call "
                + "`display_figs_mpl()`.</i></p>"
            )

        # If self.TUID is not None, we assume the analysis was run and
        # figures have been generated.
        # if self.TUID is not None,  the self.analysis_dir exists/can be created.
        try:
            if self.tuid is not None:
                html += "<div>"
                figdir = os.path.join(self.analysis_dir, "figs_mpl")
                files = os.listdir(figdir)

                for fn in files:
                    if ".svg" in fn:
                        svg_path = os.path.join(figdir, fn)

                        with open(svg_path) as file:
                            svg_content = file.read()
                            html += f"<div>{svg_content}</div>"

                html += "</div>"
        except FileNotFoundError:
            # If there are no files generated because e.g., the analysis
            # never ran, we would like to avoid an error being raised.
            pass
        return html

    def __init__(
        self,
        dataset: xr.Dataset | None = None,
        tuid: TUID | str | None = None,
        label: str = "",
        settings_overwrite: dict | None = None,
        plot_figures: bool = True,
        dry_run: bool = False,
    ) -> None:
        """
        Initializes the variables used in the analysis and to which data is stored.

        .. warning::

            We highly discourage overriding the class initialization.
            If the analysis requires the user passing in any arguments, the
            :meth:`~quantify.analysis.base_analysis.BaseAnalysis.run()` should be
            overridden and extended (see its docstring for an example).

        .. rubric:: Settings schema:

        .. jsonschema:: https://gitlab.com/quantify-os/quantify/-/raw/main/quantify/analysis/schemas/AnalysisSettings.json#/configurations

        Parameters
        ----------
        dataset:
            an unprocessed (raw) quantify dataset to perform the analysis on.
        tuid:
            if no dataset is specified, will look for the dataset with the matching tuid
            in the data directory.
        label:
            if no dataset and no tuid is provided, will look for the most recent dataset
            that contains "label" in the name.
        settings_overwrite:
            A dictionary containing overrides for the global
            `base_analysis.settings` for this specific instance.
            See `Settings schema` above for available settings.
        plot_figures:
            Option to create and save figures for analysis.
        dry_run:
            Option to run the analysis without writing anything to disk, e.g.
            figures, the processed dataset, quantities of interest, fit results,
            and a copy of the raw dataset (when a ``dataset`` is passed in
            directly). When ``True``, nothing is written to disk.

        """
        # NB at least logging.basicConfig() needs to be called in the python kernel
        # in order to see the logger messages
        self.logger = logging.getLogger(self.name)

        self.label = label
        self.tuid = tuid

        # Allows individual setting per analysis instance
        # with defaults from global settings
        self.settings_overwrite = deepcopy(settings)
        # NB this also runs validation against the corresponding schema
        self.settings_overwrite.update(settings_overwrite or {})

        # Used to have access to a reference of the raw dataset, see also
        # self.extract_data
        self.dataset = dataset

        # Initialize an empty dataset for the processed data.
        # This dataset will be overwritten during the analysis.
        self.dataset_processed = xr.Dataset()

        # A dictionary to contain the outputs of any custom analysis
        self.analysis_result = {}

        # To be populated by a subclass
        self.quantities_of_interest = {}

        self.fit_results = {}

        self.plot_figures = plot_figures
        self.dry_run = dry_run

        # Tracks in-flight background figure-saving tasks, see `save_figures_mpl`.
        self._figure_save_futures: list[Future] = []
        # Tracks in-flight background fit-result-saving tasks, see `save_fit_results`.
        self._fit_result_save_futures: list[Future] = []

    def __repr__(self) -> str:
        """
        Return an unambiguous string representation of the BaseAnalysis object.

        Includes the analysis name and, if available, the TUID and label for
        debugging and reconstruction purposes.
        """
        if self.tuid is None:
            return f"{self.name}()"
        else:
            return f'{self.name}(tuid="{self.tuid}", label="{self.label}")'  # pyright: ignore

    analysis_steps = AnalysisSteps
    """
    Defines the steps of the analysis specified as an :class:`~enum.Enum`.
    Can be overridden in a subclass in order to define a custom analysis flow.
    See :class:`~quantify.analysis.base_analysis.AnalysisSteps` for a template.
    """

    @classmethod
    def load_fit_result(cls, tuid: TUID, fit_name: str) -> lmfit.model.ModelResult:
        """
        Load a saved :code:`lmfit.model.ModelResult` object from file. For analyses
        that use custom fit functions, the :code:`cls.fit_function_definitions` object
        must be defined in the subclass for that analysis.

        Parameters
        ----------
        tuid:
            The TUID reference of the saved analysis.
        fit_name:
            The name of the fit result to be loaded.

        Returns
        -------
        :
            The lmfit model result object.

        """
        analysis_dir = cls._get_analysis_dir(
            tuid=tuid, name=cls.__name__, create_missing=False
        )

        if not os.path.isdir(analysis_dir):
            raise FileNotFoundError(
                f"Analysis not found for this experiment ({analysis_dir} not found)."
            )

        results_dir = cls._get_results_dir(
            analysis_dir=analysis_dir, create_missing=False
        )

        if not os.path.isdir(results_dir):
            raise FileNotFoundError(
                f"No fit results found for this analysis ({results_dir} not found)."
            )

        result = lmfit.model.load_modelresult(
            os.path.join(results_dir, f"{fit_name}.txt")
        )
        return result

    @property
    def name(self) -> str:
        """The name of the analysis, used in data saving."""
        # used to store data and figures resulting from the analysis. Can be overwritten
        return self.__class__.__name__

    @staticmethod
    def _get_analysis_dir(tuid: TUID, name: str, create_missing: bool = True) -> str:
        """
        Generate an analysis dir based on a given tuid and analysis class name.

        Parameters
        ----------
        tuid:
            TUID of the analysis dir.
        name:
            The name of the analysis class.
        create_missing:
            If True, create the analysis dir if it does not already exist.

        """
        exp_folder = Path(locate_experiment_container(tuid, get_datadir()))
        analysis_dir = os.path.join(exp_folder, f"analysis_{name}")
        if create_missing and not os.path.isdir(analysis_dir):
            os.makedirs(analysis_dir)

        return analysis_dir

    @property
    def analysis_dir(self) -> str:
        """
        Analysis dir based on the tuid of the analysis class instance.
        Will create a directory if it does not exist.
        """
        if self.tuid is None:
            raise ValueError("Unknown TUID, cannot determine the analysis directory.")

        return self._get_analysis_dir(tuid=self.tuid, name=self.name)  # type: ignore

    @staticmethod
    def _get_results_dir(analysis_dir: str, create_missing: bool = True) -> str:
        """
        Generate an results dir based on a given analysis dir path.

        Parameters
        ----------
        analysis_dir:
            The path of the analysis directory.
        create_missing:
            If True, create the analysis dir if it does not already exist.

        """
        results_dir = os.path.join(analysis_dir, "fit_results")
        if create_missing and not os.path.isdir(results_dir):
            os.makedirs(results_dir)

        return results_dir

    @lru_cache(maxsize=FIGURES_LRU_CACHE_SIZE)
    def _analyses_figures_cache(self):
        return _FiguresMplCache({}, {}, False)

    @property
    def results_dir(self) -> str:
        """
        Analysis dirrectory for this analysis.
        Will create a directory if it does not exist.
        """
        return self._get_results_dir(analysis_dir=self.analysis_dir)

    @cached_property
    def cached_snapshot(self) -> dict[str, Any]:
        """
        Return the snapshot of the analysis.

        This is a cached property, meaning the snapshot can be accessed multiple times
        when running the analysis without requiring a reload of the snapshot.

        See :func:`~quantify.data.handling.load_snapshot` for details on how the
        snapshot is loaded.
        """
        if self.tuid is None:
            raise ValueError("Unknown TUID, cannot load snapshot.")
        return load_snapshot(tuid=TUID(self.tuid))

    def extract_parameter_value_from_snapshot(
        self, parameter_name: str, *, default: float | None = None
    ) -> float:
        """
        Extract a parameter value from the snapshot.

        Uses the :attr:`.cached_snapshot` and
        :func:`~quantify.data.handling.extract_parameter_from_snapshot` to extract
        the parameter value, and casts it to a float.

        Parameters
        ----------
        parameter_name:
            The name of the parameter to extract from the snapshot.
        default:
            The default value to return if the parameter is not found in the snapshot.
            If not provided and the parameter could not be found, an exception will be
            raised.

        Returns
        -------
        float
            The value of the specified parameter extracted from the snapshot, cast to
            a float.

        Raises
        ------
        FileNotFoundError
            If the snapshot file is not found and no default is provided.
        KeyError
            If the parameter is not found in the snapshot and no default is provided.
        """
        try:
            snap = self.cached_snapshot
        except FileNotFoundError:
            if default is None:
                raise
            self.logger.warning(
                "Error extracting parameter '%s': Could not find snapshot for TUID %s",
                parameter_name,
                self.tuid,
            )
            return default

        try:
            parameter = extract_parameter_from_snapshot(snap, parameter_name)
        except KeyError:
            if default is None:
                raise
            self.logger.warning(
                "Could not extract parameter '%s' from snapshot", parameter_name
            )
            return default

        return float(parameter["value"])

    def run(self) -> Self:
        """
        Execute analysis.

        This function is at the core of all analysis. It calls
        :meth:`~quantify.analysis.base_analysis.BaseAnalysis.execute_analysis_steps`
        which executes all the methods defined in the.

        First step of any analysis is always extracting data, that is not configurable.
        Errors in `extract_data()` are considered fatal for analysis.
        Later steps are configurable by overriding
        :attr:`~quantify.analysis.base_analysis.BaseAnalysis.analysis_steps`.
        Exceptions in these steps are logged and suppressed and analysis is considered
        partially successful.

        This function is typically called right after instantiating an analysis class.

        .. admonition:: Implementing a custom analysis that requires user input
            :class: dropdown, note

            When implementing your own custom analysis you might need to pass in a few
            configuration arguments. That should be achieved by overriding this
            function as show below.

            .. code-block:: python

                from quantify.analysis.base_analysis import BaseAnalysis
                from typing_extensions import Self


                class MyAnalysis(BaseAnalysis):
                    def run(self, optional_argument_one: float = 3.5e9):
                        # Save the value to be used in some step of the analysis
                        self.optional_argument_one = optional_argument_one

                        # Execute the analysis steps
                        self.execute_analysis_steps()
                        # Return the analysis object
                        return self

                    # ... other relevant methods ...

        Returns
        -------
        :
            The instance of the analysis object so that
            :meth:`~quantify.analysis.base_analysis.BaseAnalysis.run()`
            returns an analysis object.
            You can initialize, run and assign it to a variable on a
            single line:, e.g. :code:`a_obj = MyAnalysis().run()`.

        """
        # The following two lines must be included when when implementing a custom
        # analysis that requires passing in some (optional) arguments.
        self.execute_analysis_steps()
        return self

    def execute_analysis_steps(self) -> None:
        """
        Executes the methods corresponding to the analysis steps as defined by the
        :attr:`~quantify.analysis.base_analysis.BaseAnalysis.analysis_steps`.

        Intended to be called by `.run` when creating a custom analysis that requires
        passing analysis configuration arguments to
        :meth:`~quantify.analysis.base_analysis.BaseAnalysis.run`.

        The environment variable ``RAISE_ON_ANALYSIS_ERROR``, which can take values "0"
        or "1", controls what happens when an error occurs during one of the steps.
        When set to "0" it will only log the error and return a partial result,
        while if set to "1" it will raise the exception.
        Defaults to "0".
        """
        self.logger.debug(f"Executing `.analysis_steps` of {self.name}")
        self.logger.debug(f"extracting data: {self.extract_data}")
        self.extract_data()

        for i, method in enumerate(self.get_flow(), start=1):
            self.logger.debug(f"executing step {i}: {method}")
            try:
                method()
            except Exception as e:
                if os.environ.get("RAISE_ON_ANALYSIS_ERROR", "0") == "1":
                    self.logger.exception(
                        f"Exception was raised while executing analysis step {i} "
                        f'("{method}"). Terminating analysis.'
                    )
                    raise e
                self.logger.exception(
                    f"Exception was raised while executing analysis step {i} "
                    f'("{method}"). Terminating analysis and returning partial result.'
                )
                return

    def get_flow(self) -> tuple:
        """
        Returns a tuple with the ordered methods to be called by run analysis.
        Only return the figures methods if :code:`self.plot_figures` is :code:`True`.
        Only return the saving methods if :code:`self.dry_run` is :code:`False`.
        """
        return tuple(
            getattr(self, elm.value)
            for elm in self.analysis_steps
            if self._should_execute_step(elm.value)
        )

    def _should_execute_step(self, step: str) -> bool:
        """
        Returns True if the step should be executed based on the current settings.

        Parameters
        ----------
        step:
            The name of the step to check.

        """
        is_save_step = "save" in step
        is_figures_step = "figures" in step

        if is_save_step and self.dry_run:
            return False
        return not (is_figures_step and not self.plot_figures)

    def extract_data(self) -> None:
        """
        If no `dataset` is provided, populates :code:`.dataset` with data from
        the experiment matching the tuid/label.

        This method should be overwritten if an analysis does not relate to a single
        datafile.
        """
        if self.dataset is not None:
            # FIXME: to be replaced by a validate_dateset see #187
            if "tuid" not in self.dataset.attrs:
                raise AttributeError('Invalid dataset, missing the "tuid" attribute')

            self.tuid = TUID(self.dataset.attrs["tuid"])
            # an experiment container is required to store output of the analysis.
            # it is possible for this not to exist for a custom dataset as it can
            # come from a source outside of the data directory.
            if not self.dry_run:
                try:
                    locate_experiment_container(self.tuid)
                except FileNotFoundError:
                    # if the file did not exist, an experiment folder is created
                    # and a copy of the dataset is stored there.
                    exp_folder = create_exp_folder(
                        tuid=self.tuid, name=self.dataset.name
                    )
                    write_dataset(
                        path=os.path.join(exp_folder, DATASET_NAME),
                        dataset=self.dataset,
                    )

        if self.dataset is None:
            # if no TUID is specified use the label to search for the latest file with
            # a match.
            if self.tuid is None:
                self.tuid = get_latest_tuid(contains=self.label)
            # Keep a reference to the original dataset.
            self.dataset = load_dataset(tuid=self.tuid)  # type: ignore

    def process_data(self) -> None:
        """
        To be implemented by subclasses.

        Should process, e.g., reshape, filter etc. the data
        before starting the analysis.
        """

    def run_fitting(self) -> None:
        """
        To be implemented by subclasses.

        Should create fitting model(s) and fit data to the model(s) adding the result
        to the :code:`.fit_results` dictionary.
        """

    def _add_fit_res_to_qoi(self) -> None:
        if len(self.fit_results) > 0:
            self.quantities_of_interest["fit_result"] = {}
            for fr_name, fit_result in self.fit_results.items():
                res = flatten_lmfit_modelresult(fit_result)
                self.quantities_of_interest["fit_result"][fr_name] = res

    def analyze_fit_results(self) -> None:
        """
        To be implemented by subclasses.

        Should analyze and process the :code:`.fit_results` and add the quantities of
        interest to the :code:`.quantities_of_interest` dictionary.
        """

    def create_figures(self) -> None:
        """
        To be implemented by subclasses.

        Should generate figures of interest. matplolib figures and axes objects should
        be added to the :code:`.figs_mpl` and :code:`axs_mpl` dictionaries.,
        respectively.
        """

    def adjust_figures(self) -> None:
        """
        Perform global adjustments after creating the figures but
        before saving them.

        By default applies `mpl_exclude_fig_titles` and `mpl_transparent_background`
        from :code:`.settings_overwrite` to any matplotlib figures in
        :code:`.figs_mpl`.

        Can be extended in a subclass for additional adjustments.
        """
        for fig in self.figs_mpl.values():  # type: ignore
            if self.settings_overwrite["mpl_exclude_fig_titles"]:
                # Remove the experiment name and tuid from figures
                fig.suptitle(r"")
            if self.settings_overwrite["mpl_transparent_background"] is True:
                # Set transparent background on figures
                fig.patch.set_alpha(0)
            else:
                fig.patch.set_alpha(1)

    def save_processed_dataset(self) -> None:
        """
        Saves a copy of the processed :code:`.dataset_processed` in the analysis folder
        of the experiment.
        """
        if self.dataset_processed is not None:
            write_dataset(
                Path(self.analysis_dir) / PROCESSED_DATASET_NAME, self.dataset_processed
            )

    def save_quantities_of_interest(self) -> None:
        """
        Saves the :code:`.quantities_of_interest` as a JSON file in the analysis
        directory.

        The file is written using :func:`json.dump` with the
        :class:`qcodes.utils.NumpyJSONEncoder` custom encoder.
        """
        self._add_fit_res_to_qoi()

        with open(
            os.path.join(self.analysis_dir, QUANTITIES_OF_INTEREST_NAME),
            "w",
            encoding="utf-8",
        ) as file:
            json.dump(self.quantities_of_interest, file, cls=NumpyJSONEncoder, indent=4)

    def save_fit_results(self, blocking: bool | None = None) -> None:
        """
        Saves the :code:`lmfit.model.model_result` objects for each fit in a
        sub-directory within the analysis directory.

        Saving fit results can be 'blocking' (e.g., it blocks the python process
        during saving) or 'non-blocking' (e.g., saving is dispatched to a
        background thread). This is governed by the :code:`blocking` argument,
        which defaults to the :code:`"save_fit_results_blocking"` setting.

        Parameters
        ----------
        blocking
            If True, waits for this save to complete before returning. If
            False, returns immediately and the save completes in the
            background (see :meth:`wait_for_fit_result_saves`). If None
            (default), it is derived from the
            :code:`"save_fit_results_blocking"` setting: background when
            that setting is True, blocking otherwise.

        """
        if not self.settings_overwrite["save_fit_results"]:
            return

        fit_results = dict(self.fit_results)
        if len(fit_results) == 0:
            return

        if blocking is None:
            blocking = self.settings_overwrite["save_fit_results_blocking"]

        results_dir = self.results_dir

        def _save_fit_results() -> None:
            for fr_name, fit_result in fit_results.items():
                path = os.path.join(results_dir, f"{fr_name}.txt")
                lmfit.model.save_modelresult(fit_result, path)

        # Run the `_save_fit_results` function immediately if blocking is requested,
        # instead of dispatching it to a background thread.
        if blocking:
            _save_fit_results()
            return

        # If non-blocking mode, run the saving function in a background thread.
        future = _BACKGROUND_SAVE_EXECUTOR.submit(_save_fit_results)
        self._fit_result_save_futures.append(future)
        _track_background_save_future(future)

    def wait_for_fit_result_saves(self) -> None:
        """
        Blocks until all background fit-result-saving tasks started by this
        instance's :meth:`save_fit_results` calls have completed.

        Call this before relying on the fit results having been written to
        disk, e.g. in tests, or before the process exits.
        """
        while self._fit_result_save_futures:
            self._fit_result_save_futures.pop().result()

    def save_figures(self) -> None:
        """
        Saves figures to disk. By default saves matplotlib figures.

        Can be overridden or extended to make use of other plotting packages.
        """
        self.save_figures_mpl()

    def save_figures_mpl(
        self, close_figs: bool = True, blocking: bool | None = None
    ) -> None:
        """
        Saves all the matplotlib figures in the :code:`.figs_mpl` dict.

        Saving figures can be 'blocking' (e.g., it blocks the python process
        during saving) or 'non-blocking' (e.g., saving is dispatched to a
        background thread). This is governed by the :code:`blocking` argument,
        which defaults to the :code:`"save_figures_blocking"` setting.

        Closing (if requested) happens immediately, synchronously, before
        this call returns; only the actual rendering-to-disk is dispatched to
        a background thread. Closing is cheap (no disk I/O) and needs to
        happen right away so the figure is no longer "live", otherwise
        anything that auto-displays open figures (e.g. an IPython/Jupyter
        console) could still pick it up after this call returns. Worst case,
        this leads to rendering the same figure at the same time as the
        background save, corrupting the output.

        .. warning::

            If ``close_figs=False``, the figure is left open while it may
            still be rendering in the background. Avoid displaying or
            otherwise redrawing it until the save completes (see
            :meth:`wait_for_figure_saves`), or pass ``blocking=True``.

        Parameters
        ----------
        close_figs
            If True, closes matplotlib figures (immediately, not in the
            background).
        blocking
            If True, waits for the save to disk to complete before
            returning. If False, returns immediately and the save completes
            in the background (see :meth:`wait_for_figure_saves`). If None
            (default), it is derived from the
            :code:`"save_figures_blocking"` setting: background when that
            setting is True, blocking otherwise.

        """
        dpi = self.settings_overwrite["mpl_dpi"]
        formats = self.settings_overwrite["mpl_fig_formats"]
        figs_mpl = dict(self.figs_mpl)  # type: ignore

        if len(figs_mpl) == 0:
            return

        if blocking is None:
            blocking = self.settings_overwrite["save_figures_blocking"]

        mpl_figdir = Path(self.analysis_dir) / "figs_mpl"
        if not os.path.isdir(mpl_figdir):
            os.makedirs(mpl_figdir)

        if close_figs:
            with _PYPLOT_LOCK:
                for fig in figs_mpl.values():
                    plt.close(fig)

        def _save_figs() -> None:
            for figname, fig in figs_mpl.items():
                filename = os.path.join(mpl_figdir, f"{figname}")
                with _PYPLOT_LOCK:
                    for form in formats:
                        fig.savefig(f"{filename}.{form}", bbox_inches="tight", dpi=dpi)

        # Run the `_save_figs` function immediately if blocking is requested,
        # instead of dispatching it to a background thread.
        if blocking:
            _save_figs()
            return

        # If non-blocking mode, run the saving function in a background thread.
        future = _BACKGROUND_SAVE_EXECUTOR.submit(_save_figs)
        self._figure_save_futures.append(future)
        _track_background_save_future(future)

    def wait_for_figure_saves(self) -> None:
        """
        Blocks until all background figure-saving tasks started by this
        instance's :meth:`save_figures_mpl` calls have completed.

        Call this before relying on the figures having been written to disk,
        e.g. in tests, or before the process exits.
        """
        while self._figure_save_futures:
            self._figure_save_futures.pop().result()

    def display_figs_mpl(self) -> None:
        """Displays figures in :code:`.figs_mpl` in all frontends."""
        if any(not future.done() for future in self._figure_save_futures):
            print("Waiting for figure saving to finish before showing figures ...")
            self.wait_for_figure_saves()
        for fig in self.figs_mpl.values():  # type: ignore
            display(fig)

    def adjust_ylim(
        self,
        ymin: float | None = None,
        ymax: float | None = None,
        ax_ids: list[str] | None = None,
    ) -> None:
        """
        Adjust the ylim of matplotlib figures generated by analysis object.

        Parameters
        ----------
        ymin
            The bottom ylim in data coordinates. Passing :code:`None` leaves the
            limit unchanged.
        ymax
            The top ylim in data coordinates. Passing None leaves the limit unchanged.
        ax_ids
            A list of ax_ids specifying what axes to adjust. Passing None results in
            all axes of an analysis object being adjusted.

        """
        axs = self.axs_mpl  # type: ignore
        if ax_ids is None:
            ax_ids = axs.keys()

        for ax_id, ax in axs.items():
            if ax_id in ax_ids:
                ax.set_ylim(ymin, ymax)

    def adjust_xlim(
        self,
        xmin: float | None = None,
        xmax: float | None = None,
        ax_ids: list[str] | None = None,
    ) -> None:
        """
        Adjust the xlim of matplotlib figures generated by analysis object.

        Parameters
        ----------
        xmin
            The bottom xlim in data coordinates. Passing :code:`None` leaves the limit
            unchanged.
        xmax
            The top xlim in data coordinates. Passing None leaves the limit unchanged.
        ax_ids
            A list of ax_ids specifying what axes to adjust. Passing None results in
            all axes of an analysis object being adjusted.

        """
        axs = self.axs_mpl  # type: ignore
        if ax_ids is None:
            ax_ids = axs.keys()

        for ax_id, ax in axs.items():
            if ax_id in ax_ids:
                ax.set_xlim(xmin, xmax)

    def adjust_clim(
        self,
        vmin: float,
        vmax: float,
        ax_ids: list[str] | None = None,
    ) -> None:
        """
        Adjust the clim of matplotlib figures generated by analysis object.

        Parameters
        ----------
        vmin
            The bottom vlim in data coordinates. Passing :code:`None` leaves the limit
            unchanged.
        vmax
            The top vlim in data coordinates. Passing None leaves the limit unchanged.
        ax_ids
            A list of ax_ids specifying what axes to adjust. Passing None results in
            all axes of an analysis object being adjusted.

        """
        axs = self.axs_mpl  # type: ignore
        if ax_ids is None:
            ax_ids = axs.keys()

        for ax_id, ax in axs.items():
            if ax_id in ax_ids:
                # For plots created with `imshow` or `pcolormesh`
                for image_or_collection in (
                    *ax.get_images(),
                    *(c for c in ax.collections if isinstance(c, QuadMesh)),
                ):
                    image_or_collection.set_clim(vmin, vmax)

    def adjust_cmap(
        self, cmap: Colormap | str | None, ax_ids: list[str] | None = None
    ) -> None:
        """
        Adjust the cmap of matplotlib figures generated by analysis object.

        Parameters
        ----------
        cmap
            The colormap to set for the axis
        ax_ids
            A list of ax_ids specifying what axes to adjust. Passing None results in
            all axes of an analysis object being adjusted.

        """
        axs = self.axs_mpl  # type: ignore
        if ax_ids is None:
            ax_ids = axs.keys()

        for ax_id, ax in axs.items():
            if ax_id in ax_ids:
                # For plots created with `imshow` or `pcolormesh`
                for image_or_collection in (
                    *ax.get_images(),
                    *(c for c in ax.collections if isinstance(c, QuadMesh)),
                ):
                    image_or_collection.set_cmap(cmap)  # type: ignore


class _ChannelPlotAnalysis(BaseAnalysis):
    """The shared part of :class:`BasicAnalysis` and :class:`Basic2DAnalysis`: how the
    channels of a dataset v2 are turned into real values to plot.
    """

    # How complex channels of a dataset v2 are plotted, see ``run``.
    real_imag: bool | None = None

    def run(self, real_imag: bool | None = None) -> Self:
        """
        Execute the analysis.

        Parameters
        ----------
        real_imag
            How the complex channels of a dataset v2 are plotted: if ``True``, the
            real and imaginary part (I and Q), if ``False``, the magnitude and the
            phase. If ``None``, each channel is plotted as its attribute
            ``real_imag`` says, which is the ``real_imag`` of the gettable that
            measured it. A channel without this attribute is plotted as I and Q.
            A legacy dataset already holds real variables, so this has no effect on
            it.

        Returns
        -------
        :
            The analysis object.

        """
        self.real_imag = real_imag
        self.execute_analysis_steps()
        return self

    def _split_channel(
        self, channel: Hashable, values: xr.DataArray
    ) -> dict[str, xr.DataArray]:
        """Split one channel of a dataset v2 into the real values to plot, by name.

        The names are for example ``"ch0-I"`` and ``"ch0-Q"``. A real channel is not
        split, so it is only ``"ch0"``.
        """
        real_imag = self.real_imag
        if real_imag is None:
            real_imag = bool(values.attrs.get("real_imag", True))
        parts = split_complex(values, real_imag=real_imag)
        return {
            f"ch{channel}" + ("" if name == channel else f"-{name}"): part
            for name, part in parts.data_vars.items()
        }


def _acquisition_dims_to_plot(
    channel: Hashable,
    values: xr.DataArray,
    point_dims: tuple[Hashable, ...],
    plot: str,
) -> list[Hashable] | None:
    """The acquisition dimension of a channel of a dataset v2, if it can be plotted.

    A channel can be plotted if, next to ``point_dims``, it has no dimension or one
    acquisition index (``acq_index_<channel>``). Then that dimension is given, as a
    list with zero or one item. Other dimensions, for example the samples of a trace
    or repetitions, cannot be shown on ``plot``: then a warning is given and the
    result is ``None``.
    """
    other_dims = [dim for dim in values.dims if dim not in point_dims]
    if len(other_dims) > 1 or not all(
        str(dim).startswith("acq_index_") for dim in other_dims
    ):
        warnings.warn(
            f"Channel {channel!r} has the dimensions {values.dims}, which cannot be "
            f"shown on {plot}, so it is not plotted.",
            stacklevel=3,
        )
        return None
    return other_dims


class BasicAnalysis(_ChannelPlotAnalysis):
    """
    A basic analysis that extracts the data from the latest file matching the label
    and plots and stores the data in the experiment container.
    """

    def create_figures(self) -> None:
        """
        Creates a line plot x vs y for every data variable yi and coordinate xi in the
        dataset.

        For a dataset v2 there is a line plot for every settable xi and every channel.
        A complex channel is split with :func:`~quantify.data.handling.split_complex`
        into two real parts, each with its own plot. A channel with more than one
        acquisition per point gets one line per acquisition. A channel with other
        dimensions, for example the samples of a trace, cannot be shown on a line
        plot, so it is left out with a warning.
        """
        # NB we do not use `to_gridded_dataset` because that can potentially drop
        # repeated measurement of the same x0_i setpoint (e.g., AllXY experiment)
        dataset = self.dataset
        # for compatibility with older datasets
        # in case "x0" is not a coordinate we use "dim_0"
        if not isinstance(dataset, xr.Dataset):
            raise TypeError(
                f"dataset must be of type xr.Dataset but is {type(dataset)}"
            )
        if is_dataset_v2(dataset):
            self._create_figures_v2(dataset)
            return
        coords = list(dataset.coords)
        dims = list(dataset.dims)
        plot_against = coords or (dims or [None])
        for idx, xi in enumerate(plot_against):
            for yi, yvals in dataset.data_vars.items():
                # for compatibility with older datasets, do not plot "x0" vs "x0"
                if isinstance(yi, str) and yi.startswith("y"):
                    fig, ax = plt.subplots()

                    fig_id = f"Line plot x{idx}-{yi}"

                    yvals.plot.line(ax=ax, x=xi, marker=".")

                    adjust_axeslabels_SI(ax)
                    if not isinstance(self.dataset, xr.Dataset):
                        raise TypeError(
                            f"self.dataset must be of type xr.Dataset but is "
                            f"{type(self.dataset)}"
                        )
                    qpl.set_suptitle_from_dataset(fig, self.dataset, f"x{idx}-{yi}")

                    # add the figure and axis to the dicts for saving
                    self.figs_mpl[fig_id] = fig  # type: ignore
                    self.axs_mpl[fig_id] = ax  # type: ignore

    def _create_figures_v2(self, dataset: xr.Dataset) -> None:
        """The line plots of :meth:`create_figures` for a dataset v2."""
        to_plot = {
            channel: values
            for channel, values in dataset.data_vars.items()
            if _acquisition_dims_to_plot(
                channel, values, (MC_POINT_DIM,), "a line plot"
            )
            is not None
        }
        for xi in _settable_names_v2(dataset):
            for channel, values in to_plot.items():
                for part_id, part in self._split_channel(channel, values).items():
                    fig, ax = plt.subplots()
                    fig_id = f"Line plot {xi}-{part_id}"

                    # The acquisition index, if the channel has one, gives one
                    # line per acquisition.
                    hue = [dim for dim in part.dims if dim != MC_POINT_DIM]
                    part.plot.line(ax=ax, x=xi, hue=hue[0] if hue else None, marker=".")

                    adjust_axeslabels_SI(ax)
                    qpl.set_suptitle_from_dataset(fig, dataset, f"{xi}-{part_id}")

                    # add the figure and axis to the dicts for saving
                    self.figs_mpl[fig_id] = fig  # type: ignore
                    self.axs_mpl[fig_id] = ax  # type: ignore


class Basic1DAnalysis(BasicAnalysis):
    """
    Deprecated. Alias of :class:`~quantify.analysis.base_analysis.BasicAnalysis`
    for backwards compatibility.
    """

    def run(self, real_imag: bool | None = None) -> Self:
        warnings.warn("Use `BasicAnalysis`", category=FutureWarning)
        return super().run(real_imag=real_imag)


class Basic2DAnalysis(_ChannelPlotAnalysis):
    """
    A basic analysis that extracts the data from the latest file matching the label
    and plots and stores the data in the experiment container.
    """

    def create_figures(self) -> None:
        """
        Creates a heatmap and a plot of linecuts for every data variable yi, with x0
        on the x-axis and x1 on the y-axis (or as the lines).

        For a dataset v2 there are a heatmap and a plot of linecuts for every channel.
        A complex channel is split with :func:`~quantify.data.handling.split_complex`
        into two real parts, each with its own plots. A channel with more than one
        acquisition per point gets its own plots for each acquisition.
        """
        if not isinstance(self.dataset, xr.Dataset):
            raise TypeError(
                f"dataset must be of type xr.Dataset but is {type(self.dataset)}"
            )
        gridded_dataset = to_gridded_dataset(self.dataset)
        if is_dataset_v2(self.dataset):
            to_plot = self._values_to_plot_v2(gridded_dataset)
        else:
            to_plot = dict(gridded_dataset.data_vars.items())

        # plot heatmaps of the data
        for yi, yvals in to_plot.items():
            fig, ax = plt.subplots()
            fig_id = f"Heatmap x0x1-{yi}"

            # x0 on the x-axis and x1 on the y-axis
            quadmesh = yvals.plot(ax=ax, x="x0", y="x1", cmap=plt.get_cmap())  # type: ignore
            # adjust the labels to be SI aware
            adjust_axeslabels_SI(ax)
            units = yvals.attrs.get("units", "")
            set_cbarlabel(quadmesh.colorbar, yvals.attrs.get("long_name", yi), units)
            # autodect degrees and radians to use circular colormap.
            qpl.set_cyclic_colormap(quadmesh, shifted=bool(yvals.min() < 0), unit=units)

            qpl.set_suptitle_from_dataset(fig, self.dataset, f"x0x1-{yi}")

            # add the figure and axis to the dicts for saving
            self.figs_mpl[fig_id] = fig  # type: ignore
            self.axs_mpl[fig_id] = ax  # type: ignore

        # plot linecuts of the data
        for yi, yvals in to_plot.items():
            fig, ax = plt.subplots()
            fig_id = f"Linecuts x0x1-{yi}"

            lines = yvals.plot.line(x="x0", hue="x1", ax=ax)
            # Change the color and labels of the line as we want to tweak this with
            # respect to xarray default.
            for line, z_value in zip(lines, np.array(gridded_dataset["x1"])):
                # use the default colormap specified
                cmap = plt.get_cmap()
                norm = matplotlib.colors.Normalize(  # type: ignore
                    vmin=np.min(np.array(gridded_dataset["x1"])),
                    vmax=np.max(np.array(gridded_dataset["x1"])),
                )
                line.set_color(cmap(norm(z_value)))
                line.set_label(f"{z_value:.3g}")

            ax.legend(
                loc=(1.05, 0.0),
                title="{} ({})".format(
                    gridded_dataset["x1"].long_name,
                    gridded_dataset["x1"].units,
                ),
                ncol=max(len(gridded_dataset["x1"]) // 8, 1),
            )
            # adjust the labels to be SI aware
            adjust_axeslabels_SI(ax)

            qpl.set_suptitle_from_dataset(fig, self.dataset, f"x0x1-{yi}")

            # add the figure and axis to the dicts for saving
            self.figs_mpl[fig_id] = fig  # type: ignore
            self.axs_mpl[fig_id] = ax  # type: ignore

    def _values_to_plot_v2(self, gridded: xr.Dataset) -> dict[str, xr.DataArray]:
        """The real values on the (x0, x1) grid to plot for a dataset v2, by name.

        The names are for example ``"ch0-I"``, or ``"ch0-I-acq1"`` for the second
        acquisition of each point. A channel with other dimensions, for example the
        samples of a trace, cannot be shown on a heatmap, so it is left out with a
        warning.
        """
        to_plot = {}
        for channel, values in gridded.data_vars.items():
            acq_dims = _acquisition_dims_to_plot(
                channel, values, ("x0", "x1"), "a heatmap of x0 and x1"
            )
            if acq_dims is None:
                continue
            if acq_dims:
                (acq_dim,) = acq_dims
                per_acquisition = {
                    f"-acq{k}": values.isel({acq_dim: k}, drop=True)
                    for k in range(values.sizes[acq_dim])
                }
            else:
                per_acquisition = {"": values}
            for suffix, acquisition in per_acquisition.items():
                for part_id, part in self._split_channel(channel, acquisition).items():
                    to_plot[part_id + suffix] = part
        return to_plot


def flatten_lmfit_modelresult(model):
    """
    Flatten an lmfit model result to a dictionary in order to be able to save
    it to disk.

    Notes
    -----
    We use this method as opposed to :func:`~lmfit.model.save_modelresult` as the
    corresponding :func:`~lmfit.model.load_modelresult` cannot handle loading data with
    a custom fit function.

    """
    assert isinstance(model, lmfit.model.ModelResult | lmfit.minimizer.MinimizerResult)
    dic = {}
    dic["success"] = model.success  # type: ignore
    dic["message"] = model.message  # type: ignore
    dic["params"] = {}
    for param_name in model.params:  # type: ignore
        dic["params"][param_name] = {}
        param = model.params[param_name]  # type: ignore
        for k in param.__dict__:
            if not k.startswith("_") and k != "from_internal":
                dic["params"][param_name][k] = getattr(param, k)
        dic["params"][param_name]["value"] = param.value
    return dic


def lmfit_par_to_ufloat(param: lmfit.parameter.Parameter):
    """
    Safe conversion of an :class:`lmfit.parameter.Parameter` to
    :code:`uncertainties.ufloat(value, std_dev)`.

    This function is intended to be used in custom analyses to avoid errors when an
    `lmfit` fails and the `stderr` is :code:`None`.

    Parameters
    ----------
    param:
        The :class:`~lmfit.parameter.Parameter` to be converted

    Returns
    -------
    :class:`!uncertainties.UFloat` :
        An object representing the value and the uncertainty of the parameter.

    """
    value = param.value
    stderr = np.nan if param.stderr is None else param.stderr

    return ufloat(value, stderr)


def check_lmfit(fit_res: lmfit.model.ModelResult) -> str | None:
    """
    Check that `lmfit` was able to successfully return a valid fit, and give
    a warning if not.

    The function looks at `lmfit`'s success parameter, and also checks whether
    the fit was able to obtain valid error bars on the fitted parameters.

    Parameters
    ----------
    fit_res:
        The :class:`~lmfit.model.ModelResult` object output by `lmfit`

    Returns
    -------
    :
        A warning message if there is a problem with the fit.

    """
    if not fit_res.success:
        fit_warning = "fit failed. lmfit was not able to fit the data."
        warnings.warn(fit_warning)
        return "Warning: " + fit_warning

    errorbars_failed = not fit_res.errorbars
    if errorbars_failed:
        fit_warning = (
            "lmfit could not find a good fit. Fitted parameters may not be accurate."
        )
        warnings.warn(fit_warning)
        return "Warning: " + fit_warning

    return None


@overload
def wrap_text(
    text: str, width: int = 35, replace_whitespace: bool = True, **kwargs
) -> str: ...


@overload
def wrap_text(
    text: None, width: int = 35, replace_whitespace: bool = True, **kwargs
) -> None: ...


def wrap_text(
    text: str | None, width: int = 35, replace_whitespace: bool = True, **kwargs
) -> str | None:
    """
    A text wrapping (braking over multiple lines) utility.

    Intended to be used with
    :func:`~quantify.visualization.mpl_plotting.plot_textbox` in order to avoid
    too wide figure when, e.g.,
    :func:`~quantify.analysis.base_analysis.check_lmfit` fails and
    a warning message is generated.

    For usage see, for example, source code of
    :meth:`~quantify.analysis.single_qubit_timedomain.T1Analysis.create_figures`.

    Parameters
    ----------
    text
        The text string to be wrapped over several lines.
    width
        Maximum line width in characters.
    replace_whitespace
        Passed to :func:`textwrap.wrap` and documented
        `here <https://docs.python.org/3/library/textwrap.html#textwrap.TextWrapper.replace_whitespace>`_.
    kwargs
        Any other keyword arguments to be passed to :func:`textwrap.wrap`.

    Returns
    -------
    :
        The wrapped text (or :code:`None` if text is :code:`None`).

    """
    if text is not None:
        # make sure existing line breaks are preserved
        text_lines = text.split("\n")
        wrapped_text = "\n".join(
            "\n".join(
                wrap(line, width=width, replace_whitespace=replace_whitespace, **kwargs)
            )
            for line in text_lines
        )

        return wrapped_text


def analysis_steps_to_str(
    analysis_steps: Enum, class_name: str = BaseAnalysis.__name__
) -> str:
    """
    A utility for generating the docstring for the analysis steps.

    Parameters
    ----------
    analysis_steps:
        An :class:`~enum.Enum` similar to
        :class:`quantify.analysis.base_analysis.AnalysisSteps`.
    class_name:
        The class name that has the `analysis_steps` methods and for which the
        `analysis_steps` are intended.

    Returns
    -------
    :
        A formatted string version of the `analysis_steps` and corresponding methods.

    """
    col0 = tuple(element.name for element in analysis_steps)  # type: ignore
    col1 = tuple(element.value for element in analysis_steps)  # type: ignore

    header_r = "# <STEP>"
    header_l = "<corresponding class method>"
    sep = "  # "

    col0_len = max(map(len, col0 + (header_r,)))
    col0_len += len(analysis_steps.__name__) + 1

    string = f"{header_r:<{col0_len}}{sep}{header_l}\n\n"
    string += "\n".join(  # NB the `+ '.' +` is not redundant
        f"{analysis_steps.__name__ + '.' + name:<{col0_len}}{sep}{class_name}.{value}"
        for name, value in zip(col0, col1)
    )

    return string
