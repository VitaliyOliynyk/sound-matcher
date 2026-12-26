# Przepis PyInstaller: jeden katalog z dwoma programami, oknem i konsolą. Uruchamia go build_app.py.
import sys
from pathlib import Path

HERE = Path(SPECPATH)
WINDOWS = sys.platform == "win32"
WINDOW_NAME = "Sound Matcher" if WINDOWS else "sound-matcher-gui"
ICON = Path(DISTPATH) / "icon.ico"
VERSION = Path(DISTPATH) / "version.txt"

# Program liczy tylko scipy.fft (ta potrzebuje jeszcze linalg i special); reszta SciPy to ok. 1/3 paczki
NOT_NEEDED = ["tkinter", "pytest", "PIL", "IPython", "matplotlib"] + [f"scipy.{m}" for m in (
    "cluster", "datasets", "differentiate", "fftpack", "integrate", "interpolate", "io", "ndimage", "odr",
    "optimize", "signal", "sparse", "spatial", "stats")]
# Wtyczki Qt ciągną moduły, których okno nie używa (PDF, QML, klawiatura ekranowa, programowe OpenGL), a motyw GTK
# łączyłby biblioteki z paczki z nowszymi z systemu
UNUSED_QT = ("qt6pdf", "qt6qml", "qt6quick", "virtualkeyboard", "opengl32sw", "qpdf", "qt6network", "qtuiotouch",
             "networkinformation", "/tls/", "libqgtk3")


def keep(entry) -> bool:
    name = entry[0].replace("\\", "/").lower()
    if "/translations/" in name:
        return name.endswith("/qtbase_pl.qm")
    return not any(part in name for part in UNUSED_QT)


def analyse(script: str, excludes=()) -> Analysis:
    a = Analysis([str(HERE / script)], pathex=[str(HERE.parent)], excludes=[*NOT_NEEDED, *excludes],
                 runtime_hooks=[] if WINDOWS else [str(HERE / "restore_env.py")])
    a.binaries = [e for e in a.binaries if keep(e)]
    a.datas = [e for e in a.datas if keep(e)]
    return a


def program(a: Analysis, name: str, console: bool) -> EXE:
    return EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name=name, console=console, upx=False,
               icon=str(ICON) if WINDOWS else None, version=str(VERSION) if WINDOWS else None)


window = analyse("window.py")
console = analyse("console.py", ["PySide6", "shiboken6"])
COLLECT(program(window, WINDOW_NAME, console=False), window.binaries, window.datas,
        program(console, "sound-matcher", console=True), console.binaries, console.datas,
        name="app", upx=False)
