/** Para plików na liście: ustawienia, stan i wynik. Obiekty są niezmienne; nowy stan to nowy obiekt. */
import type { Analysis, FinalEvent, Piece, Stage, Verified } from "./events";
import { LOW_CONFIDENCE, REVIEW_MS } from "./options";

export type JobState = "waiting" | "running" | "cancelling" | "done" | "skipped" | "failed" | "cancelled";

export interface Pair {
  readonly source: string;
  readonly target: string;
  readonly srcTrack: number;
  readonly refTrack: number | null;
  readonly name: string | null;
}

interface Progress {
  readonly state: JobState;
  readonly stage: Stage | null;
  readonly fraction: number | null;
  readonly analysis: Analysis | null;
  readonly verified: Verified | null;
  readonly result: Extract<FinalEvent, { event: "finished" }> | null;
  readonly message: string;
  readonly seconds: number;
  readonly log: readonly string[];
}

export interface Job extends Pair, Progress {
  readonly id: number;
}

/** Stan pary, która jeszcze nie ruszyła; przywraca go też ponowne uruchomienie. */
export const FRESH: Progress = {
  state: "waiting", stage: null, fraction: null, analysis: null, verified: null, result: null,
  message: "", seconds: 0, log: [],
};

export function pair(source: string, target: string, rest: Partial<Pair> = {}): Pair {
  return { srcTrack: 0, refTrack: null, name: null, ...rest, source, target };
}

export function isActive(job: Job): boolean {
  return job.state === "running" || job.state === "cancelling";
}

export function isWeak(piece: Piece): boolean {
  return piece.kind === "src" && piece.confidence < LOW_CONFIDENCE;
}

/** Gotowe, ale do ręcznego sprawdzenia: fragmenty o niskiej pewności albo za duży rozjazd. */
export function isSuspicious(job: Job): boolean {
  if (job.state !== "done" || !job.analysis) return false;
  return job.analysis.pieces.some(isWeak) || (job.verified?.p95_ms ?? 0) > REVIEW_MS;
}

function needsRun(job: Job, analyzeOnly: boolean): boolean {
  return job.state !== "done" || (!analyzeOnly && job.result?.mode === "analysis");
}

/** Pary bez wyniku; gdy wszystkie są gotowe, ponownie cała lista. */
export function jobsToRun(jobs: readonly Job[], analyzeOnly: boolean): readonly Job[] {
  const missing = jobs.filter((j) => needsRun(j, analyzeOnly));
  return missing.length ? missing : jobs;
}
