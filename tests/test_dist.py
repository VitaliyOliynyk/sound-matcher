"""Paczka dystrybucyjna: zawartość ZIP i wheel."""
import re
import shutil
import subprocess
import sys
import zipfile

import pytest

import build_dist


def test_zip_has_only_runtime_files(tmp_path):
    path = build_dist.build_zip(tmp_path)
    top = f"sound-matcher-{build_dist.version()}/"
    with zipfile.ZipFile(path) as zf:
        names = {n.removeprefix(top) for n in zf.namelist()}
        assert all(n.startswith(top) for n in zf.namelist())
        assert names == {rel for rel, _ in build_dist.dist_files()}
        assert {"README.md", "pyproject.toml", "uv.lock", "sound-matcher", "sound-matcher.bat",
                "sound-matcher-gui", "sound-matcher-gui.bat", "sound_matcher/cli.py", "sound_matcher/__main__.py",
                "sound_matcher/gui/app.py", "sound_matcher/gui/views/timeline.py"} <= names
        assert not any("__pycache__" in n or n.startswith("tests/") or n.startswith(".") for n in names)
        for name in ("sound-matcher", "sound-matcher-gui"):
            sh, bat = zf.read(top + name), zf.read(f"{top}{name}.bat")
            assert sh.startswith(b"#!/bin/sh\n") and b"\r" not in sh         # LF, inaczej "/bin/sh^M"
            assert bat.count(b"\r\n") == bat.count(b"\n") > 0               # CRLF
            assert (zf.getinfo(top + name).external_attr >> 16) & 0o777 == 0o755


def test_readme_commands_match_version():
    """Polecenia z README da się wkleić bez zmian: konkretna wersja z pyproject.toml, bez zastępników."""
    readme = (build_dist.ROOT / "README.md").read_text(encoding="utf-8")
    v = build_dist.version()
    assert f"uv tool install dist/sound_matcher-{v}-py3-none-any.whl" in readme
    assert f"sound-matcher-{v}.zip" in readme
    blocks = re.findall(r"^```.*?^```", readme, flags=re.M | re.S)
    assert blocks and not [b for b in blocks if "<wersja>" in b]


@pytest.mark.skipif(shutil.which("uv") is None, reason="brak uv")
def test_wheel_has_package_and_entry_point(tmp_path):
    wheel = build_dist.build_wheel(tmp_path)
    with zipfile.ZipFile(wheel) as zf:
        names = zf.namelist()
        assert {"sound_matcher/cli.py", "sound_matcher/gui/views/timeline.py"} <= set(names)
        assert not any(n.startswith("tests/") or n == "build_dist.py" for n in names)
        entry = next(n for n in names if n.endswith("entry_points.txt"))
        text = zf.read(entry).decode()
        assert "sound-matcher = sound_matcher.cli:main" in text
        assert "sound-matcher-gui = sound_matcher.gui.__main__:main" in text


def test_console_does_not_load_the_window():
    """Konsola i jej obraz Dockera działają bez PySide6."""
    code = ("import sys, sound_matcher.cli, sound_matcher.worker; "
            "sys.exit(any(m.startswith(('PySide6', 'sound_matcher.gui')) for m in sys.modules))")
    assert subprocess.run([sys.executable, "-c", code], cwd=build_dist.ROOT).returncode == 0
