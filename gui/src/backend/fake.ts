/**
 * Atrapa systemu: testy i podgląd w przeglądarce (`npm run dev`). Zadania mówią protokołem konsoli, a przebieg
 * wybiera początek nazwy pliku źródłowego: ok, weak, fail, crash, slow; każda inna nazwa działa jak ok.
 */
import type {
  Backend, Core, DropTarget, FileFilter, Files, MediaInfo, PathInfo, PlannedTask, Processes, ProcessListener, Shell,
  Store,
} from "../core/backend";
import type { Analysis, JobEvent, Piece } from "../core/events";
import type { Pair } from "../core/job";
import type { Options } from "../core/options";
import { defaultName, fileName, folderOf } from "../core/texts";

const src = (t0: number, t1: number, s0: number, confidence: number): Piece =>
  ({ kind: "src", t0, t1, source_t0: s0, source_t1: s0 + t1 - t0, offset: s0 - t0, confidence });
const gap = (t0: number, t1: number): Piece =>
  ({ kind: "gap", t0, t1, source_t0: 0, source_t1: 0, offset: 0, confidence: 0 });

export function analysis(confidence = 0.9): Analysis {
  return {
    speed: 1, ref_track: 0, reliable_ratio: 0.94, source_duration: 254, target_duration: 242,
    pieces: [gap(0, 4), src(4, 74.5, 0, 0.49), src(74.5, 128, 76.5, 0.48), gap(128, 133),
      src(133, 201.5, 130, confidence), src(201.5, 242, 199, 0.51)],
  };
}

export const MEDIA: MediaInfo = {
  duration: 255, size: 2.8e6, video: "hevc", hdr: "HDR10 (PQ)",
  audio: [{ index: 0, codec: "aac", layout: "stereo", language: "pol", title: "" },
    { index: 1, codec: "ac3", layout: "5.1", language: "eng", title: "Kino" }],
};

export class FakeBackend implements Backend {
  ffmpeg: string | null = "/auto/bin";
  /** Pliki, które „są na dysku”; ścieżki spoza mapy nie istnieją. */
  readonly media = new Map<string, MediaInfo>();
  readonly lists = new Map<string, { source: string; target: string }[]>();
  readonly outputs = new Set<string>();
  readonly planned: { pairs: readonly Pair[]; options: Options }[] = [];
  readonly removed: string[] = [];
  readonly opened: string[] = [];
  readonly picks: (string | null)[] = [];
  saved: unknown = null;
  closed = false;
  alerts = 0;

  /** pause: ile milisekund mija między kolejnymi zdarzeniami zadania. */
  constructor(private readonly pause = 0) {}

  readonly core: Core = {
    ffmpegFolder: async (dir) => (dir && dir === this.ffmpeg ? dir : this.ffmpeg),
    probe: async (path) => {
      const info = this.media.get(path);
      if (!info?.audio) throw new Error("To nie jest plik, który umie odczytać ffmpeg.");
      return info;
    },
    readCsv: async (path) => {
      const rows = this.lists.get(path);
      if (!rows) throw new Error(`Nie mogę odczytać ${path}`);
      return rows;
    },
    plan: async (pairs, options) => {
      this.planned.push({ pairs, options });
      return pairs.map((p) => this.#task(p, options));
    },
  };

  #task(p: Pair, options: Options): PlannedTask {
    const output = `${options.out_dir ?? `${folderOf(p.target)}/out`}/${p.name ?? defaultName(p.target)}`;
    const args = [fileName(p.source), output, options.overwrite ? "overwrite" : "", options.analyze_only ? "analyze" : ""];
    return { output, part: output.replace(/\.mkv$/, ".part.mkv"), args,
      exists: !options.analyze_only && this.outputs.has(output) };
  }

  readonly processes: Processes = {
    start: (args, listener) => this.#run(args, listener),
    removePart: async (path) => void this.removed.push(path),
  };

  #run(args: readonly string[], listener: ProcessListener): () => void {
    const [source = "", output = "", overwrite, analyze] = args;
    const scenario = source.split(/[-. ]/)[0]!;
    let stop = () => {};
    const stopped = new Promise<"stop">((resolve) => (stop = () => resolve("stop")));
    const say = (event: JobEvent) => listener.line(JSON.stringify(event));
    const rest = () => new Promise((resolve) => setTimeout(resolve, this.pause));

    const work = async (): Promise<number> => {
      await rest();
      say({ event: "hello", protocol: 1, version: "atrapa" });
      say({ event: "log", text: "„start” zażółć\ndruga linia" });
      for (const stage of ["probe", "decode_source", "decode_target", "scan"] as const) {
        for (const fraction of [null, 0.25, 0.5]) {
          say({ event: "progress", stage, fraction });
          if (this.pause) await rest();
        }
      }
      if (scenario === "crash") return 7;
      if (scenario === "fail") {
        say({ event: "failed", message: "Brak dopasowania\nszczegóły" });
        return 1;
      }
      if (scenario === "slow" && (await stopped)) {
        say({ event: "cancelled" });
        return 130;
      }
      say({ event: "analysis", ...analysis(scenario === "weak" ? 0.1 : 0.9) });
      if (analyze) {
        say({ event: "finished", mode: "analysis", output: null });
        return 0;
      }
      say({ event: "progress", stage: "mux", fraction: 1 });
      const drifts = scenario === "weak" ? [{ t0: 210, t1: 228, ms: 55 }] : [];
      say({ event: "verified", median_ms: 0.1, p95_ms: 1.2, drifts });
      say({ event: "finished", mode: "encode", output: overwrite ? `${output}|1` : output });
      return 0;
    };
    void work().then((code) => listener.exit({ code, stderr: code === 7 ? "coś się wysypało" : "" }));
    return stop;
  }

  readonly files: Files = {
    info: async (paths) => paths.map((path): PathInfo => {
      const size = this.media.get(path)?.size;
      const kind = size !== undefined || this.lists.has(path) ? "file" : "missing";
      return { kind, size: size ?? 0, canonical: path };
    }),
    pickFile: async (_title: string, _start: string, _filter: FileFilter) => this.picks.shift() ?? null,
    pickFolder: async () => this.picks.shift() ?? null,
    open: async (path) => void this.opened.push(`open ${path}`),
    reveal: async (path) => void this.opened.push(`reveal ${path}`),
  };

  readonly store: Store = {
    load: async () => this.saved,
    save: async (value) => void (this.saved = structuredClone(value)),
  };

  #mayClose = () => true;
  drop: (drop: DropTarget) => void = () => {};
  focus: () => void = () => {};

  /** Kliknięcie krzyżyka okna. */
  clickClose(): void {
    if (this.#mayClose()) this.closed = true;
  }

  readonly shell: Shell = {
    show: async () => {},
    close: async () => void (this.closed = true),
    attention: async () => void this.alerts++,
    onClose: (handler) => (this.#mayClose = handler),
    onDrop: (handler) => (this.drop = handler),
    onFocus: (handler) => (this.focus = handler),
  };
}
