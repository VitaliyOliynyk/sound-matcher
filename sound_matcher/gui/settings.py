"""Ustawienia zapamiętywane między uruchomieniami."""
from __future__ import annotations

import json
from dataclasses import asdict, fields, replace
from pathlib import Path

from PySide6.QtCore import QByteArray, QSettings

from ..pipeline import Options
from ..render import CODECS

# ustawienia pary i przebiegu, a nie całej listy
_NOT_SHARED = {"source", "target", "name", "src_track", "ref_track", "analyze_only", "overwrite"}
_SHARED = [f.name for f in fields(Options) if f.name not in _NOT_SHARED]
DEFAULTS = Options(source=Path(), target=Path())


class Settings:
    def __init__(self, store: QSettings | None = None):
        self._store = store or QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope,
                                         "sound-matcher", "gui")

    def options(self) -> Options:
        """Opcje wspólne listy; source i target to wypełniacze, uzupełnia je `Job.options`."""
        try:
            saved = json.loads(self._store.value("options", "{}"))
            known = {k: v for k, v in saved.items() if k in _SHARED}
        except (ValueError, TypeError, AttributeError):
            return DEFAULTS
        if known.get("out_dir"):
            known["out_dir"] = Path(known["out_dir"])
        if known.get("codec") not in CODECS:
            known.pop("codec", None)
        return replace(DEFAULTS, **known)

    def save_options(self, opts: Options) -> None:
        data = {k: v for k, v in asdict(opts).items() if k in _SHARED and v != getattr(DEFAULTS, k)}
        self._store.setValue("options", json.dumps(data, default=str, ensure_ascii=False))

    @property
    def last_dir(self) -> str:
        return self._store.value("last_dir", "", str)

    @last_dir.setter
    def last_dir(self, path: str | Path) -> None:
        self._store.setValue("last_dir", str(path))

    def layout(self, name: str) -> QByteArray:
        """Zapamiętany układ (rozmiar okna, podział paneli)."""
        value = self._store.value(f"layout/{name}")
        return value if isinstance(value, QByteArray) else QByteArray()

    def save_layout(self, name: str, state: QByteArray) -> None:
        self._store.setValue(f"layout/{name}", state)
