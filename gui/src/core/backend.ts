/**
 * Porty: czego okno potrzebuje od świata. Implementacje są w `src/backend`: prawdziwa (Tauri) i atrapa
 * do testów i podglądu w przeglądarce. Logika w `core` zna tylko te interfejsy.
 */
import type { Pair } from "./job";
import type { Options } from "./options";

export interface AudioTrack {
  readonly index: number;
  readonly codec: string;
  readonly layout: string;
  readonly language: string;
  readonly title: string;
}

export interface MediaInfo {
  readonly duration: number;
  readonly size: number;
  readonly video: string | null;
  readonly hdr: string;
  readonly audio: readonly AudioTrack[];
}

export interface PlannedTask {
  readonly output: string;
  readonly part: string;
  readonly exists: boolean;
  readonly args: readonly string[];
}

/** Pytania do rdzenia (tryb `--serve json`). Błąd ma w `message` tekst dla użytkownika. */
export interface Core {
  /** Katalog, z którego konsola weźmie ffmpeg; null, gdy go nie ma. */
  ffmpegFolder(ffmpegDir: string | null): Promise<string | null>;
  probe(path: string, ffmpegDir: string | null): Promise<MediaInfo>;
  readCsv(path: string): Promise<readonly { source: string; target: string }[]>;
  plan(pairs: readonly Pair[], options: Options): Promise<readonly PlannedTask[]>;
}

export interface ProcessExit {
  readonly code: number | null;
  readonly stderr: string;
  /** Proces w ogóle nie wystartował. */
  readonly error?: string;
}

export interface ProcessListener {
  line(text: string): void;
  /** Dokładnie raz, po ostatniej linii. */
  exit(status: ProcessExit): void;
}

/** Procesy zadań (tryb `--events json`). */
export interface Processes {
  /** Zwraca funkcję, która prosi proces o przerwanie; głuchy proces zostanie zamknięty siłą. */
  start(args: readonly string[], listener: ProcessListener): () => void;
  /** Usuwa niedokończony plik po procesie zamkniętym siłą. */
  removePart(path: string): Promise<void>;
}

export interface PathInfo {
  readonly kind: "file" | "folder" | "missing";
  readonly size: number;
  /** Jednoznaczna ścieżka: dwa zapisy tego samego pliku dają tę samą. */
  readonly canonical: string;
}

export type FileFilter = "media" | "csv";

export interface Files {
  info(paths: readonly string[]): Promise<readonly PathInfo[]>;
  pickFile(title: string, start: string, filter: FileFilter): Promise<string | null>;
  pickFolder(title: string, start: string): Promise<string | null>;
  open(path: string): Promise<void>;
  reveal(path: string): Promise<void>;
}

export interface Store {
  load(): Promise<unknown>;
  save(value: unknown): Promise<void>;
}

export interface DropTarget {
  readonly x: number;
  readonly y: number;
  readonly paths: readonly string[];
}

/** Okno systemowe. */
export interface Shell {
  show(): Promise<void>;
  close(): Promise<void>;
  /** Mruga na pasku zadań, gdy okno jest w tle. */
  attention(): Promise<void>;
  /** Zamykanie w trakcie zadania: `handler` zwraca true, gdy okno może się zamknąć. */
  onClose(handler: () => boolean): void;
  onDrop(handler: (drop: DropTarget) => void): void;
  onFocus(handler: () => void): void;
}

export interface Backend {
  readonly core: Core;
  readonly processes: Processes;
  readonly files: Files;
  readonly store: Store;
  readonly shell: Shell;
}
