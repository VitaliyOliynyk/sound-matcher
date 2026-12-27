/** Zdarzenia zadania z trybu `--events json`. Nazwy pól są takie jak w protokole konsoli. */

export const STAGES = ["probe", "decode_source", "decode_target", "scan", "match", "mux", "verify"] as const;
export type Stage = (typeof STAGES)[number];

/** Element osi czasu obrazu; `source_*` to odpowiadający mu fragment źródła. */
export interface Piece {
  readonly kind: "src" | "gap";
  readonly t0: number;
  readonly t1: number;
  readonly source_t0: number;
  readonly source_t1: number;
  readonly offset: number;
  readonly confidence: number;
}

export interface Analysis {
  readonly speed: number;
  readonly ref_track: number;
  readonly reliable_ratio: number;
  readonly source_duration: number;
  readonly target_duration: number;
  readonly pieces: readonly Piece[];
}

/** Odcinek wyniku, w którym pomiary zgodnie pokazują rozjazd. */
export interface Drift {
  readonly t0: number;
  readonly t1: number;
  readonly ms: number;
}

export interface Verified {
  readonly median_ms: number;
  readonly p95_ms: number;
  readonly drifts: readonly Drift[];
}

export type Mode = "shortcut" | "copy" | "encode" | "analysis";

export type FinalEvent =
  | { readonly event: "finished"; readonly mode: Mode; readonly output: string | null }
  | { readonly event: "failed"; readonly message: string }
  | { readonly event: "cancelled" };

export type JobEvent =
  | { readonly event: "hello"; readonly protocol: number; readonly version: string }
  | { readonly event: "progress"; readonly stage: Stage; readonly fraction: number | null }
  | { readonly event: "log"; readonly text: string }
  | ({ readonly event: "analysis" } & Analysis)
  | ({ readonly event: "verified" } & Verified)
  | FinalEvent;

const NAMES = new Set(["hello", "progress", "log", "analysis", "verified", "finished", "failed", "cancelled"]);

/** Zdarzenie z linii JSON; null, gdy to nie jest linia protokołu. */
export function decode(line: string): JobEvent | null {
  try {
    const data: unknown = JSON.parse(line);
    if (typeof data === "object" && data !== null && "event" in data && NAMES.has(String(data.event))) {
      return data as JobEvent;
    }
  } catch {
    // niżej: linia spoza protokołu
  }
  return null;
}

export function isFinal(event: JobEvent): event is FinalEvent {
  return event.event === "finished" || event.event === "failed" || event.event === "cancelled";
}
