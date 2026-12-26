"""Budowa dystrybucji w dist/: archiwum ZIP z programem i README oraz wheel.

Uruchomienie:  uv run build_dist.py
"""
from __future__ import annotations

import subprocess
import sys
import time
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAME = "sound-matcher"
PACKAGE = "sound_matcher"
# Jawna lista (plik, końce linii): do paczki trafia tylko to, co potrzebne do uruchomienia.
FILES = [
    ("README.md", "lf"),
    ("pyproject.toml", "lf"),
    ("uv.lock", "lf"),
    ("sound-matcher.bat", "crlf"),
    ("sound-matcher-gui.bat", "crlf"),
    ("sound-matcher", "lf"),
    ("sound-matcher-gui", "lf"),
]
EXECUTABLE = {"sound-matcher", "sound-matcher-gui"}


def version() -> str:
    return tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]


def dist_files() -> list[tuple[str, str]]:
    package = sorted(p.relative_to(ROOT).as_posix() for p in (ROOT / PACKAGE).rglob("*.py"))
    return FILES + [(p, "lf") for p in package]


def _eol(data: bytes, mode: str) -> bytes:
    data = data.replace(b"\r\n", b"\n")
    return data.replace(b"\n", b"\r\n") if mode == "crlf" else data


def build_zip(out_dir: Path) -> Path:
    """dist/sound-matcher-<wersja>.zip z jednym katalogiem sound-matcher-<wersja>/."""
    top = f"{NAME}-{version()}"
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"{top}.zip"
    part = out_dir / f"{top}.zip.part"
    with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for rel, eol in dist_files():
            src = ROOT / rel
            info = zipfile.ZipInfo(f"{top}/{rel}", date_time=time.localtime(src.stat().st_mtime)[:6])
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3                  # uprawnienia uniksowe, honorowane przez unzip
            mode = 0o755 if rel in EXECUTABLE else 0o644
            info.external_attr = (0o100000 | mode) << 16
            zf.writestr(info, _eol(src.read_bytes(), eol))
    part.replace(path)
    return path


def build_wheel(out_dir: Path) -> Path:
    """dist/sound_matcher-<wersja>-py3-none-any.whl przez `uv build`."""
    subprocess.run(["uv", "build", "--wheel", "--quiet", "--out-dir", str(out_dir), str(ROOT)], check=True)
    wheel = out_dir / f"{PACKAGE}-{version()}-py3-none-any.whl"
    if not wheel.exists():
        raise SystemExit(f"uv build nie utworzył {wheel.name}")
    return wheel


def build(out_dir: Path = ROOT / "dist") -> tuple[Path, Path]:
    return build_zip(out_dir), build_wheel(out_dir)


def dirty_files() -> list[str]:
    """Pliki paczki z niezacommitowanymi zmianami (pusta lista, gdy brak gita)."""
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--", *(rel for rel, _ in dist_files())],
                             cwd=ROOT, capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    return [line[3:] for line in out.splitlines()]


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    dirty = dirty_files()
    if dirty:
        print("UWAGA: paczka powstaje z kopii roboczej; niezacommitowane zmiany w: " + ", ".join(dirty))
    zip_path, wheel = build()
    for p in (zip_path, wheel):
        print(f"{p.relative_to(ROOT)}  ({p.stat().st_size / 1024:.0f} KB)")
    with zipfile.ZipFile(zip_path) as zf:
        for name in zf.namelist():
            print(f"  {name}")
    print(f"\nInstalacja w systemie: uv tool install {wheel.relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
