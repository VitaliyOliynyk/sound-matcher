/** Obserwator: obiekt powiadamia o zmianie, a słuchacz sam odczytuje, co go interesuje. */
export class Observable {
  readonly #listeners = new Set<() => void>();

  /** Zwraca funkcję, która wypisuje słuchacza. */
  subscribe(listener: () => void): () => void {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  }

  protected notify(): void {
    for (const listener of [...this.#listeners]) listener();
  }
}
