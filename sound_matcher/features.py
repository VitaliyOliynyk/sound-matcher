"""Cechy widmowe do dopasowania: pasmowe obwiednie onsetów (spectral flux).

Muzyka i efekty są wspólne dla różnych wersji językowych, dialogi nie. Flux
w pasmach dobrze oddaje uderzenia, nuty i efekty, a normalizacja per pasmo
uniezależnia od głośności, EQ i kodeka.
"""
from __future__ import annotations

import numpy as np

SR = 16000            # częstotliwość analizy
HOP = 0.010           # krok ramki [s] na osi czasu celu
N_FFT = 1024
N_BANDS = 40
FMIN, FMAX = 60.0, 7000.0
COARSE_T = 5          # 5 ramek -> 50 ms
COARSE_B = 5          # 40 pasm -> 8
WIN_CENTER = N_FFT / 2 / SR   # środek pierwszej ramki [s]
_BLOCK = 2048


def _mel(f):
    return 2595.0 * np.log10(1.0 + np.asarray(f) / 700.0)


def _imel(m):
    return 700.0 * (10.0 ** (np.asarray(m) / 2595.0) - 1.0)


def band_matrix(fs_eff: float) -> np.ndarray:
    """Trójkątny bank filtrów w skali mel; fs_eff pozwala przeskalować oś częstotliwości."""
    edges = _imel(np.linspace(_mel(FMIN), _mel(FMAX), N_BANDS + 2))
    freqs = np.arange(N_FFT // 2 + 1) * fs_eff / N_FFT
    fb = np.zeros((N_BANDS, freqs.size), dtype=np.float32)
    for b in range(N_BANDS):
        lo, c, hi = edges[b], edges[b + 1], edges[b + 2]
        w = np.minimum((freqs - lo) / (c - lo), (hi - freqs) / (hi - c))
        w = np.clip(w, 0.0, None)
        if w.sum() == 0:
            w[np.argmin(np.abs(freqs - c))] = 1.0
        fb[b] = w / w.sum()
    return fb


def log_band_energy(x: np.ndarray, speed: float = 1.0) -> np.ndarray:
    """Log-energia w pasmach, ramki co HOP na osi czasu celu.

    Dla źródła odtwarzanego z prędkością `speed` (zmiana prędkości razem z tonem)
    traktujemy próbki tak, jakby miały częstotliwość SR*speed: ramki są pobierane
    co HOP*SR*speed próbek, a bank filtrów liczony dla SR*speed. Nie trzeba
    przy tym resamplować sygnału.
    """
    hop_samples = HOP * SR * speed
    if x.size < N_FFT:
        x = np.pad(x, (0, N_FFT - x.size))
    n_frames = int((x.size - N_FFT) / hop_samples) + 1
    window = np.hanning(N_FFT).astype(np.float32)
    fb = band_matrix(SR * speed)
    offs = np.arange(N_FFT)
    out = np.empty((n_frames, N_BANDS), dtype=np.float32)
    for k0 in range(0, n_frames, _BLOCK):
        k1 = min(n_frames, k0 + _BLOCK)
        starts = np.round(np.arange(k0, k1) * hop_samples).astype(np.int64)
        frames = x[starts[:, None] + offs] * window
        spec = np.abs(np.fft.rfft(frames, axis=1)) ** 2
        out[k0:k1] = spec.astype(np.float32) @ fb.T
    floor = np.maximum(out.mean(axis=0) * 1e-5, 1e-12)
    return np.log(out + floor)


def onset_features(log_e: np.ndarray) -> np.ndarray:
    """Dodatni flux (różnica co 2 ramki), przycięty i ustandaryzowany per pasmo."""
    flux = np.zeros_like(log_e)
    flux[2:] = np.maximum(0.0, log_e[2:] - log_e[:-2])
    hi = np.percentile(flux, 99.5, axis=0)
    flux = np.minimum(flux, np.maximum(hi, 1e-6))
    return standardize(flux)


def standardize(f: np.ndarray) -> np.ndarray:
    f = f - f.mean(axis=0)
    std = f.std(axis=0)
    return (f / np.where(std > 1e-9, std, 1.0)).astype(np.float32)


def coarsen(f: np.ndarray) -> np.ndarray:
    """50 ms x 8 pasm z cech 10 ms x 40 pasm."""
    n = f.shape[0] // COARSE_T
    c = f[: n * COARSE_T].reshape(n, COARSE_T, N_BANDS).sum(axis=1)
    c = c.reshape(n, N_BANDS // COARSE_B, COARSE_B).sum(axis=2)
    return standardize(c)


def features(x: np.ndarray, speed: float = 1.0) -> np.ndarray:
    return onset_features(log_band_energy(x, speed))
