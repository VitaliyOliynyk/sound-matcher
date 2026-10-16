"""Testy algorytmu dopasowania na sygnałach syntetycznych (bez ffmpeg)."""
import numpy as np
import pytest
from synth import dialog, music, speedup

from sound_matcher.align import AlignError, Params, align
from sound_matcher.features import SR

D = 200
M = music(D, SR, seed=1, density=6)   # gęsto, bez długich cisz: granice są jednoznaczne


def quiet(_msg: str) -> None:
    pass


def with_dialog(x: np.ndarray, seed: int) -> np.ndarray:
    return x + dialog(len(x) / SR, SR, seed)


def sec(t: float) -> int:
    return int(t * SR)


def test_pure_offset():
    src = with_dialog(M, 10)
    tgt = with_dialog(M[sec(1.5):], 11)
    al = align(src, {0: tgt}, log=quiet)
    assert al.speed == 1.0
    assert al.is_pure_offset()
    assert al.segments[0].offset == pytest.approx(1.5, abs=0.005)


def test_reference_track_is_chosen_automatically():
    src = with_dialog(M, 10)
    good = with_dialog(M[sec(0.7):], 11)
    unrelated = with_dialog(music(D, SR, seed=77), 12)
    al = align(src, {0: unrelated, 1: good}, log=quiet)
    assert al.ref_track == 1
    assert al.segments[0].offset == pytest.approx(0.7, abs=0.005)


def test_pal_speed_with_offset():
    src = with_dialog(M, 12)
    tgt = with_dialog(speedup(M[sec(2.0):], 3125, 2997), 13)   # 25/23.976
    al = align(src, {0: tgt}, log=quiet)
    assert al.speed == pytest.approx(25 / 23.976, rel=1e-12)
    assert len(al.segments) == 1
    assert al.segments[0].offset == pytest.approx(2.0, abs=0.01)


def test_cut_and_insert():
    other = music(10, SR, seed=99)
    tgt = np.concatenate([M[:sec(60)], M[sec(70):sec(120)], other[:sec(8)], M[sec(120):]])
    al = align(with_dialog(M, 14), {0: with_dialog(tgt, 15)}, log=quiet)
    kinds = [p.kind for p in al.pieces]
    assert kinds == ["src", "src", "gap", "src"]
    a, b, gap, c = al.pieces
    assert a.offset == pytest.approx(0.0, abs=0.01)
    assert b.offset == pytest.approx(10.0, abs=0.01)
    assert c.offset == pytest.approx(2.0, abs=0.01)
    # granica cięcia: tam, gdzie onsety rozstrzygają; przy niejednoznacznym fragmencie może się przesunąć
    assert a.t1 == pytest.approx(60.0, abs=0.5)
    assert gap.t0 == pytest.approx(110.0, abs=0.5)
    assert gap.t1 - gap.t0 == pytest.approx(8.0, abs=0.02)


def test_unrelated_material_is_rejected():
    with pytest.raises(AlignError):
        align(with_dialog(M, 16), {0: with_dialog(music(D, SR, seed=55), 17)}, log=quiet)


@pytest.mark.parametrize("step", [0.04, 0.27])
def test_small_offset_step_is_split(step):
    """Źródło ma w środku o `step` s mniej materiału (np. brakująca klatka): dwa segmenty, nie jeden."""
    tgt = np.concatenate([M[:sec(100)], M[sec(100 + step):]])
    al = align(with_dialog(M, 18), {0: with_dialog(tgt, 19)}, log=quiet)
    segs = al.segments
    assert len(segs) == 2
    assert segs[0].offset == pytest.approx(0.0, abs=0.005)
    assert segs[1].offset == pytest.approx(step, abs=0.005)
    assert segs[0].t1 == pytest.approx(100.0, abs=1.0)


def test_nonstandard_speed_is_consistent():
    """Prędkość spoza siatki skanu wymaga kilku rund korekty; segmenty muszą pasować do prędkości końcowej."""
    from sound_matcher.align import Piece, residuals
    tgt = with_dialog(speedup(M[sec(1.0):], 10213, 10000), 20)      # 1.0213, bez standardowego odpowiednika
    src = with_dialog(M, 21)
    al = align(src, {0: tgt}, log=quiet)
    assert al.speed == pytest.approx(1.0213, abs=2e-5)
    t = np.arange(tgt.size) / SR
    out = np.interp((al.speed * t + al.segments[0].offset) * SR, np.arange(src.size), src)
    lags = [abs(r[1]) for r in residuals(out, tgt, [Piece("src", 0.0, tgt.size / SR)])]
    assert max(lags) < 10


def test_last_iteration_does_not_change_speed():
    """Przy limicie rund prędkość zostaje ta, przy której zmierzono przesunięcia (inaczej dryf jak w KFP4)."""
    tgt = with_dialog(speedup(M[sec(1.0):], 10213, 10000), 20)
    al = align(with_dialog(M, 21), {0: tgt}, Params(speed_iterations=1), log=quiet)
    assert al.speed == pytest.approx(1.021, abs=1e-9)            # punkt siatki skanu, bez korekty po fakcie
