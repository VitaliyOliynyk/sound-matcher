/** Kolejka: wykonuje pary po kolei i przekłada zdarzenia procesu na stan pary. */
import type { PlannedTask, Processes } from "./backend";
import type { FinalEvent, JobEvent } from "./events";
import { FRESH } from "./job";
import type { JobList } from "./job-list";
import { Observable } from "./observable";
import { runWorker } from "./worker";

export interface Task extends PlannedTask {
  readonly id: number;
}

export class JobQueue extends Observable {
  /** Zaczyna się para o podanym numerze. */
  onStarted: (id: number) => void = () => {};
  /** Kolejka skończyła się sama, bez przerwania. */
  onDrained: () => void = () => {};

  #tasks: readonly Task[] = [];
  #current: { task: Task; started: number; cancel: () => void } | null = null;

  constructor(
    private readonly list: JobList,
    private readonly processes: Processes,
    private readonly now: () => number = () => performance.now(),
  ) {
    super();
  }

  get running(): boolean {
    return this.#current !== null;
  }

  start(tasks: readonly Task[]): void {
    if (this.running || !tasks.length) return;
    for (const { id } of tasks) this.list.update(id, FRESH);
    this.#tasks = tasks;
    this.#next();
  }

  /** Para ma już ustalone opcje i czeka na swoją kolej. */
  isWaiting(id: number): boolean {
    return this.#tasks.some((t) => t.id === id);
  }

  /** Czekające pary, które już się nie uruchomią (np. usunięte z listy). */
  discard(ids: ReadonlySet<number>): void {
    this.#tasks = this.#tasks.filter((t) => !ids.has(t.id));
  }

  /** Przerywa bieżącą parę; pozostałe wracają do oczekujących. */
  cancel(): void {
    this.#tasks = [];
    if (!this.#current) return;
    this.list.update(this.#current.task.id, { state: "cancelling" });
    this.#current.cancel();
  }

  #next(): void {
    const [task, ...rest] = this.#tasks;
    if (!task) return;
    this.#tasks = rest;
    const current = { task, started: this.now(), cancel: () => {} };
    this.#current = current;
    this.list.update(task.id, { state: "running" });
    this.onStarted(task.id);
    this.notify();
    current.cancel = runWorker(this.processes, task.args, {
      event: (event) => this.#onEvent(task.id, event),
      finished: (final) => this.#onFinished(final),
    });
  }

  #onEvent(id: number, event: Exclude<JobEvent, FinalEvent>): void {
    switch (event.event) {
      case "log":
        this.list.update(id, { log: [...(this.list.get(id)?.log ?? []), ...event.text.split(/\r?\n/)] });
        break;
      case "progress":
        this.list.update(id, { stage: event.stage, fraction: event.fraction });
        break;
      case "analysis":
        this.list.update(id, { analysis: event });
        break;
      case "verified":
        this.list.update(id, { verified: event });
        break;
    }
  }

  #onFinished(final: FinalEvent): void {
    if (!this.#current) return;
    const { task, started } = this.#current;
    const ended = { stage: null, fraction: null, seconds: (this.now() - started) / 1000 };
    switch (final.event) {
      case "finished":
        this.list.update(task.id, { ...ended, state: "done", result: final });
        break;
      case "failed":
        this.list.update(task.id, { ...ended, state: "failed", message: final.message });
        break;
      case "cancelled":
        this.list.update(task.id, { ...ended, state: "cancelled" });
        void this.processes.removePart(task.part);       // zostaje tylko po procesie zamkniętym siłą
        break;
    }
    this.#current = null;
    if (this.#tasks.length) {
      this.#next();
      return;
    }
    this.notify();
    if (final.event !== "cancelled") this.onDrained();
  }
}
