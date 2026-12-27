"""Paczka dla użytkownika, który nie ma Pythona ani uv: katalog z programem okienkowym i konsolowym.

Uruchomienie:  uv run --group app build_app.py
Część konsolową pakuje PyInstaller, a okno (Tauri) kompiluje Docker. Powstaje paczka dla systemu, na którym
działa skrypt; paczkę dla Linuksa robi też sam Docker (README, „Paczki w dist/”).
"""
from __future__ import annotations

import argparse
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

from build_dist import ROOT, version

BUILD = ROOT / "build"                  # zostaje na dysku: pamięć podręczna PyInstallera skraca następne budowy
WINDOWS = sys.platform == "win32"
EXE = ".exe" if WINDOWS else ""
MANUAL = "INSTRUKCJA.txt"

VERSION_INFO = """VSVersionInfo(
  ffi=FixedFileInfo(filevers={numbers}, prodvers={numbers}),
  kids=[
    StringFileInfo([StringTable('041504B0', [
      StringStruct('FileDescription', 'Sound Matcher (wiersz poleceń)'), StringStruct('ProductName', 'Sound Matcher'),
      StringStruct('FileVersion', '{text}'), StringStruct('ProductVersion', '{text}')])]),
    VarFileInfo([VarStruct('Translation', [0x0415, 1200])])])
"""


def build_window() -> Path:
    """Program okna. Kompiluje go Docker, więc na komputerze nie trzeba Rust, Node ani Visual Studio."""
    if not shutil.which("docker"):
        raise SystemExit("Okno kompiluje Docker, a nie ma go w PATH: https://docs.docker.com/get-started/get-docker/")
    target = "window-windows" if WINDOWS else "window-linux"
    subprocess.run(["docker", "build", "--target", target, "--output", str(BUILD / "window"), str(ROOT)], check=True)
    return BUILD / "window" / f"sound-matcher-gui{EXE}"


def freeze() -> Path:
    """Katalog z gotowym programem konsolowym."""
    BUILD.mkdir(exist_ok=True)
    if WINDOWS:
        numbers = tuple(int(n) for n in version().split(".")) + (0,)
        (BUILD / "version.txt").write_text(VERSION_INFO.format(numbers=numbers, text=version()), encoding="utf-8")
    subprocess.run([sys.executable, "-m", "PyInstaller", "--noconfirm", "--log-level", "WARN", "--distpath", str(BUILD),
                    "--workpath", str(BUILD / "work"), str(ROOT / "desktop" / "sound-matcher.spec")], check=True)
    return BUILD / "app"


def check(app: Path) -> None:
    """Program z paczki ma się uruchamiać i znać swoją wersję."""
    p = subprocess.run([str(app / "sound-matcher"), "--version"], capture_output=True, encoding="utf-8", errors="replace")
    if p.returncode or version() not in p.stdout:
        raise SystemExit(f"Program z paczki nie działa (kod {p.returncode}):\n{p.stdout}{p.stderr}")


def pack(app: Path, out_dir: Path) -> Path:
    """dist/sound-matcher-<wersja>-tauri-<system>.zip albo .tar.gz z jednym katalogiem w środku."""
    top = f"sound-matcher-{version()}-tauri"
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
    ap = argparse.ArgumentParser(description="Paczka z programem dla użytkownika bez Pythona")
    ap.add_argument("--window", type=Path, metavar="PLIK", help="gotowy program okna (bez tego skompiluje go Docker)")
    window = ap.parse_args().window or build_window()
    app = freeze()
    check(app)
    shutil.copy2(window, app / f"sound-matcher-gui{EXE}")
    manual = (ROOT / "desktop" / MANUAL).read_text(encoding="utf-8")
    (app / MANUAL).write_text(manual, encoding="utf-8-sig", newline="\r\n" if WINDOWS else "\n")
    size = sum(p.stat().st_size for p in app.rglob("*") if p.is_file() and not p.is_symlink())
    path = pack(app, ROOT / "dist")
    print(f"{path.relative_to(ROOT)}  ({path.stat().st_size / 2**20:.0f} MB, po rozpakowaniu {size / 2**20:.0f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
