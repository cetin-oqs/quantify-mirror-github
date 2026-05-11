# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
from pathlib import Path

from orangeqs.juice.settings import SHARED_RUNTIME_PATH


def snapshot_path(snapshot_id: int) -> Path:
    """Get the file path for a given snapshot ID.

    Parameters
    ----------
    snapshot_id : int
        The ID of the snapshot.

    Returns
    -------
    Path
        The file path where the snapshot is stored.
    """
    return (
        Path(SHARED_RUNTIME_PATH)
        / "instrument_monitor"
        / f"snapshot_{snapshot_id}.json"
    )
