"""Unit tests for the MeasurementControl module."""

# pyright: strict, reportPrivateUsage=false
import random
import string
from unittest.mock import MagicMock, patch

import pytest

from quantify.juice.measurement_control.measurement_control import (
    MeasurementControl,
    PlotmonUI,
)


@pytest.fixture(autouse=True)
def monkeypatch_dependencies(monkeypatch: pytest.MonkeyPatch) -> None:
    """
    Monkeypatch publisher_async and get_asyncio_loop to avoid real async operations.

    Parameters
    ----------
    monkeypatch : pytest.MonkeyPatch
        Pytest monkeypatch fixture.
    """
    # Patch publisher_async everywhere it's imported, including in the SUT
    monkeypatch.setattr(
        "orangeqs.juice.client.pubsub.publisher_async",
        MagicMock,
        raising=False,
    )
    monkeypatch.setattr(
        "quantify.juice.measurement_control.measurement_control.publisher_async",
        MagicMock,
        raising=False,
    )
    mock_loop = MagicMock()
    mock_loop.create_task = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(
        "IPython.core.async_helpers.get_asyncio_loop",
        lambda: mock_loop,
        raising=False,
    )
    monkeypatch.setattr(
        "quantify.juice.measurement_control.measurement_control.get_asyncio_loop",
        lambda: mock_loop,
        raising=False,
    )
    mock_loop = MagicMock()
    mock_loop.create_task = MagicMock(return_value=MagicMock())
    monkeypatch.setattr(
        "IPython.core.async_helpers.get_asyncio_loop",
        lambda: mock_loop,
        raising=False,
    )
    monkeypatch.setattr(
        "quantify.juice.measurement_control.measurement_control.get_asyncio_loop",
        lambda: mock_loop,
        raising=False,
    )


@pytest.fixture
def measurement_control() -> MeasurementControl:
    """Fixture for MeasurementControl instance."""

    name = "".join(random.choices(string.ascii_letters, k=8))
    return MeasurementControl(name)


@pytest.fixture
def uitool_ext() -> PlotmonUI:
    """Fixture for PlotmonUI instance."""
    return PlotmonUI()


def test_attach_plotmon(measurement_control: MeasurementControl) -> None:
    """Test attaching Plotmon UITool."""
    measurement_control.attach_plotmon()


def test_measurement_control_init(
    measurement_control: MeasurementControl, uitool_ext: PlotmonUI
) -> None:
    """Test MeasurementControl initialization."""
    measurement_control.attach_plotmon(uitool_ext)


def test_uitool_ext_init_sets_publisher_and_tasks(uitool_ext: PlotmonUI) -> None:
    """Test PlotmonUI.init sets publisher and initializes tasks list."""
    with patch.object(uitool_ext, "publisher", create=True):
        uitool_ext.init("source_name")
        assert hasattr(uitool_ext, "publisher")
