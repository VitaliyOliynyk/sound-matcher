/** Lista par: jedyne miejsce, w którym zmienia się ich stan. */
import { FRESH, type Job, type Pair } from "./job";
import { Observable } from "./observable";

export class JobList extends Observable {
  #jobs: readonly Job[] = [];
  #nextId = 1;

  get jobs(): readonly Job[] {
    return this.#jobs;
  }

  get(id: number): Job | undefined {
    return this.#jobs.find((j) => j.id === id);
  }

  add(pairs: readonly Pair[]): readonly Job[] {
    const added = pairs.map((p) => ({ ...FRESH, ...p, id: this.#nextId++ }));
    this.#set([...this.#jobs, ...added]);
    return added;
  }

  update(id: number, change: Partial<Job>): void {
    this.#set(this.#jobs.map((j) => (j.id === id ? { ...j, ...change } : j)));
  }

  remove(ids: ReadonlySet<number>): void {
    this.#set(this.#jobs.filter((j) => !ids.has(j.id)));
  }

  #set(jobs: readonly Job[]): void {
    this.#jobs = jobs;
    this.notify();
  }
}
