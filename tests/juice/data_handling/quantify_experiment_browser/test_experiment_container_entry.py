"""Test for the experiment container card."""

from pathlib import Path
from typing import cast

from panel.models.reactive_html import DOMEvent, ReactiveHTML
import pytest

from quantify.juice.data_handling.quantify_experiment_browser.widgets import (  # noqa: E501
    ExperimentContainer,
)


def test_create_experiment_container_card(
    mock_exp_container: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that we can create an experiment container card."""
    monkeypatch.setattr(Path, "home", lambda: Path(mock_exp_container).parent.parent)
    container_entry = ExperimentContainer(exp_container=mock_exp_container)

    assert container_entry.root is not None


def _add_figures(exp_container: str, figures: dict[str, list[str]]) -> None:
    """Add (empty) figure files to analyses of an experiment container."""
    for analysis, names in figures.items():
        figs_dir = Path(exp_container) / analysis / "figs_mpl"
        figs_dir.mkdir(parents=True, exist_ok=True)
        for name in names:
            (figs_dir / f"{name}.png").write_bytes(b"")


@pytest.fixture
def home_is_data_dir_parent(
    mock_exp_container: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(Path, "home", lambda: Path(mock_exp_container).parent.parent)


@pytest.mark.usefixtures("home_is_data_dir_parent")
def test_step_figure_browses_and_wraps_around(mock_exp_container: str) -> None:
    _add_figures(mock_exp_container, {"analysis_A": ["a1", "a2"], "analysis_B": ["b1"]})
    entry = ExperimentContainer(exp_container=mock_exp_container)
    expected = [Path(path).name for path in entry.find_fig_paths(max_count=None)]
    assert sorted(expected) == ["a1.png", "a2.png", "b1.png"]

    def shown() -> str:
        return Path(entry.fig_paths[entry.fig_index]).name

    assert entry.has_multiple_figures
    assert entry.root.nav_display == "flex"
    assert shown() == expected[0]

    visited = []
    for _ in range(3):
        entry.step_figure(1)
        visited.append(shown())
        # The card shows the figure, which the browser loads only now
        assert shown() in entry.figure_pane.object
    assert visited == [expected[1], expected[2], expected[0]]

    entry.step_figure(-1)
    assert shown() == expected[2]


@pytest.mark.usefixtures("home_is_data_dir_parent")
def test_only_two_figures_are_looked_up_until_browsing(
    mock_exp_container: str,
) -> None:
    _add_figures(mock_exp_container, {"analysis_A": [f"fig{i}" for i in range(10)]})
    entry = ExperimentContainer(exp_container=mock_exp_container)
    assert len(entry.fig_paths) == 2

    entry.step_figure(1)
    assert len(entry.fig_paths) == 2
    entry.step_figure(1)
    assert len(entry.fig_paths) == 3

    # Going back from the first figure needs all of them, to find the last one
    entry.fig_index = 0
    entry.step_figure(-1)
    assert len(entry.fig_paths) == 10
    assert entry.fig_index == 9


@pytest.mark.usefixtures("home_is_data_dir_parent")
@pytest.mark.parametrize("nr_figures", [0, 1])
def test_no_triangles_without_multiple_figures(
    mock_exp_container: str, nr_figures: int
) -> None:
    _add_figures(mock_exp_container, {"analysis_A": ["fig"] * nr_figures})
    entry = ExperimentContainer(exp_container=mock_exp_container)

    assert not entry.has_multiple_figures
    assert entry.root.nav_display == "none"
    html = entry.figure_pane.object
    entry.step_figure(1)
    entry.step_figure(-1)
    assert entry.figure_pane.object == html
    if nr_figures == 0:
        assert "<svg" in html  # the folder icon


@pytest.mark.usefixtures("home_is_data_dir_parent")
def test_triangles_call_step_figure(
    mock_exp_container: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _add_figures(mock_exp_container, {"analysis_A": ["a1", "a2"]})
    entry = ExperimentContainer(exp_container=mock_exp_container)
    steps = []
    monkeypatch.setattr(entry.root, "_on_step", steps.append)

    entry.root._show_next(None)
    entry.root._show_previous(None)

    assert steps == [1, -1]


@pytest.mark.usefixtures("home_is_data_dir_parent")
def test_card_model_has_navigation_nodes(
    mock_exp_container: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    _add_figures(mock_exp_container, {"analysis_A": ["a1", "a2"]})
    entry = ExperimentContainer(exp_container=mock_exp_container)
    steps = []
    monkeypatch.setattr(entry.root, "_on_step", steps.append)

    model = cast("ReactiveHTML", entry.root.get_root())

    # Assert the navigation nodes are present in the card model
    assert {"previous", "next"} <= set(model.nodes)
    # ... and that the browser forwards clicks on them
    assert model.callbacks["next"] == [("onclick", "_show_next")]
    assert model.callbacks["previous"] == [("onclick", "_show_previous")]

    # Simulate the clicks as they arrive from the browser
    for node in ("next", "previous"):
        entry.root._process_event(DOMEvent(model, node=node, data={"type": "onclick"}))

    assert steps == [1, -1]
