# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Schemas for linking quantify experiments to Juice runs."""

from typing import Annotated, ClassVar

from orangeqs.juice.messaging import Event


class ExperimentRun(Event):
    """Records the Juice run ID active when a quantify experiment (TUID) was created."""

    measurement: ClassVar[str] = "experiment_run"

    tuid: str
    """TUID of the quantify experiment."""

    run_id: Annotated[str, "tag"]
    """ID of the Juice run during which the experiment was created."""
