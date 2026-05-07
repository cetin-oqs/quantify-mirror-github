"""Tests for the quantify data browser."""

from pathlib import Path

import pytest

from quantify.juice.data_handling.quantify_experiment_browser.widgets import (  # noqa: E501
    QuantifyExperimentBrowserWidget,
)


def test_create_experiment_browser_widget(
    quantify_data_dir: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Test that we can create an experiment browser widget."""
    monkeypatch.setattr(Path, "home", lambda: Path(quantify_data_dir).parent)
    widget = QuantifyExperimentBrowserWidget(quantify_data_dir)
    assert widget.title_root is not None
    assert widget.filebrowser_root is not None
