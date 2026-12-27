/** Teksty i formaty liczb używane w kilku widokach. */
import type { AudioTrack, MediaInfo } from "./backend";
import type { Analysis, Mode, Piece, Stage } from "./events";
import { isSuspicious, isWeak, type Job } from "./job";

export const STAGE_TEXT: Record<Stage, string> = {
  probe: "Odczyt plików",
  decode_source: "Dekodowanie dźwięku",
  decode_target: "Dekodowanie wzorca",
  scan: "Szukanie prędkości",
  match: "Dopasowanie",
  mux: "Zapis pliku",
  verify: "Pomiar synchronizacji",
};
const MODE_TEXT: Record<Mode, string> = {
  shortcut: "Połączono bez analizy",
  copy: "Dźwięk skopiowany",
  encode: "Dźwięk zakodowany",
  analysis: "Sama analiza",
};

// ---------------------------------------------------------------- liczby

export function number(value: number, digits = 1, sign = false): string {
  const text = Math.abs(value).toFixed(digits).replace(".", ",");
  if (value < 0) return `−${text}`;
  return sign ? `+${text}` : text;
}

/** 1:02:03 albo 2:03; na życzenie z dziesiątymi sekundy. */
export function clock(seconds: number, tenths = false): string {
  const total = tenths ? Math.floor(seconds * 10 + 0.5) : Math.floor(seconds + 0.5) * 10;
  const s = Math.floor(total / 10);
  const text = s >= 3600
    ? `${Math.floor(s / 3600)}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`
    : `${Math.floor(s / 60)}:${two(s % 60)}`;
  return tenths ? `${text},${total % 10}` : text;
}

/** 01:02:03.456, jak w raporcie konsoli. */
export function exactTime(seconds: number): string {
  const ms = Math.round(Math.abs(seconds) * 1000);
  const s = Math.floor(ms / 1000);
  const text = `${two(Math.floor(s / 3600))}:${two(Math.floor(s / 60) % 60)}:${two(s % 60)}`;
  return `${seconds < 0 ? "-" : ""}${text}.${String(ms % 1000).padStart(3, "0")}`;
}

function two(value: number): string {
  return String(value).padStart(2, "0");
}

/** Polska odmiana po liczebniku: 1 para, 2 pary, 5 par. */
export function plural(n: number, one: string, few: string, many: string): string {
  if (n === 1) return `${n} ${one}`;
  const teen = n % 100 >= 12 && n % 100 <= 14;
  return `${n} ${n % 10 >= 2 && n % 10 <= 4 && !teen ? few : many}`;
}

// ---------------------------------------------------------------- ścieżki

export function fileName(path: string): string {
  return path.split(/[\\/]/).at(-1) ?? path;
}

export function folderOf(path: string): string {
  const cut = Math.max(path.lastIndexOf("/"), path.lastIndexOf("\\"));
  return cut < 0 ? "" : path.slice(0, cut) || path.slice(0, 1);
}

/** Nazwa wyniku, gdy użytkownik nie poda własnej. */
export function defaultName(target: string): string {
  return target ? `${fileName(target).replace(/(?<=.)\.[^.]*$/, "")}.mkv` : "jak plik z obrazem, .mkv";
}

// ---------------------------------------------------------------- pary

export function gaps(analysis: Analysis): readonly Piece[] {
  return analysis.pieces.filter((p) => p.kind === "gap");
}

export function status(job: Job): string {
  switch (job.state) {
    case "waiting": return "Czeka";
    case "running": return job.stage ? STAGE_TEXT[job.stage] : "Uruchamianie";
    case "cancelling": return "Przerywanie…";
    case "done": return isSuspicious(job) ? "Do sprawdzenia" : "Gotowe";
    case "skipped": return "Pominięte";
    case "failed": return "Błąd";
    case "cancelled": return "Przerwane";
  }
}

/** Dwie linie kolumny „Wynik”. */
export function result(job: Job): readonly [string, string] {
  if (job.state === "failed") return [job.message.trim().split("\n")[0] ?? "", ""];
  if (job.state === "skipped") return ["Wynik już istnieje", ""];
  if (job.state !== "done" || !job.result) return ["", ""];
  const notes: string[] = [];
  const missing = job.analysis ? gaps(job.analysis).length : 0;
  if (missing) notes.push(plural(missing, "luka", "luki", "luk"));
  if (job.verified) notes.push(`rozjazd ${number(job.verified.p95_ms)} ms`);
  notes.push(`czas ${clock(job.seconds)}`);
  return [MODE_TEXT[job.result.mode], notes.join(" · ")];
}

export function summary(jobs: readonly Job[]): string {
  const done = jobs.filter((j) => j.state === "done");
  const review = done.filter(isSuspicious).length;
  const failed = jobs.filter((j) => j.state === "failed").length;
  return [
    plural(jobs.length, "para", "pary", "par"),
    done.length && `gotowe: ${done.length}`,
    review && `do sprawdzenia: ${review}`,
    failed && `błędy: ${failed}`,
  ].filter(Boolean).join(" · ");
}

/** Dlaczego w szczegółach nie ma osi czasu. */
export function whyNoTimeline(job: Job): string {
  switch (job.state) {
    case "failed": return job.message;
    case "done": return "Pliki mają równą długość, więc dźwięk został dołączony bez analizy.";
    case "skipped": return "Plik wynikowy już istniał, więc ta para została pominięta.";
    default: return "Oś czasu pojawi się tu po analizie.";
  }
}

export interface Figure {
  readonly caption: string;
  readonly value: string;
}

export function figures(job: Job): readonly Figure[] {
  const a = job.analysis;
  if (!a) return [];
  const missing = gaps(a);
  const seconds = missing.reduce((sum, g) => sum + g.t1 - g.t0, 0);
  return [
    { caption: "Prędkość źródła", value: a.speed === 1 ? "bez zmiany" : `${number((a.speed - 1) * 100, 3, true)}%` },
    { caption: "Odcinki", value: String(a.pieces.length - missing.length) },
    { caption: "Luki", value: missing.length ? `${missing.length} · ${number(seconds)} s` : "brak" },
    { caption: "Pewne fragmenty", value: `${Math.round(a.reliable_ratio * 100)}%` },
    { caption: "Rozjazd (95%)", value: job.verified ? `${number(job.verified.p95_ms)} ms` : "–" },
  ];
}

/** Opis odcinka w dymku osi czasu. */
export function describePiece(p: Piece, silence: boolean): string {
  const rows = [`Obraz: ${exactTime(p.t0)} – ${exactTime(p.t1)}  (${number(p.t1 - p.t0, 2)} s)`];
  if (p.kind === "gap") {
    rows.push(`Brak w źródle: ${silence ? "cisza" : "zostaje oryginalny dźwięk"}`);
  } else {
    rows.push(
      `Źródło: ${exactTime(p.source_t0)} – ${exactTime(p.source_t1)}`,
      `Przesunięcie: ${number(p.offset, 3, true)} s`,
      `Pewność: ${number(p.confidence, 2)}${isWeak(p) ? " (niska, sprawdź ręcznie)" : ""}`,
    );
  }
  return rows.join("\n");
}

// ---------------------------------------------------------------- pliki

export function trackText(t: AudioTrack): string {
  const text = `${t.index + 1}. ${t.language || "język nieznany"}, ${t.codec.toUpperCase()} ${t.layout}`;
  return t.title ? `${text}, „${t.title}”` : text;
}

export function mediaText(info: MediaInfo): string {
  return [
    clock(info.duration),
    info.video && info.video.toUpperCase() + (info.hdr && ` ${info.hdr}`),
    `ścieżki audio: ${info.audio.length}`,
    info.size > 1e8 ? `${number(info.size / 1e9, 2)} GB` : `${number(info.size / 1e6)} MB`,
  ].filter(Boolean).join(" · ");
}

/** Backend zgłasza błędy jako tekst albo `Error`. */
export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : String(error);
}
