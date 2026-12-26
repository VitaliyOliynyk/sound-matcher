"""Wyznaczanie odcinkowej mapy czasu: cel -> źródło.

Model: dla każdego elementu osi czasu celu  src = speed * t + offset  [s],
albo luka (fragment celu, którego nie ma w źródle).

Etapy:
 1. skan prędkości globalną korelacją cech zgrubnych (wybór ścieżki referencyjnej),
 2. lokalne korelacje okien 12 s, kandydaci przesunięć, Viterbi (spójna ścieżka stanów),
 3. dokładne przesunięcia (10 ms + interpolacja), dopasowanie nachylenia -> korekta prędkości,
 4. granice segmentów z dopasowania klatka po klatce (sumy prefiksowe), luki, brzegi.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import numpy as np
from scipy.fft import irfft, next_fast_len, rfft

from . import features as F
from .correlate import local_peaks, parabolic, robust_z, window_ncc, xcorr_full
from .events import Listener, Stage, ignore, stage_progress

STD_SPEEDS = (1.0, 25 / 23.976, 23.976 / 25, 25 / 24, 24 / 25, 24 / 23.976, 23.976 / 24)
COARSE_HOP = F.HOP * F.COARSE_T


class AlignError(RuntimeError):
    pass


@dataclass
class Params:
    win_s: float = 12.0
    step_s: float = 3.0
    max_shift: float = 300.0
    speed_min: float = 0.93
    speed_max: float = 1.07
    switch_penalty: float = 0.3
    tau: float = 0.15            # próg pewności okna (NCC w pełnej rozdzielczości)
    min_strength: float = 0.25   # minimalna suma (NCC - tau) serii, by była osobnym segmentem
    fine_radius: int = 40        # zakres dokładnego wyszukiwania wokół stanu [ramki 10 ms]
    min_step: float = 2.0        # minimalny schodek przesunięcia w serii, by ją podzielić [ramki 10 ms]
    min_side: int = 3            # minimalna liczba pewnych okien po każdej stronie podziału
    speed_iterations: int = 5    # maks. liczba rund: pomiar przesunięć -> korekta prędkości
    state_min_ncc: float = 0.25  # minimalny pik zgrubny, by zostać kandydatem
    min_reliable: float = 0.10   # minimalny odsetek pewnych okien
    min_z: float = 8.0           # minimalna wyrazistość globalnego piku
    snap_tol: float = 3e-5
    min_gap: float = 0.05        # krótsze luki są pomijane


@dataclass
class WindowResult:
    t0: float                    # początek okna [s] na osi celu
    t1: float
    state: int = -1
    coarse_ncc: float = 0.0
    lag: float | None = None     # dokładne przesunięcie [ramki 10 ms]
    ncc: float = 0.0
    reliable: bool = False


@dataclass
class Piece:
    kind: str                    # "src" albo "gap"
    t0: float
    t1: float
    offset: float = 0.0          # src = speed * t + offset
    confidence: float = 0.0

    @property
    def duration(self) -> float:
        return self.t1 - self.t0


@dataclass
class Alignment:
    speed: float
    ref_track: int
    pieces: list[Piece]
    windows: list[WindowResult]
    track_scores: dict[int, float]
    tgt_duration: float
    src_duration: float
    reliable_ratio: float = 0.0
    notes: list[str] = field(default_factory=list)

    @property
    def segments(self) -> list[Piece]:
        return [p for p in self.pieces if p.kind == "src"]

    def is_pure_offset(self, max_edge_gap: float = 0.5) -> bool:
        segs = self.segments
        if len(segs) != 1 or abs(self.speed - 1.0) > 1e-12:
            return False
        gaps = [p for p in self.pieces if p.kind == "gap"]
        return all(g.duration <= max_edge_gap for g in gaps)


Log = Callable[[str], None]


def snap_speed(s: float, tol: float) -> float:
    for std in STD_SPEEDS:
        if abs(s / std - 1.0) < tol:
            return std
    return s


def lag_to_offset(lag_frames: float, speed: float) -> float:
    """Przesunięcie [s] z przesunięcia w ramkach przeskalowanego źródła (patrz features)."""
    return speed * lag_frames * F.HOP + F.WIN_CENTER * (1.0 - speed)


def offset_to_lag(offset: float, speed: float) -> float:
    return (offset - F.WIN_CENTER * (1.0 - speed)) / (speed * F.HOP)


# ---------------------------------------------------------------- skan prędkości

def _stretch(c: np.ndarray, speed: float) -> np.ndarray:
    """Cechy zgrubne źródła przeskalowane w czasie (interpolacja liniowa)."""
    n = int((c.shape[0] - 1) / speed) + 1
    pos = np.arange(n) * speed
    i0 = np.minimum(pos.astype(np.int64), c.shape[0] - 2)
    frac = (pos - i0)[:, None].astype(np.float32)
    return c[i0] * (1 - frac) + c[i0 + 1] * frac


def speed_scan(ct: np.ndarray, cs1: np.ndarray, p: Params,
               on_progress: Callable[[float], None] = lambda _f: None) -> tuple[float, int, float]:
    """Zwraca (prędkość, przesunięcie zgrubne [ramki 50 ms], wyrazistość z)."""
    grid = set(np.round(np.arange(p.speed_min, p.speed_max + 1e-9, 0.001), 6).tolist())
    grid |= {s for s in STD_SPEEDS if p.speed_min <= s <= p.speed_max}
    na = ct.shape[0]
    nb_max = int((cs1.shape[0] - 1) / p.speed_min) + 1
    n = next_fast_len(na + nb_max - 1, real=True)
    a_spec = np.conj(rfft(ct, n, axis=0))
    best = (-np.inf, 1.0, 0)
    for k, s in enumerate(sorted(grid), 1):
        cs = _stretch(cs1, s)
        r = irfft((a_spec * rfft(cs, n, axis=0)).sum(axis=1), n)
        c = np.concatenate([r[n - (na - 1):], r[: cs.shape[0]]])
        z = robust_z(c)
        j = int(np.argmax(z))
        if z[j] > best[0]:
            best = (float(z[j]), s, j - (na - 1))
        on_progress(k / len(grid))
    return best[1], best[2], best[0]


# ---------------------------------------------------------------- okna i Viterbi

def _coarse_windows(ct, cs, lag_g, p: Params, on_progress: Callable[[float], None]):
    wc = int(round(p.win_s / COARSE_HOP))
    step = int(round(p.step_s / COARSE_HOP))
    rc = int(round(p.max_shift / COARSE_HOP))
    last = max(0, ct.shape[0] - wc)
    starts = list(range(0, last + 1, step))
    if starts[-1] != last:
        starts.append(last)
    out = []
    for t0 in starts:
        p0, ncc = window_ncc(ct[t0:t0 + wc], cs, t0 + lag_g - rc, t0 + lag_g + rc)
        out.append((t0, p0, ncc))
        on_progress(len(out) / len(starts))
    return out, wc


def _states(wins, lag_g: int, p: Params) -> list[int]:
    cand = []
    for t0, p0, ncc in wins:
        if ncc.size == 0:
            continue
        for k in local_peaks(ncc, 10, 3):
            if ncc[k] >= p.state_min_ncc:
                cand.append((p0 + k - t0, float(ncc[k])))
    # Grupowanie wokół najsilniejszych pików (bez łańcuchów): dwa przesunięcia różniące się
    # o kilkaset ms nie mogą się skleić przez pośrednie, przypadkowe piki.
    cand.sort(key=lambda c: -c[1])
    clusters: list[list[tuple[int, float]]] = []
    for lag, v in cand:
        for cl in clusters:
            if abs(lag - cl[0][0]) <= 2:
                cl.append((lag, v))
                break
        else:
            clusters.append([(lag, v)])
    states = [(sum(v for _, v in cl), cl[0][0]) for cl in clusters if len(cl) >= 2]
    states.sort(reverse=True)
    lags = [lag for _, lag in states[:60]]
    if all(abs(lag - lag_g) > 2 for lag in lags):
        lags.append(lag_g)
    return lags


def _emissions(wins, states: list[int]) -> np.ndarray:
    e = np.zeros((len(wins), len(states)), dtype=np.float32)
    for i, (t0, p0, ncc) in enumerate(wins):
        for j, lag in enumerate(states):
            k = t0 + lag - p0
            lo, hi = max(0, k - 2), min(ncc.size, k + 3)
            if lo < hi:
                e[i, j] = max(0.0, float(ncc[lo:hi].max()))
    return e


def viterbi(e: np.ndarray, penalty: float) -> np.ndarray:
    m, j = e.shape
    score = e[0].astype(np.float64).copy()
    back = np.zeros((m, j), dtype=np.int64)
    idx = np.arange(j)
    for i in range(1, m):
        b = int(np.argmax(score))
        switch = score[b] - penalty
        stay = score >= switch
        back[i] = np.where(stay, idx, b)
        score = np.where(stay, score, switch) + e[i]
    path = np.zeros(m, dtype=np.int64)
    path[-1] = int(np.argmax(score))
    for i in range(m - 1, 0, -1):
        path[i - 1] = back[i, path[i]]
    return path


# ---------------------------------------------------------------- dokładne przesunięcia

def _fine_lag(ft, fs, tf0: int, wf: int, lag_guess: float, radius: int):
    c = int(round(lag_guess))
    p0, ncc = window_ncc(ft[tf0:tf0 + wf], fs, tf0 + c - radius, tf0 + c + radius)
    if ncc.size < 3:
        return None, 0.0
    k = int(np.argmax(ncc))
    if k == 0 or k == ncc.size - 1:
        return None, float(ncc[k])
    return p0 + parabolic(ncc, k) - tf0, float(ncc[k])


def _fit_slope(ws: list[WindowResult], runs: np.ndarray) -> float:
    """Wspólne nachylenie przesunięć w funkcji czasu (osobne wyrazy wolne dla segmentów)."""
    t = np.array([(w.t0 + w.t1) / 2 / F.HOP for w in ws])
    lag = np.array([w.lag for w in ws])
    wt = np.array([w.ncc for w in ws])
    keep = np.ones(t.size, dtype=bool)
    slope = 0.0
    for _ in range(3):
        num = den = 0.0
        resid = np.zeros_like(lag)
        for r in np.unique(runs):
            sel = (runs == r) & keep
            if sel.sum() < 2:
                continue
            tm = np.average(t[sel], weights=wt[sel])
            lm = np.average(lag[sel], weights=wt[sel])
            num += float((wt[sel] * (t[sel] - tm) * (lag[sel] - lm)).sum())
            den += float((wt[sel] * (t[sel] - tm) ** 2).sum())
        if den <= 0:
            return 0.0
        slope = num / den
        for r in np.unique(runs):
            sel = runs == r
            if sel.sum() == 0:
                continue
            ok = sel & keep
            base = lag[ok] - slope * t[ok] if ok.any() else lag[sel] - slope * t[sel]
            resid[sel] = lag[sel] - slope * t[sel] - np.median(base)
        mad = np.median(np.abs(resid[keep])) * 1.4826 if keep.any() else 0.0
        keep = np.abs(resid) <= max(3.0, 3 * mad)
    return slope


# ---------------------------------------------------------------- główna funkcja

def align(src: np.ndarray, targets: dict[int, np.ndarray], p: Params | None = None,
          log: Log = print, ref_track: int | None = None, duration: float | None = None,
          emit: Listener = ignore) -> Alignment:
    """duration: koniec osi czasu celu (czas pliku z obrazem); domyślnie długość ścieżki referencyjnej."""
    p = p or Params()
    tgt_dur = max(x.size for x in targets.values()) / F.SR
    src_dur = src.size / F.SR

    log("  cechy widmowe…")
    scan_progress = stage_progress(emit, Stage.SCAN)
    fs1 = F.features(src)
    cs1 = F.coarsen(fs1)
    tfeat = {i: F.features(x) for i, x in targets.items()}
    tco = {i: F.coarsen(f) for i, f in tfeat.items()}

    log("  skan prędkości i wybór ścieżki referencyjnej…")
    scores: dict[int, float] = {}
    scans: dict[int, tuple[float, int]] = {}
    for n, (i, ct) in enumerate(tco.items()):
        s_i, lag_i, z_i = speed_scan(ct, cs1, p, lambda f, n=n: scan_progress((n + f) / len(tco)))
        scores[i], scans[i] = z_i, (s_i, lag_i)
        log(f"    ścieżka celu #{i}: z={z_i:.1f}, prędkość≈{s_i:.5f}, przesunięcie≈{lag_to_offset(lag_i * F.COARSE_T, s_i):+.2f} s")
    ref = ref_track if ref_track is not None else max(scores, key=scores.get)
    if scores[ref] < p.min_z:
        raise AlignError(f"Brak wyraźnego dopasowania (z={scores[ref]:.1f} < {p.min_z}). Czy to na pewno ten sam materiał?")
    speed, lag_g = scans[ref]
    speed = snap_speed(speed, 2e-4)
    ft, ct = tfeat[ref], tco[ref]
    tgt_dur = duration if duration else targets[ref].size / F.SR

    # przyciąganie do standardowej prędkości tylko, gdy różnica daje < 4 ms dryfu na całym materiale
    snap_tol = min(p.snap_tol, 0.004 / max(tgt_dur, 1.0))
    max_it = p.speed_iterations
    for it in range(max_it):
        match_progress = stage_progress(emit, Stage.MATCH)          # każda runda liczona od zera
        fs = fs1 if abs(speed - 1.0) < 1e-12 else F.features(src, speed)
        cs = F.coarsen(fs)
        if it > 0:
            lag_g = speed_scan_fixed(ct, cs)
        log(f"  lokalne dopasowanie (prędkość {speed:.6f})…")
        wins, wc = _coarse_windows(ct, cs, lag_g, p, lambda f: match_progress(0.8 * f))
        states = _states(wins, lag_g, p)
        path = viterbi(_emissions(wins, states), p.switch_penalty)

        wf = wc * F.COARSE_T
        results: list[WindowResult] = []
        for n, ((t0, p0, ncc), st) in enumerate(zip(wins, path), 1):
            tf0 = t0 * F.COARSE_T
            w = WindowResult(t0=tf0 * F.HOP, t1=(tf0 + wf) * F.HOP, state=int(st))
            k = t0 + states[st] - p0
            w.coarse_ncc = float(ncc[k]) if 0 <= k < ncc.size else 0.0
            lag, val = _fine_lag(ft, fs, tf0, wf, states[st] * F.COARSE_T, p.fine_radius)
            w.lag, w.ncc = lag, val
            w.reliable = lag is not None and val >= p.tau
            results.append(w)
            match_progress(0.8 + 0.2 * n / len(wins))

        runs = _runs(results, p)
        rel = [(results[i], k) for k, r in enumerate(runs) for i in r.rel]
        slope = _fit_slope([w for w, _ in rel], np.array([k for _, k in rel])) if len(rel) >= 4 else 0.0
        drift_frames = abs(slope) * ft.shape[0]
        new_speed = snap_speed(speed * (1.0 + slope), snap_tol) if drift_frames > 1.0 else speed
        # Ostatnia iteracja nie zmienia już prędkości: przesunięcia segmentów muszą pochodzić
        # z pomiarów przy tej samej prędkości, z którą będą renderowane.
        if abs(new_speed - speed) < 1e-9 or it == max_it - 1:
            break
        log(f"  korekta prędkości: {speed:.6f} -> {new_speed:.6f}")
        speed = new_speed

    reliable_ratio = sum(w.reliable for w in results) / max(1, len(results))
    al = Alignment(speed=speed, ref_track=ref, pieces=[], windows=results, track_scores=scores,
                   tgt_duration=tgt_dur, src_duration=src_dur, reliable_ratio=reliable_ratio)
    if reliable_ratio < p.min_reliable:
        raise AlignError(f"Za mało pewnych fragmentów ({reliable_ratio:.0%}). Pliki chyba do siebie nie pasują.")

    log("  wyznaczanie granic segmentów…")
    al.pieces = _build_pieces(results, runs, ft, fs, speed, tgt_dur, src_dur, p)
    return al


def speed_scan_fixed(ct: np.ndarray, cs: np.ndarray) -> int:
    lags, c = xcorr_full(ct, cs)
    return int(lags[int(np.argmax(robust_z(c)))])


@dataclass
class _Run:
    first: int
    last: int
    lag: float = 0.0
    conf: float = 0.0
    strength: float = 0.0
    rel: list[int] = field(default_factory=list)


def _make_runs(results: list[WindowResult], states: list[int], tau: float) -> list[_Run]:
    runs: list[_Run] = []
    for i, st in enumerate(states):
        if runs and states[runs[-1].last] == st:
            runs[-1].last = i
        else:
            runs.append(_Run(first=i, last=i))
    for r in runs:
        rel = [i for i in range(r.first, r.last + 1) if results[i].reliable]
        if not rel:
            continue
        lags = np.array([results[i].lag for i in rel])
        wts = np.array([results[i].ncc for i in rel])
        near = np.abs(lags - _wmedian(lags, wts)) <= 6
        r.lag = _wmedian(lags[near], wts[near])
        r.conf = float(wts[near].mean())
        r.strength = float((wts[near] - tau).sum())
        r.rel = [i for i, ok in zip(rel, near) if ok]
    return runs


def _best_split(lags: list[float], min_step: float, min_side: int) -> int | None:
    """Najlepszy podział ciągu dokładnych przesunięć na dwa „schodki” (mediany różne o ≥ min_step)."""
    x = np.asarray(lags, dtype=np.float64)
    n = x.size
    if n < 2 * min_side:
        return None
    base = np.abs(x - np.median(x)).sum()
    best, best_gain = None, 0.0
    for k in range(min_side, n - min_side + 1):
        left, right = x[:k], x[k:]
        ml, mr = np.median(left), np.median(right)
        if abs(ml - mr) < min_step:
            continue
        gain = base - np.abs(left - ml).sum() - np.abs(right - mr).sum()
        if gain >= min(k, n - k) and gain > best_gain:
            best, best_gain = k, gain
    return best


def _split_steps(results: list[WindowResult], states: list[int], p: Params) -> bool:
    """Dzieli serie, w których dokładne przesunięcia tworzą schodki (np. brakująca klatka w źródle).

    Zgrubne stany (50 ms) nie odróżnią skoku o 20–40 ms, a takie skoki już psują synchronizację ust.
    """
    changed = False
    new_id = max(states) + 1
    for r in _make_runs(results, states, p.tau):
        idx = [i for i in range(r.first, r.last + 1) if results[i].reliable]
        k = _best_split([results[i].lag for i in idx], p.min_step, p.min_side)
        if k is None:
            continue
        for i in range(idx[k], r.last + 1):
            states[i] = new_id
        new_id += 1
        changed = True
    return changed


def _runs(results: list[WindowResult], p: Params) -> list[_Run]:
    """Serie okien o tym samym stanie po odfiltrowaniu słabych i niespójnych.

    Słaba seria (mało pewnych okien) jest doklejana do sąsiada. Spójność: czas
    źródła nie może się cofać, czyli seria B po A nie może ponownie użyć
    materiału źródła, który A już wykorzystała (np. powtórzona muzyka).
    """
    states = [w.state for w in results]
    wf = (results[0].t1 - results[0].t0) / F.HOP if results else 0.0
    for _ in range(200):
        if not _split_steps(results, states, p):
            break
    while True:
        runs = _make_runs(results, states, p.tau)
        if len(runs) <= 1:
            break
        drop = None
        weak = [k for k, r in enumerate(runs) if r.strength < p.min_strength]
        if weak:
            drop = min(weak, key=lambda k: runs[k].strength)
        else:
            for k in range(len(runs) - 1):
                a, b = runs[k], runs[k + 1]
                a_end = results[a.rel[-1]].t1 / F.HOP + a.lag
                b_start = results[b.rel[0]].t0 / F.HOP + b.lag
                if b_start - a_end < -1.25 * wf:   # okna mogą zachodzić na lukę po W/2 z każdej strony
                    drop = k if a.strength < b.strength else k + 1
                    break
        if drop is None:
            break
        r = runs[drop]
        nb = runs[drop - 1] if drop > 0 else runs[drop + 1]
        for i in range(r.first, r.last + 1):
            states[i] = states[nb.first]
    # sąsiednie serie z (prawie) tym samym przesunięciem łączymy
    out: list[_Run] = []
    for r in runs:
        if out and abs(out[-1].lag - r.lag) < 1.5:
            prev = out[-1]
            n1, n2 = len(prev.rel), len(r.rel)
            prev.lag = (prev.lag * n1 + r.lag * n2) / max(1, n1 + n2)
            prev.conf = (prev.conf * n1 + r.conf * n2) / max(1, n1 + n2)
            prev.strength += r.strength
            prev.last, prev.rel = r.last, prev.rel + r.rel
        else:
            out.append(r)
    for r in out:
        for i in range(r.first, r.last + 1):
            results[i].state = states[i]
    return out


def _wmedian(x: np.ndarray, w: np.ndarray) -> float:
    o = np.argsort(x)
    cw = np.cumsum(w[o])
    return float(x[o][np.searchsorted(cw, cw[-1] / 2)])


def _match(ft, fs, a: int, b: int, lag: float) -> np.ndarray:
    """Liczba wspólnych onsetów klatka po klatce: ramki celu [a, b) vs źródło przesunięte o lag.

    Tylko dodatnie części cech: cisza w obu plikach nie może udawać dopasowania.
    """
    L = int(round(lag))
    t = np.arange(a, b)
    q = t + L
    ok = (q >= 0) & (q < fs.shape[0]) & (t < ft.shape[0])
    m = np.zeros(t.size, dtype=np.float64)
    m[ok] = (np.maximum(ft[t[ok]], 0) * np.maximum(fs[q[ok]], 0)).sum(axis=1) / ft.shape[1]
    return m


def _build_pieces(results, runs: list[_Run], ft, fs, speed, tgt_dur, src_dur, p: Params) -> list[Piece]:
    hop = F.HOP
    n_frames = ft.shape[0]
    # granice w ramkach: dla każdej serii [start, end), luki między nimi
    bounds: list[tuple[str, int, int, _Run | None]] = []
    start = 0
    for k, r in enumerate(runs):
        if k == len(runs) - 1:
            bounds.append(("src", start, n_frames, r))
            break
        nxt = runs[k + 1]
        a_last = results[r.rel[-1]] if r.rel else results[r.last]
        b_first = results[nxt.rel[0]] if nxt.rel else results[nxt.first]
        lo = max(start, int(a_last.t0 / hop))
        hi = min(n_frames, int(b_first.t1 / hop))
        if hi <= lo:
            hi = lo + 1
        ma = _match(ft, fs, lo, hi, r.lag)
        mb = _match(ft, fs, lo, hi, nxt.lag)
        ca = np.concatenate([[0.0], np.cumsum(ma)])
        cb = np.concatenate([[0.0], np.cumsum(mb)])
        tot_b = cb[-1]
        gap = int(round(r.lag - nxt.lag)) if nxt.lag < r.lag else 0
        n = hi - lo
        if gap > 0 and gap < n:
            cand = np.arange(0, n - gap + 1)
            score = ca[cand] + (tot_b - cb[cand + gap])
            c = int(cand[np.argmax(score)])
            cut1, cut2 = lo + c, lo + c + gap
        else:
            cand = np.arange(0, n + 1)
            score = ca[cand] + (tot_b - cb[cand])
            cut1 = cut2 = lo + int(np.argmax(score))
        bounds.append(("src", start, cut1, r))
        if cut2 > cut1:
            bounds.append(("gap", cut1, cut2, None))
        start = cut2

    def to_s(frame: int) -> float:
        if frame <= 0:
            return 0.0
        if frame >= n_frames:
            return tgt_dur
        return min(tgt_dur, frame * hop + F.WIN_CENTER - hop / 2)

    pieces: list[Piece] = []
    for kind, a, b, r in bounds:
        t0, t1 = to_s(a), to_s(b)
        if t1 <= t0:
            continue
        if kind == "gap":
            pieces.append(Piece("gap", t0, t1))
            continue
        off = lag_to_offset(r.lag, speed)
        # część poza zakresem źródła staje się luką
        v0 = max(t0, -off / speed)
        v1 = min(t1, (src_dur - off) / speed)
        if v1 <= v0:
            pieces.append(Piece("gap", t0, t1))
            continue
        if v0 > t0:
            pieces.append(Piece("gap", t0, v0))
        pieces.append(Piece("src", v0, v1, off, r.conf))
        if v1 < t1:
            pieces.append(Piece("gap", v1, t1))
    return _cleanup(pieces, p.min_gap)


def _cleanup(pieces: list[Piece], min_gap: float) -> list[Piece]:
    out: list[Piece] = []
    for pc in pieces:
        if out and pc.kind == "gap" and out[-1].kind == "gap":
            out[-1].t1 = pc.t1
            continue
        out.append(pc)
    res: list[Piece] = []
    for i, pc in enumerate(out):
        if pc.kind == "gap" and pc.duration < min_gap:
            if res and res[-1].kind == "src":
                res[-1].t1 = pc.t1          # przedłużamy poprzedni segment (źródło jest ciągłe)
                continue
            if i + 1 < len(out) and out[i + 1].kind == "src":
                out[i + 1].t0 = pc.t0
                continue
        res.append(pc)
    return res


# ---------------------------------------------------------------- weryfikacja

def residuals(out_audio: np.ndarray, ref_audio: np.ndarray, pieces: list[Piece],
              win_s: float = 12.0, step_s: float = 6.0, tau: float = 0.15) -> list[tuple[float, float, float]]:
    """Resztkowe przesunięcia [ms] gotowej ścieżki względem referencji, tylko w segmentach."""
    fo, fr = F.features(out_audio), F.features(ref_audio)
    wf, step = int(win_s / F.HOP), int(step_s / F.HOP)
    res = []
    for seg in (p for p in pieces if p.kind == "src"):
        a, b = int(seg.t0 / F.HOP), int(seg.t1 / F.HOP)
        for tf0 in range(a, b - wf + 1, step):
            lag, val = _fine_lag(fr, fo, tf0, wf, 0.0, 50)
            if lag is not None and val >= tau:
                res.append(((tf0 + wf / 2) * F.HOP, lag * F.HOP * 1000.0, val))
    return res
