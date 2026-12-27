# Przepis PyInstaller: katalog z programem konsolowym. Uruchamia go build_app.py, który dokłada program okna.
import sys
from pathlib import Path

HERE = Path(SPECPATH)
WINDOWS = sys.platform == "win32"
ICON = HERE.parent / "gui" / "src-tauri" / "icons" / "icon.ico"

# Program liczy tylko scipy.fft (ta potrzebuje jeszcze linalg i special); reszta SciPy to ok. 1/3 paczki
NOT_NEEDED = ["tkinter", "pytest", "PIL", "IPython", "matplotlib"] + [f"scipy.{m}" for m in (
    "cluster", "datasets", "differentiate", "fftpack", "integrate", "interpolate", "io", "ndimage", "odr",
    "optimize", "signal", "sparse", "spatial", "stats")]

a = Analysis([str(HERE / "console.py")], pathex=[str(HERE.parent)], excludes=NOT_NEEDED,
             runtime_hooks=[] if WINDOWS else [str(HERE / "restore_env.py")])
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="sound-matcher", console=True, upx=False,
          icon=str(ICON) if WINDOWS else None,
          version=str(Path(DISTPATH) / "version.txt") if WINDOWS else None)
COLLECT(exe, a.binaries, a.datas, name="app", upx=False)
