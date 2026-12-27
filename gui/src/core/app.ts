/** Polecenia okna: to, co robią przyciski, skróty, menu i upuszczone pliki. Bez wiedzy o tym, jak wyglądają. */
import type { Backend } from "./backend";
import { Controller } from "./controller";
import { isActive, type Job, type Pair } from "./job";
import { Modals } from "./modals";
import { Observable } from "./observable";
import { guessRoles } from "./pair-draft";
import { Selection } from "./selection";
import { Settings } from "./settings";
import { folderOf } from "./texts";

/** Otwarte okno pary: edycja istniejącej albo nowa, z plikami już wpisanymi. */
export interface PairForm {
  readonly job: Job | null;
  readonly source: string;
  readonly target: string;
}

export interface MenuItem {
  readonly text: string;
  readonly enabled: boolean;
  readonly run: () => void;
}

export class App extends Observable {
  readonly modals = new Modals();
  readonly settings: Settings;
  readonly controller: Controller;
  readonly selection: Selection;
  #form: PairForm | null = null;

  constructor(readonly backend: Backend) {
    super();
    this.settings = new Settings(backend.store);
    this.controller = new Controller(backend, this.settings, this.modals);
    this.selection = new Selection(() => this.controller.list.jobs);
    this.controller.queue.onStarted = (id) => this.selection.only(id);          // lista idzie za bieżącą parą
    this.controller.queue.onDrained = () => void backend.shell.attention();
    for (const part of [this.controller, this.selection, this.modals]) part.subscribe(() => this.notify());
  }

  async start(): Promise<void> {
    const { shell } = this.backend;
    shell.onClose(() => this.#mayClose());
    shell.onFocus(() => void this.controller.findFfmpeg());                     // mógł zostać właśnie zainstalowany
    await this.settings.load();
    this.notify();
    void this.controller.findFfmpeg();
  }

  // ------------------------------------------------------------ stan przycisków

  get running(): boolean {
    return this.controller.queue.running;
  }

  get canStart(): boolean {
    return this.controller.list.jobs.length > 0 && !!this.controller.ffmpeg && !this.running;
  }

  get canCancel(): boolean {
    return this.running && !this.controller.list.jobs.some((j) => j.state === "cancelling");
  }

  get canRemove(): boolean {
    return this.selection.selected.some((j) => !isActive(j));
  }

  // ------------------------------------------------------------ pary

  get form(): PairForm | null {
    return this.#form;
  }

  openForm(source = "", target = ""): void {
    this.#setForm({ job: null, source, target });
  }

  closeForm(): void {
    this.#setForm(null);
  }

  editCurrent(): void {
    const job = this.selection.current;
    if (!job || isActive(job)) return;
    if (this.controller.queue.isWaiting(job.id)) {
      this.modals.error("Ta para czeka w kolejce", "Edycja będzie możliwa po zakończeniu albo przerwaniu pracy.");
      return;
    }
    this.#setForm({ job, source: job.source, target: job.target });
  }

  submitForm(pair: Pair): void {
    const job = this.#form?.job;
    this.#setForm(null);
    if (job) {
      this.controller.edit(job.id, pair);
      return;
    }
    this.settings.lastDir = folderOf(pair.target);
    this.#select(this.controller.add(pair));
  }

  removeSelected(): void {
    const before = this.controller.list.jobs;
    this.controller.remove(this.selection.selected);
    this.selection.afterRemoval(before);
  }

  async chooseCsv(): Promise<void> {
    const path = await this.backend.files.pickFile("Lista par", this.settings.lastDir, "csv");
    if (!path) return;
    this.settings.lastDir = folderOf(path);
    this.#select(await this.controller.loadCsv(path));
  }

  /** Upuszczone pliki: listy CSV albo jedna para (rola każdego pliku jest zgadywana). */
  async openFiles(paths: readonly string[]): Promise<void> {
    const infos = await this.backend.files.info(paths);
    if (infos.some((i) => i.kind !== "file")) return;
    const isList = (p: string) => p.toLowerCase().endsWith(".csv");
    for (const p of paths.filter(isList)) this.#select(await this.controller.loadCsv(p));
    const media = paths.filter((p) => !isList(p));
    if (media.length === 1) {
      this.openForm(media[0]);
    } else if (media.length === 2) {
      this.openForm(...guessRoles([media[0]!, media[1]!], media.map((p) => infos[paths.indexOf(p)]!)));
    } else if (media.length) {
      this.modals.error("Upuść dwa pliki naraz", "Jeden ze źródłem dźwięku i jeden z obrazem. "
        + "Większą liczbę par wygodniej wczytać z pliku CSV.");
    }
  }

  /** Menu listy dla zaznaczonych par; puste, gdy nie ma czego zrobić. Null to kreska. */
  menu(): readonly (MenuItem | null)[] {
    const jobs = this.selection.selected.filter((j) => !isActive(j));
    if (!jobs.length) return [];
    const output = jobs.length === 1 ? jobs[0]!.result?.output : null;
    return [
      { text: "Uruchom zaznaczone", enabled: this.canStart, run: () => void this.controller.start({ only: jobs }) },
      { text: "Analizuj zaznaczone", enabled: this.canStart,
        run: () => void this.controller.start({ analyzeOnly: true, only: jobs }) },
      null,
      { text: "Edytuj…", enabled: jobs.length === 1, run: () => this.editCurrent() },
      { text: "Pokaż wynik w folderze", enabled: !!output, run: () => void this.reveal(output!) },
      { text: "Usuń z listy", enabled: true, run: () => this.removeSelected() },
    ];
  }

  // ------------------------------------------------------------ pliki

  async open(path: string): Promise<void> {
    await this.backend.files.open(path).catch((e) => this.modals.error("Nie mogę otworzyć pliku", String(e)));
  }

  async reveal(path: string): Promise<void> {
    await this.backend.files.reveal(path).catch((e) => this.modals.error("Nie mogę otworzyć folderu", String(e)));
  }

  async chooseFfmpeg(): Promise<void> {
    const path = await this.backend.files.pickFolder("Katalog z ffmpeg i ffprobe", "");
    if (!path) return;
    this.controller.setOptions({ ...this.controller.options, ffmpeg_dir: path });
    if (!(await this.controller.findFfmpeg())) {
      this.modals.error("W tym katalogu nie ma ffmpeg",
        `${path}\n\nWskaż katalog, w którym leżą oba programy: ffmpeg i ffprobe.`);
    }
  }

  // ------------------------------------------------------------ zamykanie

  #closing: "no" | "asking" | "yes" = "no";

  #mayClose(): boolean {
    if (!this.running || this.#closing === "yes") return true;
    if (this.#closing === "no") void this.#askToClose();
    return false;
  }

  async #askToClose(): Promise<void> {
    this.#closing = "asking";
    const stop = await this.modals.askStop();
    this.#closing = stop ? "yes" : "no";
    if (!stop) return;
    const { queue } = this.controller;
    if (!queue.running) {
      await this.backend.shell.close();
      return;
    }
    const forget = queue.subscribe(() => {              // okno zamknie się, gdy proces posprząta po sobie
      if (queue.running) return;
      forget();
      void this.backend.shell.close();
    });
    queue.cancel();
  }

  #setForm(form: PairForm | null): void {
    this.#form = form;
    this.notify();
  }

  #select(added: readonly Job[]): void {
    if (added[0]) this.selection.only(added[0].id);
  }
}
