"""Odczyt postępu z ffmpeg (bez ffmpeg)."""
import pytest

from sound_matcher.tools import progress_time


@pytest.mark.parametrize("line, seconds", [
    ("out_time_us=1500000\r\n", 1.5),
    ("out_time_us=0", 0.0),
    ("out_time_us=N/A", None),
    ("out_time_us=-9223372036854775807", None),     # „nieznany czas” ffmpeg, nie postęp -137944912055%
    ("out_time_ms=1500000", None),
    ("progress=end", None),
])
def test_progress_time(line, seconds):
    assert progress_time(line) == seconds
