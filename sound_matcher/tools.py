"""Lokalizacja i uruchamianie ffmpeg/ffprobe."""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Callable, Iterator

import numpy as np

DEFAULT_FFMPEG_DIR = r"c:\soft-bez-instalacji\ffmpeg-full\bin"
ENV_FFMPEG_DIR = "SOUND_MATCHER_FFMPEG"

OnProgress = Callable[[float], None]        # ułamek wykonanej pracy, 0..1


def _no_progress(_fraction: float) -> None:
    pass


class ToolError(RuntimeError):
    pass


@dataclass(frozen=True)
class Tools:
    ffmpeg: str
    ffprobe: str


def find_tools(ffmpeg_dir: str | None = None) -> Tools:
    exe = ".exe" if os.name == "nt" else ""
    for d in (ffmpeg_dir, os.environ.get(ENV_FFMPEG_DIR), DEFAULT_FFMPEG_DIR):
        if not d:
            continue
        ff, fp = Path(d) / f"ffmpeg{exe}", Path(d) / f"ffprobe{exe}"
        if ff.is_file() and fp.is_file():
            return Tools(str(ff), str(fp))
    ff, fp = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if ff and fp:
        return Tools(ff, fp)
    raise ToolError(
        "Nie znaleziono ffmpeg/ffprobe. Podaj --ffmpeg-dir, ustaw zmienną "
        f"{ENV_FFMPEG_DIR} albo dodaj ffmpeg do PATH."
    )


def run(cmd: list[str], *, capture_stdout: bool = True) -> subprocess.CompletedProcess:
    """Uruchamia proces; przy błędzie rzuca ToolError z końcówką stderr."""
    proc = subprocess.run(
        cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE if capture_stdout else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if proc.returncode != 0:
        tail = proc.stderr.decode("utf-8", "replace").strip()[-2000:]
        raise ToolError(f"{Path(cmd[0]).name} zakończył się kodem {proc.returncode}:\n{tail}")
    return proc


@contextmanager
def _streaming(cmd: list[str]) -> Iterator[IO[bytes]]:
    """Uruchamia proces i oddaje jego stdout do czytania na bieżąco.

    Wyjątek w bloku (także Ctrl+C i JobCancelled) kończy proces, a niezerowy kod wyjścia daje ToolError.
    """
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err: list[bytes] = []
    reader = threading.Thread(target=lambda: err.append(proc.stderr.read()), daemon=True)
    reader.start()
    try:
        yield proc.stdout
    except BaseException:
        proc.kill()
        raise
    finally:
        proc.stdout.close()
        proc.wait()
        reader.join()
        proc.stderr.close()
    if proc.returncode != 0:
        tail = b"".join(err).decode("utf-8", "replace").strip()[-3000:]
        raise ToolError(f"{Path(cmd[0]).name} zakończył się kodem {proc.returncode}:\n{tail}")


def decode_mono(tools: Tools, path: Path, audio_index: int, sr: int, duration: float = 0.0,
                on_progress: OnProgress = _no_progress) -> np.ndarray:
    """Dekoduje ścieżkę audio (indeks względny 0:a:N) do mono float32 o częstotliwości sr.

    duration: spodziewany czas [s], potrzebny tylko do liczenia postępu.
    """
    cmd = [
        tools.ffmpeg, "-nostdin", "-v", "error", "-i", str(path),
        "-map", f"0:a:{audio_index}", "-vn", "-sn", "-dn",
        # oś czasu kontenera: jeśli audio startuje później niż plik, na początku jest cisza
        "-af", "aresample=async=1:first_pts=0",
        "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ]
    expected = duration * sr * 4
    data = bytearray()
    with _streaming(cmd) as stdout:
        while chunk := stdout.read1(1 << 16):
            data += chunk
            if expected > 0:
                on_progress(len(data) / expected)
    on_progress(1.0)
    return np.frombuffer(data, dtype="<f4").astype(np.float32)


def progress_time(line: str) -> float | None:
    """Sekundy z wiersza `-progress`; None dla innych wierszy i gdy ffmpeg nie zna czasu.

    Nieznany czas to „N/A” albo ogromna liczba ujemna (AV_NOPTS_VALUE), która czasem pojawia się pod koniec.
    """
    key, _, value = line.strip().partition("=")
    if key != "out_time_us":
        return None
    try:
        t = int(value) / 1e6
    except ValueError:
        return None
    return t if t >= 0 else None


def run_ffmpeg_with_progress(cmd: list[str], total_seconds: float, on_progress: OnProgress = _no_progress) -> None:
    """Uruchamia ffmpeg z -progress pipe:1 i zgłasza postęp 0..1."""
    full = [cmd[0], "-nostdin", "-hide_banner", "-v", "error", "-nostats", "-progress", "pipe:1", *cmd[1:]]
    with _streaming(full) as stdout:
        for raw in stdout:
            done = progress_time(raw.decode("ascii", "replace"))
            if done is not None and total_seconds > 0:
                on_progress(done / total_seconds)
    on_progress(1.0)
