# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Tests for the ingestion options of the instrument monitor."""

from __future__ import annotations

from typing import Any

from pydantic import ValidationError
import pytest

from quantify.visualization.instrument_monitor.config import (
    DEFAULT_INGESTION_CONFIG,
    IngestionConfig,
)


def test_defaults_are_the_ones_in_the_docs() -> None:
    """Defaults in docs/source/howto/instrument-monitor/configuration.md."""
    for config in (IngestionConfig(), DEFAULT_INGESTION_CONFIG):
        assert config.warmup_total_passes == 5
        assert config.warmup_interval_s == 1.0
        assert config.event_batch_limit == 10000


@pytest.mark.parametrize(
    "options",
    [
        {"warmup_total_passes": 0},
        {"warmup_total_passes": -1},
        {"warmup_interval_s": -0.1},
        {"event_batch_limit": 0},
        {"event_batch_limit": -5},
    ],
)
def test_options_that_would_break_ingestion_are_rejected(
    options: dict[str, Any],
) -> None:
    with pytest.raises(ValidationError):
        IngestionConfig(**options)


def test_zero_interval_between_warmup_passes_is_allowed() -> None:
    assert IngestionConfig(warmup_interval_s=0.0).warmup_interval_s == 0.0
