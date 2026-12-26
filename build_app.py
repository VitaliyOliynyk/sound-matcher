"""Paczka dla użytkownika, który nie ma Pythona ani uv: katalog z programem okienkowym i konsolowym.

Uruchomienie:  uv run --extra gui --group gui-dev build_app.py
Powstaje paczka dla systemu, na którym działa skrypt (Linux: README, „Docker”).
"""
from __future__ import annotations

import os
import platform
import struct
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

from build_dist import ROOT, version

BUILD = ROOT / "build"                  # zostaje na dysku: pamięć podręczna PyInstallera skraca następne budowy
WINDOWS = sys.platform == "win32"
MANUAL = "INSTRUKCJA.txt"
PROGRAMS = {"sound-matcher-gui": "Sound Matcher", "sound-matcher": "Sound Matcher (wiersz poleceń)"}  # nazwa: opis

VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
  kids=[
    StringFileInfo([StringTable('041504B0', [
      StringStruct('FileDescription', '{title}'), StringStruct('ProductName', 'Sound Matcher'),
      StringStruct('FileVersion', '{text}'), StringStruct('ProductVersion', '{text}')])]),
    VarFileInfo([VarStruct('Translation', [0x0415, 1200])])])
"""


def write_icon(path: Path) -> None:
    """Plik ICO z obrazkami PNG, narysowany z tego samego SVG co ikona okna."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QBuffer, QIODevice
    from PySide6.QtGui import QGuiApplication

    from sound_matcher.gui.style.icons import app_pixmap
    app = QGuiApplication.instance() or QGuiApplication([])
    images = []
    for size in (16, 20, 24, 32, 40, 48, 64, 128, 256):
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        app_pixmap(size).save(buffer, "PNG")
        images.append((size, bytes(buffer.data())))
    del app
    entries, offset = b"", 6 + 16 * len(images)
    for size, data in images:
        entries += struct.pack("<BBBBHHII", size % 256, size % 256, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
    path.write_bytes(struct.pack("<HHH", 0, 1, len(images)) + entries + b"".join(d for _, d in images))


def freeze() -> Path:
    """Katalog z gotowym programem."""
    BUILD.mkdir(exist_ok=True)
    if WINDOWS:
        write_icon(BUILD / "icon.ico")
        numbers = tuple(int(n) for n in version().split(".")) + (0,)
        for name, title in PROGRAMS.items():
            info = VERSION_INFO.format(numbers=numbers, text=version(), title=title)
            (BUILD / f"{name}.txt").write_text(info, encoding="utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--distpath", str(BUILD),
                    "--workpath", str(BUILD / "work"), str(ROOT / "desktop" / "sound-matcher.spec")], check=True)
    app = BUILD / "app"
    manual = (ROOT / "desktop" / MANUAL).read_text(encoding="utf-8")
    (app / MANUAL).write_text(manual, encoding="utf-8-sig", newline="\r\n" if WINDOWS else "\n")
    return app


def check(app: Path) -> None:
    """Program z paczki ma się uruchamiać i znać swoją wersję."""
    p = subprocess.run([str(app / "sound-matcher"), "--version"], capture_output=True, encoding="utf-8", errors="replace")
    if p.returncode or version() not in p.stdout:
        raise SystemExit(f"Program z paczki nie działa (kod {p.returncode}):\n{p.stdout}{p.stderr}")


def pack(app: Path, out_dir: Path) -> Path:
    """dist/sound-matcher-<wersja>-<system>.zip albo .tar.gz z jednym katalogiem w środku."""
    top = f"sound-matcher-{version()}"
    out_dir.mkdir(parents=True, exist_ok=True)
    machine = {"amd64": "x64", "x86_64": "x64"}.get(platform.machine().lower(), platform.machine().lower())
    path = out_dir / f"{top}-{'windows' if WINDOWS else 'linux'}-{machine}{'.zip' if WINDOWS else '.tar.gz'}"
    part = path.with_name(path.name + ".part")
    if WINDOWS:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED) as zf:
            for p in sorted(app.rglob("*")):
                if p.is_file():
                    zf.write(p, f"{top}/{p.relative_to(app).as_posix()}")
    else:
        with tarfile.open(part, "w:gz", compresslevel=6) as tf:
            tf.add(app, top)
    part.replace(path)
    return path


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    app = freeze()
    check(app)
    size = sum(p.stat().st_size for p in app.rglob("*") if p.is_file() and not p.is_symlink())
    path = pack(app, ROOT / "dist")
    print(f"{path.relative_to(ROOT)}  ({path.stat().st_size / 2**20:.0f} MB, po rozpakowaniu {size / 2**20:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
