"""Tests for the standard widgets used in the dashboard."""

from pathlib import Path

import pytest

from quantify.juice.data_handling import (
    fig_paths_from_tuid,
)
from quantify.juice.data_handling._experiment_containers import (  # noqa: E501
    dashboard_displayable_fig_url,
)
from quantify.juice.data_handling.widgets import (
    create_figure_div,
)


@pytest.mark.parametrize("open_on_click", [True, False])
def test_create_figure_div(
    tuid: str,
    quantify_data_dir: str,
    open_on_click: bool,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Test that we can create a figure div from a figure path."""
    monkeypatch.setattr(Path, "home", lambda: Path(quantify_data_dir).parent)
    fig_path = next(
        fig_paths_from_tuid(
            tuid=tuid, data_dir=quantify_data_dir, ignore_basic_analysis=False
        )
    )
    div = create_figure_div(path=str(fig_path), open_on_click=open_on_click)

    # Assert we have the displayable URL in the div text.
    assert dashboard_displayable_fig_url(fig_path) in div.text

    # The cursor style and onclick behavior should depend on `open_on_click`.
    if open_on_click:
        assert "cursor: pointer" in div.text
        assert "onclick" in div.text
    else:
        assert "cursor: pointer" not in div.text
        assert "onclick" not in div.text
