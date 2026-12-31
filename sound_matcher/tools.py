"""Lokalizacja i uruchamianie ffmpeg/ffprobe."""
from __future__ import annotations

import os
import shutil
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

DEFAULT_FFMPEG_DIR = r"c:\soft-bez-instalacji\ffmpeg-full\bin"
ENV_FFMPEG_DIR = "SOUND_MATCHER_FFMPEG"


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


def decode_mono(tools: Tools, path: Path, audio_index: int, sr: int) -> np.ndarray:
    """Dekoduje ścieżkę audio (indeks względny 0:a:N) do mono float32 o częstotliwości sr."""
    cmd = [
        tools.ffmpeg, "-nostdin", "-v", "error", "-i", str(path),
        "-map", f"0:a:{audio_index}", "-vn", "-sn", "-dn",
        # oś czasu kontenera: jeśli audio startuje później niż plik, na początku jest cisza
        "-af", "aresample=async=1:first_pts=0",
        "-ac", "1", "-ar", str(sr), "-f", "f32le", "-",
    ]
    proc = run(cmd)
    return np.frombuffer(proc.stdout, dtype="<f4").astype(np.float32)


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


def run_ffmpeg_with_progress(cmd: list[str], total_seconds: float, label: str) -> None:
    """Uruchamia ffmpeg z -progress pipe:1 i rysuje procent w jednej linii."""
    full = [cmd[0], "-nostdin", "-hide_banner", "-v", "error", "-nostats", "-progress", "pipe:1", *cmd[1:]]
    proc = subprocess.Popen(full, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    err_chunks: list[bytes] = []
    reader = threading.Thread(target=lambda: err_chunks.append(proc.stderr.read()), daemon=True)
    reader.start()
    last = -1
    for raw in proc.stdout:
        done = progress_time(raw.decode("ascii", "replace"))
        if done is not None and total_seconds > 0:
            pct = int(min(100.0, done / total_seconds * 100))
            if pct != last:
                print(f"\r  {label}: {pct:3d}%", end="", flush=True)
                last = pct
    proc.wait()
    reader.join()
    print(f"\r  {label}: {'gotowe' if proc.returncode == 0 else 'BŁĄD'}      ")
    if proc.returncode != 0:
        tail = b"".join(err_chunks).decode("utf-8", "replace").strip()[-3000:]
        raise ToolError(f"ffmpeg zakończył się kodem {proc.returncode}:\n{tail}")
