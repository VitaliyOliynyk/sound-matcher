/** Łączy listę par, kolejkę i ustawienia. O decyzje pyta przez `Dialogs`, więc nie zna widoku. */
import type { Backend, PlannedTask } from "./backend";
import { FRESH, isActive, jobsToRun, type Job, type Pair } from "./job";
import { JobList } from "./job-list";
import { Observable } from "./observable";
import type { Options } from "./options";
import { JobQueue } from "./queue";
import type { Settings } from "./settings";
import { errorText } from "./texts";

/** Odpowiedź na pytanie o istniejące wyniki; null = nie uruchamiaj. */
export type OverwriteAnswer = "overwrite" | "skip" | null;

export interface Dialogs {
  error(title: string, text: string): void;
  askOverwrite(existing: readonly string[], total: number): Promise<OverwriteAnswer>;
}

/** `undefined`: jeszcze nie wiadomo, `null`: nie ma ffmpeg. */
export type FfmpegFolder = string | null | undefined;

export class Controller extends Observable {
  readonly list = new JobList();
  readonly queue: JobQueue;

  #ffmpeg: FfmpegFolder;
  #question = 0;
  #starting = false;

  constructor(
    private readonly backend: Pick<Backend, "core" | "processes">,
    readonly settings: Settings,
    private readonly dialogs: Dialogs,
  ) {
    super();
    this.queue = new JobQueue(this.list, backend.processes);
    this.list.subscribe(() => this.notify());
    this.queue.subscribe(() => this.notify());
  }

  // ------------------------------------------------------------ opcje i ffmpeg

  get options(): Options {
    return this.settings.options;
  }

  setOptions(options: Options): void {
    const other = options.ffmpeg_dir !== this.options.ffmpeg_dir;
    this.settings.options = options;
    this.notify();
    if (other) void this.findFfmpeg();
  }

  /** Katalog, z którego program weźmie ffmpeg (nie zawsze ten z opcji). */
  get ffmpeg(): FfmpegFolder {
    return this.#ffmpeg;
  }

  async findFfmpeg(): Promise<FfmpegFolder> {
    const question = ++this.#question;
    let folder: string | null = null;
    try {
      folder = await this.backend.core.ffmpegFolder(this.options.ffmpeg_dir);
    } catch (e) {
      if (question === this.#question) this.dialogs.error("Program konsolowy nie odpowiada", errorText(e));
    }
    if (question === this.#question && folder !== this.#ffmpeg) {     // starsza odpowiedź już się nie liczy
      this.#ffmpeg = folder;
      this.notify();
    }
    return this.#ffmpeg;
  }

  // ------------------------------------------------------------ lista

  add(...pairs: Pair[]): readonly Job[] {
    return this.list.add(pairs);
  }

  /** Zmienia ustawienia pary; stary wynik przestaje do niej pasować. */
  edit(id: number, pair: Pair): void {
    this.list.update(id, { ...FRESH, ...pair });
  }

  async loadCsv(path: string): Promise<readonly Job[]> {
    try {
      const rows = await this.backend.core.readCsv(path);
      return this.add(...rows.map((r) => ({ ...r, srcTrack: 0, refTrack: null, name: null })));
    } catch (e) {
      this.dialogs.error("Nie mogę wczytać listy", errorText(e));
      return [];
    }
  }

  remove(jobs: readonly Job[]): void {
    const ids = new Set(jobs.filter((j) => !isActive(j)).map((j) => j.id));
    this.queue.discard(ids);
    this.list.remove(ids);
  }

  // ------------------------------------------------------------ przebieg

  /** Uruchamia pary bez wyniku albo dokładnie te z `only`. */
  async start({ analyzeOnly = false, only = [] as readonly Job[] } = {}): Promise<void> {
    if (this.queue.running || this.#starting) return;
    this.#starting = true;
    try {
      const jobs = only.length ? only : jobsToRun(this.list.jobs, analyzeOnly);
      await this.#start(jobs, { ...this.options, analyze_only: analyzeOnly });
    } finally {
      this.#starting = false;
    }
  }

  cancel(): void {
    this.queue.cancel();
  }

  async #start(jobs: readonly Job[], options: Options): Promise<void> {
    let plan = await this.#plan(jobs, options);
    const existing = plan?.filter((t) => t.exists) ?? [];
    let answer: OverwriteAnswer = "overwrite";
    if (existing.length) {
      answer = await this.dialogs.askOverwrite(existing.map((t) => t.output), jobs.length);
      if (!answer) return;
      plan = await this.#plan(jobs, { ...options, overwrite: answer === "overwrite" });    // stan z chwili odpowiedzi
    }
    const tasks = (plan ?? []).map((task, i) => ({ ...task, id: jobs[i]!.id }))
      .filter((t) => this.list.get(t.id));
    const skipped = answer === "skip" ? tasks.filter((t) => t.exists) : [];
    for (const { id } of skipped) {
      if (this.list.get(id)?.state !== "done") this.list.update(id, { ...FRESH, state: "skipped" });
    }
    this.queue.start(tasks.filter((t) => !skipped.includes(t)));
  }

  async #plan(jobs: readonly Job[], options: Options): Promise<readonly PlannedTask[] | null> {
    try {
      return await this.backend.core.plan(jobs, options);
    } catch (e) {
      this.dialogs.error("Nie mogę uruchomić zadań", errorText(e));
      return null;
    }
  }
}
