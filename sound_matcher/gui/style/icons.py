"""Ikony liniowe 24×24 rysowane z SVG w kolorze motywu (bez plików w paczce)."""
from __future__ import annotations

import tempfile
from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

_PATHS = {
    "add": '<path d="M12 5v14M5 12h14"/>',
    "list": '<path d="M8 6h13M8 12h13M8 18h13M3.5 6h.01M3.5 12h.01M3.5 18h.01"/>',
    "trash": '<path d="M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13M10 11v5M14 11v5"/>',
    "play": '<path d="M7 4.5v15l12-7.5z" fill="{c}"/>',
    "stop": '<rect x="6" y="6" width="12" height="12" rx="1.5" fill="{c}"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    "sound": '<path d="M4 9.5v5h3.5L12 19V5L7.5 9.5z"/><path d="M15.5 9a4.2 4.2 0 0 1 0 6M18.3 6.2a8.2 8.2 0 0 1 0 11.6"/>',
    "film": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7.5 5v14M16.5 5v14M3 9.7h4.5M3 14.3h4.5M16.5 9.7H21M16.5 14.3H21"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h4l2 2.5h8a2 2 0 0 1 2 2V17a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "swap": '<path d="M7 4v15M7 19l-3.5-3.5M7 19l3.5-3.5M17 20V5M17 5l-3.5 3.5M17 5l3.5 3.5"/>',
    "check": '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    "check_bold": '<path d="M5 12.5l4.5 4.5L19 7.5" stroke-width="3.2"/>',
    "warning": '<path d="M12 4L2.8 19.5h18.4zM12 10v4.5M12 17.2v.01"/>',
    "error": '<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5.2l3.5 2"/>',
    "skip": '<path d="M5 5l8 7-8 7zM18 5v14"/>',
    "chevron": '<path d="M6 9.5l6 6 6-6" stroke-width="2.4"/>',
    "chevron_right": '<path d="M9.5 6l6 6-6 6" stroke-width="2.4"/>',
    "sliders": '<path d="M4 7h9M19 7h1M4 17h1M11 17h9"/><circle cx="16" cy="7" r="2.6"/><circle cx="8" cy="17" r="2.6"/>',
    "close": '<path d="M7 7l10 10M17 7L7 17"/>',
    "minus": '<path d="M5 12h14"/>',
    "fit": '<path d="M4 9V5h4M20 9V5h-4M4 15v4h4M20 15v4h-4"/>',
}
_SVG = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{c}" '
        'stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">{body}</svg>')

# Znak programu: obraz (górny pasek) i dźwięk (dolny) przesunięty tak, by do niego pasował.
_APP = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">
<rect x="2" y="2" width="60" height="60" rx="14" fill="#17212e"/>
<path d="M12 27h26L52 38H26z" fill="#338ced" opacity=".38"/>
<rect x="12" y="15" width="26" height="12" rx="3" fill="#ffffff"/>
<rect x="41" y="15" width="11" height="12" rx="3" fill="#7d8896"/>
<rect x="12" y="38" width="11" height="12" rx="3" fill="#7d8896"/>
<rect x="26" y="38" width="26" height="12" rx="3" fill="#338ced"/>
</svg>"""


def _svg(name: str, color: str) -> str:
    return _SVG.format(c=color, body=_PATHS[name].format(c=color))


def _render(svg: str, size: int, ratio: float) -> QPixmap:
    pixmap = QPixmap(QSize(round(size * ratio), round(size * ratio)))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    QSvgRenderer(QByteArray(svg.encode())).render(painter, QRectF(pixmap.rect()))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


@lru_cache(maxsize=256)
def pixmap(name: str, color: str, size: int = 18, ratio: float = 1.0) -> QPixmap:
    return _render(_svg(name, color), size, ratio)


def icon(name: str, color: str, disabled: str | None = None) -> QIcon:
    result = QIcon()
    for ratio in (1.0, 1.5, 2.0, 3.0):
        result.addPixmap(pixmap(name, color, 18, ratio))
        if disabled:
            result.addPixmap(pixmap(name, disabled, 18, ratio), QIcon.Mode.Disabled)
    return result


def app_pixmap(size: int, ratio: float = 1.0) -> QPixmap:
    return _render(_APP, size, ratio)


def app_icon() -> QIcon:
    result = QIcon()
    for size in (16, 24, 32, 48, 64, 128, 256):
        result.addPixmap(app_pixmap(size))
    return result


@lru_cache(maxsize=32)
def file(name: str, color: str) -> str:
    """Ikona jako plik SVG: arkusz stylów Qt przyjmuje obrazy tylko z plików."""
    path = _directory() / f"{name}-{color.lstrip('#')}.svg"
    path.write_text(_svg(name, color), encoding="utf-8")
    return path.as_posix()


@lru_cache(maxsize=1)
def _directory() -> Path:
    # obiekt trzymany w _keep, żeby katalog zniknął dopiero z końcem programu
    _keep.append(tempfile.TemporaryDirectory(prefix="sound-matcher-gui-"))
    return Path(_keep[0].name)


_keep: list[tempfile.TemporaryDirectory] = []
