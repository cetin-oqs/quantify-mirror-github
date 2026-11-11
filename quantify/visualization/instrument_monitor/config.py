# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Configuration for instrument monitor ingestion with performance-tuned defaults."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class IngestionConfig(BaseModel):
    """Configuration for minimal memory ingestion behavior.

    Shared across discovery/poller to parameterize warmup and event batching.
    """

    warmup_total_passes: int = Field(
        default=5, ge=1, description="Number of warmup snapshot passes"
    )
    warmup_interval_s: float = Field(
        default=1.0, ge=0, description="Seconds between warmup passes"
    )
    event_batch_limit: int = Field(
        default=10000, ge=1, description="Max readings handed to the monitor per tick"
    )

    model_config = ConfigDict(frozen=True)


DEFAULT_INGESTION_CONFIG: IngestionConfig = IngestionConfig()
