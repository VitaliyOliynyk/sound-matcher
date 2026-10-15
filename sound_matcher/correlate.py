"""Korelacje wielopasmowe liczone przez FFT."""
from __future__ import annotations

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft


def xcorr_full(a: np.ndarray, b: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """c[lag] = sum_t sum_band a[t]*b[t+lag]; zwraca (lags, c) dla lag w [-(Na-1), Nb-1]."""
    na, nb = a.shape[0], b.shape[0]
    n = next_fast_len(na + nb - 1, real=True)
    spec = (np.conj(rfft(a, n, axis=0)) * rfft(b, n, axis=0)).sum(axis=1)
    r = irfft(spec, n)
    c = np.concatenate([r[n - (na - 1):], r[:nb]]) if na > 1 else r[:nb]
    lags = np.arange(-(na - 1), nb)
    return lags, c


def robust_z(c: np.ndarray) -> np.ndarray:
    med = np.median(c)
    mad = np.median(np.abs(c - med)) * 1.4826
    return (c - med) / (mad if mad > 1e-12 else 1.0)


def window_ncc(tw: np.ndarray, src: np.ndarray, p_lo: int, p_hi: int) -> tuple[int, np.ndarray]:
    """Znormalizowana korelacja okna celu tw (W x B) z src[p : p+W] dla p w [p_lo, p_hi].

    Zwraca (p0, ncc), gdzie ncc[k] odpowiada p = p0 + k (zakres przycięty do src).
    """
    w = tw.shape[0]
    p_lo = max(p_lo, 0)
    p_hi = min(p_hi, src.shape[0] - w)
    if p_hi < p_lo:
        return p_lo, np.zeros(0, dtype=np.float32)
    seg = src[p_lo:p_hi + w]
    tc = tw - tw.mean(axis=0)
    tnorm = float(np.sqrt((tc * tc).sum()))
    m = seg.shape[0]
    n = next_fast_len(m + w - 1, real=True)
    num = irfft((np.conj(rfft(tc, n, axis=0)) * rfft(seg, n, axis=0)).sum(axis=1), n)[: m - w + 1]
    c1 = np.vstack([np.zeros((1, seg.shape[1])), np.cumsum(seg, axis=0, dtype=np.float64)])
    c2 = np.vstack([np.zeros((1, seg.shape[1])), np.cumsum(seg.astype(np.float64) ** 2, axis=0)])
    s1 = c1[w:] - c1[:-w]
    s2 = c2[w:] - c2[:-w]
    var = np.maximum((s2 - s1 * s1 / w).sum(axis=1), 0.0)
    ncc = num / (tnorm * np.sqrt(var) + 1e-9)
    return p_lo, ncc.astype(np.float32)


def local_peaks(c: np.ndarray, min_dist: int, k: int) -> list[int]:
    """Indeksy k najwyższych lokalnych maksimów oddalonych o co najmniej min_dist."""
    order = np.argsort(c)[::-1]
    picked: list[int] = []
    for i in order:
        if all(abs(int(i) - j) >= min_dist for j in picked):
            picked.append(int(i))
            if len(picked) >= k:
                break
    return picked


def parabolic(c: np.ndarray, i: int) -> float:
    """Pozycja wierzchołka paraboli przez c[i-1], c[i], c[i+1]."""
    if 0 < i < c.size - 1:
        a, b, d = float(c[i - 1]), float(c[i]), float(c[i + 1])
        den = a - 2 * b + d
        if abs(den) > 1e-12:
            return i + 0.5 * (a - d) / den
    return float(i)
