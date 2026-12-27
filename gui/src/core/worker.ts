/** Adapter: linie i kod wyjścia procesu jako zdarzenia zadania z dokładnie jednym zdarzeniem końcowym. */
import type { Processes, ProcessExit } from "./backend";
import { decode, isFinal, type FinalEvent, type JobEvent } from "./events";

export interface WorkerListener {
  event(event: Exclude<JobEvent, FinalEvent>): void;
  /** Dokładnie raz, zawsze po zakończeniu procesu. */
  finished(final: FinalEvent): void;
}

/** Uruchamia zadanie; zwraca funkcję, która je przerywa. */
export function runWorker(processes: Processes, args: readonly string[], listener: WorkerListener): () => void {
  let final: FinalEvent | null = null;
  let cancelled = false;
  const strange: string[] = [];

  const stop = processes.start(args, {
    line(text) {
      const event = decode(text);
      if (!event) strange.push(text.slice(0, 200));
      else if (isFinal(event)) final = event;
      else listener.event(event);
    },
    exit(status) {
      listener.finished(final ?? (cancelled ? { event: "cancelled" } : failure(status, strange)));
    },
  });
  return () => {
    if (cancelled) return;
    cancelled = true;
    stop();
  };
}

function failure(status: ProcessExit, strange: readonly string[]): FinalEvent {
  if (status.error) return { event: "failed", message: status.error };
  const details = [...strange, status.stderr.trim()].filter(Boolean).join("\n");
  const message = `Proces zakończył się nieoczekiwanie (kod ${status.code ?? "nieznany"}).`;
  return { event: "failed", message: details ? `${message}\n${details}` : message };
}
