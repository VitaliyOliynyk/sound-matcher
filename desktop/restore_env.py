"""Hak startowy (Linux): PyInstaller kieruje LD_LIBRARY_PATH na biblioteki z paczki.

Program już je wczytał, a systemowy ffmpeg i odtwarzacz muszą dostać swoje własne.
"""
import os

original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
if original is not None:
    os.environ["LD_LIBRARY_PATH"] = original
else:
    os.environ.pop("LD_LIBRARY_PATH", None)
