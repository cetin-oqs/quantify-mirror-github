"""Test for the experiment container card."""

from pathlib import Path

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
