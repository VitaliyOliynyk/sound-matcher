/** Zaznaczenie na liście: jedna para bieżąca (jej szczegóły widać) i dowolnie wiele zaznaczonych. */
import type { Job } from "./job";
import { Observable } from "./observable";

export class Selection extends Observable {
  #ids: ReadonlySet<number> = new Set();
  #current: number | null = null;
  #anchor: number | null = null;

  constructor(private readonly jobs: () => readonly Job[]) {
    super();
  }

  has(id: number): boolean {
    return this.#ids.has(id);
  }

  get current(): Job | null {
    return this.jobs().find((j) => j.id === this.#current) ?? null;
  }

  get selected(): readonly Job[] {
    return this.jobs().filter((j) => this.#ids.has(j.id));
  }

  /** Zwykłe kliknięcie: tylko ta para. */
  only(id: number): void {
    this.#set(new Set([id]), id, id);
  }

  /** Ctrl+klik: dodaje albo zdejmuje zaznaczenie. */
  toggle(id: number): void {
    const ids = new Set(this.#ids);
    if (!ids.delete(id)) ids.add(id);
    this.#set(ids, id, id);
  }

  /** Shift+klik: od ostatniego zwykłego kliknięcia do tej pary. */
  extendTo(id: number): void {
    const jobs = this.jobs();
    const from = jobs.findIndex((j) => j.id === this.#anchor);
    const to = jobs.findIndex((j) => j.id === id);
    if (from < 0 || to < 0) {
      this.only(id);
      return;
    }
    const range = jobs.slice(Math.min(from, to), Math.max(from, to) + 1);
    this.#set(new Set(range.map((j) => j.id)), id, this.#anchor);
  }

  all(): void {
    const jobs = this.jobs();
    this.#set(new Set(jobs.map((j) => j.id)), this.#current ?? jobs[0]?.id ?? null, this.#anchor);
  }

  /** Strzałki, Home i End: `step` wierszy od bieżącej pary. */
  move(step: number, extend = false): void {
    const jobs = this.jobs();
    const at = jobs.findIndex((j) => j.id === this.#current);
    const next = jobs[Math.min(jobs.length - 1, Math.max(0, at < 0 ? 0 : at + step))];
    if (!next) return;
    if (extend) this.extendTo(next.id);
    else this.only(next.id);
  }

  /** Po usunięciu par: bieżącą zostaje sąsiad tej, której już nie ma. */
  afterRemoval(before: readonly Job[]): void {
    const left = this.jobs();
    if (left.some((j) => j.id === this.#current)) {
      this.#set(new Set([...this.#ids].filter((id) => left.some((j) => j.id === id))), this.#current, this.#anchor);
      return;
    }
    const at = before.findIndex((j) => j.id === this.#current);
    const alive = (j: Job | undefined) => j && left.find((x) => x.id === j.id);
    const next = before.slice(at + 1).find(alive) ?? before.slice(0, Math.max(0, at)).findLast(alive);
    this.#set(new Set(next ? [next.id] : []), next?.id ?? null, next?.id ?? null);
  }

  #set(ids: ReadonlySet<number>, current: number | null, anchor: number | null): void {
    this.#ids = ids;
    this.#current = current;
    this.#anchor = anchor;
    this.notify();
  }
}
