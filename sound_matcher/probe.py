"""Odczyt metadanych plików przez ffprobe."""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .tools import Tools, run

DEFAULT_LAYOUTS = {1: "mono", 2: "stereo", 3: "2.1", 4: "quad", 5: "5.0", 6: "5.1", 7: "6.1", 8: "7.1"}


@dataclass
class AudioStream:
    index: int          # indeks bezwzględny w pliku
    a_index: int        # indeks względny (0:a:N)
    codec: str
    sample_rate: int
    channels: int
    channel_layout: str
    language: str
    title: str
    frame_size: int
    profile: str = ""
    bit_rate: int = 0               # b/s, 0 = nieznany
    bits_per_raw_sample: int = 0

    @property
    def layout(self) -> str:
        if self.channel_layout and self.channel_layout != "unknown":
            return self.channel_layout
        return DEFAULT_LAYOUTS.get(self.channels, f"{self.channels}c")

    def describe(self) -> str:
        parts = [f"#{self.a_index}", self.codec, f"{self.sample_rate} Hz", self.layout, self.language or "und"]
        if self.profile and self.profile not in ("unknown", "LC"):
            parts.append(f"({self.profile})")
        if self.title:
            parts.append(f"„{self.title}”")
        return " ".join(parts)


@dataclass
class VideoStream:
    index: int                      # indeks bezwzględny w pliku
    codec: str
    attached_pic: bool = False      # okładka (w MKV to załącznik-obraz)
    color_transfer: str = ""
    dovi: bool = False              # rekord konfiguracji Dolby Vision
    filename: str = ""
    mimetype: str = ""


@dataclass
class AttachmentStream:
    """Załącznik MKV, który nie jest okładką (np. czcionka do napisów)."""
    filename: str = ""
    mimetype: str = ""


@dataclass
class SubtitleStream:
    codec: str
    default: bool = False
    forced: bool = False


@dataclass
class MediaInfo:
    path: Path
    format_name: str
    duration: float
    video: list[VideoStream] = field(default_factory=list)
    audio: list[AudioStream] = field(default_factory=list)
    subtitles: list[SubtitleStream] = field(default_factory=list)
    attachments: list[AttachmentStream] = field(default_factory=list)
    size: int = 0

    @property
    def main_video(self) -> list[VideoStream]:
        return [v for v in self.video if not v.attached_pic]

    @property
    def video_codecs(self) -> list[str]:
        return [v.codec for v in self.main_video]

    @property
    def subtitle_codecs(self) -> list[str]:
        return [s.codec for s in self.subtitles]

    @property
    def is_avi(self) -> bool:
        return self.format_name.split(",")[0] == "avi"

    def hdr_description(self) -> str:
        """Krótki opis HDR/Dolby Vision pierwszego strumienia wideo („” gdy SDR)."""
        if not self.main_video:
            return ""
        v = self.main_video[0]
        parts = []
        if v.dovi:
            parts.append("Dolby Vision")
        if v.color_transfer == "smpte2084":
            parts.append("HDR10 (PQ)")
        elif v.color_transfer == "arib-std-b67":
            parts.append("HLG")
        return " + ".join(parts)


def probe(tools: Tools, path: Path) -> MediaInfo:
    return parse_probe(path, run(probe_command(tools, path)).stdout)


def probe_command(tools: Tools, path: Path) -> list[str]:
    return [tools.ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)]


def parse_probe(path: Path, output: bytes) -> MediaInfo:
    """Metadane z wyjścia polecenia `probe_command`."""
    data = json.loads(output.decode("utf-8", "replace"))
    fmt = data.get("format", {})
    info = MediaInfo(path=path, format_name=fmt.get("format_name", ""), duration=_float(fmt.get("duration")),
                     size=int(_float(fmt.get("size"))))
    stream_durations = []
    for st in data.get("streams", []):
        kind = st.get("codec_type")
        tags = {k.lower(): v for k, v in (st.get("tags") or {}).items()}
        disp = st.get("disposition") or {}
        if kind == "video":
            side = [d.get("side_data_type", "") for d in st.get("side_data_list") or []]
            info.video.append(VideoStream(
                index=int(st["index"]),
                codec=st.get("codec_name", "?"),
                attached_pic=bool(disp.get("attached_pic")),
                color_transfer=st.get("color_transfer", ""),
                dovi=any("DOVI" in s for s in side),
                filename=tags.get("filename", ""),
                mimetype=tags.get("mimetype", ""),
            ))
            if not disp.get("attached_pic"):
                stream_durations.append(_float(st.get("duration")))
        elif kind == "audio":
            info.audio.append(AudioStream(
                index=int(st["index"]),
                a_index=len(info.audio),
                codec=st.get("codec_name", "?"),
                sample_rate=int(st.get("sample_rate") or 48000),
                channels=int(st.get("channels") or 2),
                channel_layout=st.get("channel_layout", ""),
                language=tags.get("language", ""),
                title=tags.get("title", ""),
                frame_size=int(st.get("frame_size") or 0),
                profile=st.get("profile", "") or "",
                bit_rate=int(_float(st.get("bit_rate"))),
                bits_per_raw_sample=int(_float(st.get("bits_per_raw_sample"))),
            ))
            stream_durations.append(_float(st.get("duration")))
        elif kind == "subtitle":
            info.subtitles.append(SubtitleStream(
                codec=st.get("codec_name", "?"),
                default=bool(disp.get("default")),
                forced=bool(disp.get("forced")),
            ))
        elif kind == "attachment":
            info.attachments.append(AttachmentStream(tags.get("filename", ""), tags.get("mimetype", "")))
    if info.duration <= 0:
        info.duration = max(stream_durations, default=0.0)
    return info


def _float(v) -> float:
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0
