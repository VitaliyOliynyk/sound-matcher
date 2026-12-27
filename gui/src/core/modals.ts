/** Pytania i komunikaty w oknie. Pokazywane po kolei; odpowiedź przychodzi jako Promise. */
import type { Dialogs, OverwriteAnswer } from "./controller";
import { Observable } from "./observable";

export interface Choice<T> {
  readonly text: string;
  readonly value: T;
  readonly role?: "primary" | "danger";
}

export interface Modal {
  readonly icon: "warning" | "question";
  readonly title: string;
  readonly text: string;
  readonly choices: readonly Choice<unknown>[];
  /** Klawisz Esc i pierwszy fokus: zawsze bezpieczna odpowiedź. */
  readonly safe: unknown;
}

const LISTED = 8;

export class Modals extends Observable implements Dialogs {
  #waiting: readonly { modal: Modal; resolve: (value: unknown) => void }[] = [];

  get current(): Modal | null {
    return this.#waiting[0]?.modal ?? null;
  }

  answer(value: unknown): void {
    const [first, ...rest] = this.#waiting;
    this.#waiting = rest;
    this.notify();
    first?.resolve(value);
  }

  ask<T>(modal: Modal & { readonly choices: readonly Choice<T>[]; readonly safe: T }): Promise<T> {
    return new Promise((resolve) => {
      this.#waiting = [...this.#waiting, { modal, resolve: resolve as (value: unknown) => void }];
      this.notify();
    });
  }

  // ------------------------------------------------------------ Dialogs

  error(title: string, text: string): void {
    void this.ask({ icon: "warning", title, text, choices: [{ text: "OK", value: null, role: "primary" }], safe: null });
  }

  askOverwrite(existing: readonly string[], total: number): Promise<OverwriteAnswer> {
    const more = existing.length - LISTED;
    const one = total === 1;
    return this.ask<OverwriteAnswer>({
      icon: "question",
      title: one ? "Wynik już istnieje" : `Gotowe wyniki: ${existing.length} z ${total}`,
      text: existing.slice(0, LISTED).join("\n") + (more > 0 ? `\n… i ${more} innych` : ""),
      choices: [
        { text: "Nadpisz", value: "overwrite", role: "danger" },
        ...(one ? [] : [{ text: "Pomiń gotowe", value: "skip", role: "primary" } as const]),
        { text: "Anuluj", value: null },
      ],
      safe: one ? null : "skip",
    });
  }

  askStop(): Promise<boolean> {
    return this.ask({
      icon: "question",
      title: "Przerwać pracę i zamknąć?",
      text: "Niedokończony plik zostanie usunięty.",
      choices: [
        { text: "Przerwij i zamknij", value: true, role: "danger" },
        { text: "Pracuj dalej", value: false, role: "primary" },
      ],
      safe: false,
    });
  }
}
