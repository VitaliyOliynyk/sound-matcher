/** Ustawienia zapamiętywane między uruchomieniami. */
import type { Store } from "./backend";
import { DEFAULTS, fromSaved, toSaved, type Options } from "./options";

interface Saved {
  options?: unknown;
  lastDir?: unknown;
  split?: unknown;
}

export class Settings {
  #options: Options = DEFAULTS;
  #lastDir = "";
  #split: number | null = null;
  #changed = false;
  #saving = false;

  constructor(private readonly store: Store) {}

  async load(): Promise<void> {
    const saved = (await this.store.load().catch(() => null)) as Saved | null;
    this.#options = fromSaved(saved?.options);
    if (typeof saved?.lastDir === "string") this.#lastDir = saved.lastDir;
    if (typeof saved?.split === "number" && saved.split > 0 && saved.split < 1) this.#split = saved.split;
  }

  get options(): Options {
    return this.#options;
  }

  set options(options: Options) {
    this.#options = options;
    void this.#save();
  }

  /** Katalog, od którego zaczyna się wybór następnego pliku. */
  get lastDir(): string {
    return this.#lastDir;
  }

  set lastDir(path: string) {
    this.#lastDir = path;
    void this.#save();
  }

  /** Jaka część wysokości przypada liście par; null = układ domyślny. */
  get split(): number | null {
    return this.#split;
  }

  set split(value: number | null) {
    this.#split = value;
    void this.#save();
  }

  /** Jeden zapis naraz, zawsze najnowszego stanu: starszy nie może skończyć się po nowszym. */
  async #save(): Promise<void> {
    this.#changed = true;
    if (this.#saving) return;
    this.#saving = true;
    while (this.#changed) {
      this.#changed = false;
      await this.store.save(this.#saved()).catch(() => {});     // brak zapisu nie może przerwać pracy
    }
    this.#saving = false;
  }

  #saved(): Saved {
    const saved: Saved = { options: toSaved(this.#options), lastDir: this.#lastDir };
    if (this.#split !== null) saved.split = this.#split;
    return saved;
  }
}
