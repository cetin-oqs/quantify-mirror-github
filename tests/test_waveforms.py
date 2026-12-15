import numpy as np
import pytest

from quantify import waveforms


def test_chirp_envelopes():
    t = np.arange(0, 10e-6, 1e-9)
    kwargs = dict(amp=0.5, start_freq=-50e6, end_freq=50e6, duration=10e-6)
    # Take absolute values to remove the complex phase of the chirp, and just have the
    # magnitude
    square_chirp_mag = abs(waveforms.chirp(t, **kwargs))
    smooth_chirp_mag = abs(waveforms.chirp(t, **kwargs, wurst_n=20))

    # Middle point should always be max envelope
    mid_idx = len(t) // 2
    assert (
        square_chirp_mag[mid_idx]
        == pytest.approx(np.max(square_chirp_mag))
        == pytest.approx(kwargs["amp"])
    )
    assert (
        smooth_chirp_mag[mid_idx]
        == pytest.approx(np.max(smooth_chirp_mag))
        == pytest.approx(kwargs["amp"])
    )

    # Start and end of smooth chirp should be zero
    assert smooth_chirp_mag[0] == pytest.approx(0, abs=1e-6)
    assert smooth_chirp_mag[-1] == pytest.approx(0, abs=1e-6)

    # Magnitude of smoothened chirp should be smaller or equal to the square chirp
    assert np.all(smooth_chirp_mag <= square_chirp_mag)


@pytest.mark.parametrize("wurst_n", [-10, -1, 0])
def test_chirp_invalid_wurst_raises(wurst_n: int):
    t = np.arange(0, 10e-6, 1e-9)
    kwargs = dict(amp=0.5, start_freq=-50e6, end_freq=50e6, duration=10e-6)
    with pytest.raises(ValueError, match=f"'wurst_n' must be positive, got {wurst_n}."):
        waveforms.chirp(t, **kwargs, wurst_n=wurst_n)
