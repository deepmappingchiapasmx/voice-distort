"""Offline DSP checks using only synthetic signals."""

import numpy as np
import pytest

from dsp import Compressor, NoiseReducer, PitchShifter


SR = 48000
BLOCK = 256


def rms(samples):
    return np.sqrt(np.mean(samples ** 2))


def test_zero_shift_preserves_waveform_across_blocks():
    window_ms = 40
    shifter = PitchShifter(SR, window_ms=window_ms)
    t = np.arange(BLOCK * 32) / SR
    tone = np.sin(2 * np.pi * 440 * t).astype(np.float32)
    output = np.concatenate([shifter.process(chunk, 0) for chunk in np.split(tone, 32)])

    # At unity ratio the read head trails by half a window plus two samples:
    # 960 + 2 = 962 samples for a 40 ms window at 48 kHz.
    delay = SR * window_ms // 2000 + 2
    assert output.shape == tone.shape
    np.testing.assert_allclose(output[delay:], tone[:-delay], atol=1e-6)


def test_noise_reducer_attenuates_stationary_noise():
    reducer = NoiseReducer(SR)
    noise = np.random.default_rng(42).normal(0, 0.05, BLOCK * 96)
    output = np.concatenate([
        reducer.process(chunk, amount=0.9) for chunk in np.split(noise, 96)
    ])

    # Ignore startup silence and let the noise estimate settle.
    assert output.shape == noise.shape
    assert 0 < rms(output[len(output) // 2:]) < 0.8 * rms(noise[len(noise) // 2:])


@pytest.mark.parametrize("input_db, expected_db", [(-30, -30), (-4, -16)])
def test_compressor_steady_state_level(input_db, expected_db):
    compressor = Compressor(SR, BLOCK)
    block = np.full(BLOCK, 10 ** (input_db / 20))
    # A 4:1 ratio leaves 4 dB of the 16 dB above the -20 dB threshold.
    for _ in range(20):
        output = compressor.process(block, threshold_db=-20, ratio=4, makeup_db=0)

    assert 20 * np.log10(rms(output)) == pytest.approx(expected_db, abs=0.05)
