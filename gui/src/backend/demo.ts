/** Podgląd w przeglądarce (`npm run dev`): atrapa systemu z kilkoma plikami i powolnymi zadaniami. */
import { FakeBackend, MEDIA } from "./fake";

export function demoBackend(): FakeBackend {
  const backend = new FakeBackend(120);
  const rows = [
    ["weak. Serial S01E01 PL.720p.mp4", "Serial.S01E01.2160p.HDR.mkv"],
    ["ok. Film. Część druga PL.1080p.mkv", "Film.Czesc.druga.2160p.DV.mkv"],
    ["slow. Serial S01E02 PL.720p.mp4", "Serial.S01E02.2160p.HDR.mkv"],
    ["fail. Koncert PL.mp4", "Koncert.2160p.mkv"],
    ["ok. Film o bardzo długiej nazwie, która nie mieści się w kolumnie. Wersja reżyserska PL.1080p.mkv", "Film.2160p.mkv"],
  ].map(([s, t]) => ({ source: `D:\\Filmy\\${s}`, target: `D:\\Filmy\\${t}` }));
  for (const { source, target } of rows) {
    backend.media.set(source, { ...MEDIA, hdr: "", video: "h264", size: 1.4e9, audio: MEDIA.audio.slice(0, 1) });
    backend.media.set(target, { ...MEDIA, size: 2.4e10 });
  }
  backend.lists.set("D:\\Filmy\\lista.csv", rows);
  backend.picks.push("D:\\Filmy\\lista.csv", rows[0]!.source, rows[0]!.target);
  Object.assign(window, { backend });                   // do sterowania z konsoli przeglądarki
  return backend;
}
