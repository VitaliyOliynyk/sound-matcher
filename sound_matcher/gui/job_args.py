"""Uruchamianie aplikacji konsolowej: polecenie i zamiana `Options` na jej argumenty."""
from __future__ import annotations

import os
import sys
from pathlib import Path

from ..pipeline import Options

EXE = ".exe" if os.name == "nt" else ""


def worker_command() -> list[str]:
    """Zawsze program konsolowy: ffmpeg dziedziczy wtedy jego ukrytą konsolę i na Windows nic nie miga."""
    exe = Path(sys.executable)
    if getattr(sys, "frozen", False):               # paczka PyInstaller: obok okna leży program konsolowy
        return [str(exe.with_name("sound-matcher" + EXE))]
    if exe.name.lower() == "pythonw.exe":
        exe = exe.with_name("python.exe")
    return [str(exe), "-m", "sound_matcher"]


def to_argv(o: Options) -> list[str]:
    """Argumenty, z których CLI odtworzy dokładnie te same `Options`."""
    args = [str(o.source), str(o.target)]
    if o.out_dir is not None:
        args.append(str(o.out_dir))
    values = {
        "--name": o.name, "--tolerance": o.tolerance, "--src-track": o.src_track, "--ref-track": o.ref_track,
        "--fill-gaps": o.fill_gaps, "--codec": o.codec, "--bitrate": o.bitrate, "--lang": o.lang,
        "--title": o.title, "--max-shift": o.max_shift, "--ffmpeg-dir": o.ffmpeg_dir,
    }
    # postać „--opcja=wartość”, bo wartość (np. tytuł) może zaczynać się od „-”
    args += [f"{name}={value}" for name, value in values.items() if value is not None]
    flags = {
        "--force": o.force, "--analyze-only": o.analyze_only, "--reencode": o.reencode,
        "--keep-sub-defaults": o.keep_sub_defaults, "--no-verify": not o.verify, "--overwrite": o.overwrite,
    }
    return args + [name for name, on in flags.items() if on]
