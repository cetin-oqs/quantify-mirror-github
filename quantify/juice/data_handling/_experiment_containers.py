# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Code that allows one to interact with experiment containers in the data store."""

from collections.abc import Generator, Sequence
import logging
from pathlib import Path
from urllib.parse import quote

from orangeqs.juice.dashboard.utils import dashboard_base_url, filebrowser_base_url

from quantify.data.handling import locate_experiment_container
from quantify.data.types import TUID
from quantify.juice._config import JuiceExtensionConfig
from quantify.juice._experiment_browser_config import QuantifyExperimentBrowserConfig

logger = logging.getLogger(__name__)


def fig_paths_from_tuid(
    tuid: str,
    data_dir: str | Path | None = None,
    ignore_basic_analysis: bool = True,
    preview_figure_patterns: Sequence[str] | None = None,
) -> Generator[Path]:
    """Generate the figure paths of an experiment container.

    We use a generator here to avoid building a list of all figure files in memory,
    which can be large for experiments with many figures.

    Parameters
    ----------
    tuid : str
        The TUID of the experiment container to find figure paths for.
    data_dir : str | Path, optional
        The path to the quantify data directory. If None, the path from the config file
        will be used.
    ignore_basic_analysis : bool, optional
        Whether to ignore figures from the basic analysis. These figures are often not
        relevant for users browsing their experiments in the dashboard, and ignoring
        them can make the dashboard look nicer, and be more performant. Setting this to
        `True` will ignore _all_ analysis folders starting with `analysis_Basic`.
    preview_figure_patterns : Sequence[str], optional
        Glob patterns tried in order; the first one with any match wins. If None, the
        patterns from the config file will be used.
    """
    if data_dir is None:
        data_dir = JuiceExtensionConfig.load().quantify_data_dir

    exp_container_path = locate_experiment_container(TUID(tuid), datadir=data_dir)

    return fig_paths_from_exp_container(
        exp_container_path, ignore_basic_analysis, preview_figure_patterns
    )


def fig_paths_from_exp_container(
    exp_container_path: str | Path,
    ignore_basic_analysis: bool = True,
    preview_figure_patterns: Sequence[str] | None = None,
) -> Generator[Path]:
    """Generate the figure paths of an experiment container.

    We use a generator here to avoid building a list of all figure files in memory,
    which can be large for experiments with many figures.

    This function exists next to `fig_paths_from_tuid` to prevent multiple lookups
    of the experiment container path when we already have it, which can be a performance
    bottleneck.

    Parameters
    ----------
    exp_container_path : str | Path
        The path to the experiment container to find figure paths for.
    ignore_basic_analysis : bool, optional
        Whether to ignore figures from the basic analysis. These figures are often not
        relevant for users browsing their experiments in the dashboard, and ignoring
        them can make the dashboard look nicer, and be more performant. Setting this to
        `True` will ignore _all_ analysis folders starting with `analysis_Basic`.
    preview_figure_patterns : Sequence[str], optional
        Glob patterns tried in order; the first one with any match wins. If None, the
        patterns from the config file will be used.
    """
    if preview_figure_patterns is None:
        preview_figure_patterns = (
            QuantifyExperimentBrowserConfig.load().preview_figure_patterns
        )

    # Use `Path.glob` to return a generator. This is more efficient than using
    # `os.walk` and building a list of all figure files in memory.
    for pattern in preview_figure_patterns:
        found = False
        try:
            for path in Path(exp_container_path).rglob(pattern):
                if not path.is_file():
                    continue
                if ignore_basic_analysis and "analysis_Basic" in str(path):
                    continue
                found = True
                yield path
        except (NotImplementedError, ValueError):
            # E.g. an absolute or empty pattern
            logger.warning(f"Ignoring invalid preview figure pattern {pattern!r}")
            continue
        if found:
            return


def dashboard_displayable_fig_url(fig_path: Path | str) -> str:
    """Convert a URL can be used image divs in the dashboard.

    This does the following:

    - Prepend the dashboard URL to the image URL;
    - Replace all white spaces with `%20` to ensure the URL is valid.

    The resulting url can be used as the `src` of an `img` tag in the dashboard to
    display the figure if you have first assigned it to a variable in your code, for
    example:

    ```python
    fig_url = dashboard_displayable_fig_url(fig_path)
    ```

    Then in the HTML templates for the dashboard, you can use:

    ```
    <img src={{ fig_url }} alt="Figure">
    ```

    Parameters
    ----------
    fig_path : str | Path
        The path to the figure file. Can be retrieved with {func}`fig_paths_from_tuid`
        or {func}`fig_paths_from_exp_container`.

    """
    # Make path relative to home; others will not be able to be displayed anyways
    fig_path_parts = Path(fig_path).relative_to(Path.home()).parts

    # Turn the parts into a URL path (os.path.join will use \ on Windows, which is not
    # what we want for URLs)
    fig_path = "/".join(fig_path_parts)

    # Prepend the dashboard URL
    fig_url = f"{dashboard_base_url()}/files/{fig_path}"

    # `quote` formats the URL and replaces all special characters
    return quote(fig_url)


def exp_container_filebrowser_url(exp_container_path: Path | str) -> str:
    """Make a URL that to open the experiment container in the file browser."""
    # Make path relative to home; others will not openable anyways
    rel_path_parts = Path(exp_container_path).relative_to(Path.home()).parts

    # Turn the parts into a URL path (os.path.join will use \ on Windows, which is not
    # what we want for URLs)
    rel_path = "/".join(rel_path_parts)

    # Prepend the filebrowser URL
    url = f"{filebrowser_base_url()}/{rel_path}"

    # `quote` formats the URL and replaces all special characters
    return quote(url)
