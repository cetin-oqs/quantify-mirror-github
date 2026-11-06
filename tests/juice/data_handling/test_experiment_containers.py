"""Tests for interaction with the experiment containers."""

import os
from pathlib import Path
from urllib.parse import quote

from orangeqs.juice.dashboard.utils import dashboard_base_url, filebrowser_base_url
import pytest

from quantify.juice._experiment_browser_config import QuantifyExperimentBrowserConfig
from quantify.juice.data_handling import (
    dashboard_displayable_fig_url,
    exp_container_filebrowser_url,
    fig_paths_from_exp_container,
    fig_paths_from_tuid,
)


@pytest.mark.parametrize("ignore_basic_analysis", [True, False])
def test_fig_paths_from_exp_container(
    mock_exp_container: str, ignore_basic_analysis: bool
) -> None:
    """Test that we can get figure paths from an experiment container."""
    fig_paths = list(
        fig_paths_from_exp_container(
            mock_exp_container, ignore_basic_analysis=ignore_basic_analysis
        )
    )

    # If `ignore_basic_analysis` is True, we should not get any figure paths, because
    # the only figures in the mock experiment container are from the basic analysis.
    if ignore_basic_analysis:
        assert len(fig_paths) == 0
    else:
        assert len(fig_paths) > 0


def test_fig_paths_from_exp_container_preview_patterns(tmp_path: Path) -> None:
    """Test that the first preview figure pattern with any match wins."""
    (tmp_path / "analysis_X" / "figs_mpl").mkdir(parents=True)
    (tmp_path / "plots").mkdir()
    mpl_png = tmp_path / "analysis_X" / "figs_mpl" / "a.png"
    loose_png = tmp_path / "plots" / "b.png"
    mpl_png.touch()
    loose_png.touch()
    patterns = ["*/figs_mpl/*.png", "*.png"]

    def find() -> list[Path]:
        return list(
            fig_paths_from_exp_container(tmp_path, preview_figure_patterns=patterns)
        )

    assert find() == [mpl_png]
    mpl_png.unlink()
    assert find() == [loose_png]


def test_fig_paths_from_exp_container_skips_invalid_patterns_and_dirs(
    tmp_path: Path,
) -> None:
    """Test that invalid patterns and directory matches are ignored."""
    (tmp_path / "dir.png").mkdir()
    png = tmp_path / "fig.png"
    png.touch()

    paths = fig_paths_from_exp_container(
        tmp_path, preview_figure_patterns=["", "/abs/*.png", "*.png"]
    )

    assert list(paths) == [png]


def test_fig_paths_from_exp_container_uses_config_patterns(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that the preview figure patterns default to the ones in the config."""
    png = tmp_path / "fig.png"
    png.touch()
    config = QuantifyExperimentBrowserConfig(preview_figure_patterns=["*.png"])
    monkeypatch.setattr(QuantifyExperimentBrowserConfig, "load", lambda: config)

    assert list(fig_paths_from_exp_container(tmp_path)) == [png]


@pytest.mark.parametrize("ignore_basic_analysis", [True, False])
def test_fig_paths_from_tuid(
    tuid: str, quantify_data_dir: str, ignore_basic_analysis: bool
) -> None:
    """Test that we can get figure paths from an experiment container."""
    fig_paths = list(
        fig_paths_from_tuid(
            tuid=tuid,
            data_dir=quantify_data_dir,
            ignore_basic_analysis=ignore_basic_analysis,
        )
    )

    # If `ignore_basic_analysis` is True, we should not get any figure paths, because
    # the only figures in the mock experiment container are from the basic analysis.
    if ignore_basic_analysis:
        assert len(fig_paths) == 0
    else:
        assert len(fig_paths) > 0


def test_dashboard_displayable_fig_url(
    tuid: str, quantify_data_dir: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that we can get a dashboard displayable figure url from a TUID."""
    monkeypatch.setattr(Path, "home", lambda: Path(quantify_data_dir).parent)
    fig_path = next(
        fig_paths_from_tuid(
            tuid=tuid, data_dir=quantify_data_dir, ignore_basic_analysis=False
        )
    )

    fig_url = dashboard_displayable_fig_url(fig_path)

    assert fig_url.startswith(dashboard_base_url())
    assert " " not in fig_url
    assert "user/home" not in fig_url  # This is to check that the path is not absolute
    # Assert that we have non-platform specific separators. Last four entries should be
    # the quantify data dir, the day dir, the experiment container dir, and the figure
    parts = str(fig_path).split(os.path.sep)[-4:]
    parts = [quote(part) for part in parts]
    assert fig_url.endswith("/".join(parts))
    assert "/files/" in fig_url


def test_exp_container_filebrowser_url(
    mock_exp_container: str, quantify_data_dir: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that we can get a filebrowser url from an experiment container path."""
    monkeypatch.setattr(Path, "home", lambda: Path(quantify_data_dir).parent)
    url = exp_container_filebrowser_url(mock_exp_container)

    assert url.startswith(filebrowser_base_url())
    assert " " not in url
    assert "user/home" not in url  # This is to check that the path is not absolute
    # Assert that we have non-platform specific separators. Last three entries should be
    # the quantify data dir, the day dir, and the experiment container dir
    parts = mock_exp_container.split(os.path.sep)[-3:]
    assert url.endswith("/".join(parts))
