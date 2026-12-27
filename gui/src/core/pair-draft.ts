/** Zasady okna pary: odczyt wybranych plików, ich role i powód, dla którego pary nie można zapisać. */
import type { Core, Files, MediaInfo, PathInfo } from "./backend";
import { Observable } from "./observable";
import { errorText } from "./texts";

/** Plik wybrany w oknie pary: co w nim jest i która ścieżka audio jest wybrana. */
export class FileDraft extends Observable {
  path = "";
  info: MediaInfo | null = null;
  error = "";
  reading = false;
  track: number | null = null;
  canonical = "";
  #question = 0;

  constructor(
    private readonly backend: { readonly files: Files; readonly core: Core },
    private readonly ffmpegDir: () => string | null,
    /** Bez wyboru „automatycznie” zawsze jest jakaś ścieżka. */
    private readonly firstTrackByDefault: boolean,
  ) {
    super();
  }

  setTrack(track: number | null): void {
    this.track = track;
    this.notify();
  }

  /** Wczytuje plik; nowsze wywołanie unieważnia poprzednie. */
  async set(path: string, track: number | null = null): Promise<void> {
    const question = ++this.#question;
    Object.assign(this, { path, track, info: null, error: "", canonical: "", reading: path !== "" });
    this.notify();
    if (!path) return;
    const answer = await this.#read(path);
    if (question !== this.#question) return;
    Object.assign(this, answer, { reading: false });
    const known = this.info?.audio.some((t) => t.index === track);
    this.track = known ? track : this.firstTrackByDefault ? (this.info?.audio[0]?.index ?? null) : null;
    this.notify();
  }

  async #read(path: string): Promise<{ info?: MediaInfo; error?: string; canonical?: string }> {
    try {
      const [file] = await this.backend.files.info([path]);
      if (file?.kind !== "file") return { error: "Nie ma takiego pliku." };
      return { info: await this.backend.core.probe(path, this.ffmpegDir()), canonical: file.canonical };
    } catch (e) {
      return { error: errorText(e) };
    }
  }
}

/** Powód do pokazania; "" gdy trzeba jeszcze coś uzupełnić; null, gdy parę można zapisać. */
export function problem(source: FileDraft, target: FileDraft): string | null {
  if (source.error || target.error) return source.error || target.error;
  if (!source.info || !target.info) return "";
  if (source.canonical === target.canonical) return "Oba pola wskazują ten sam plik.";
  if (!source.info.audio.length) return "Źródło nie ma ścieżek audio.";
  if (!target.info.video) return "Plik z obrazem nie zawiera wideo.";
  return null;
}

/** [źródło dźwięku, plik z obrazem]: większy plik to zwykle lepszy obraz. */
export function guessRoles(paths: readonly [string, string], infos: readonly PathInfo[]): readonly [string, string] {
  const [a, b] = paths;
  return (infos[0]?.size ?? 0) <= (infos[1]?.size ?? 0) ? [a, b] : [b, a];
}

/** Tekst z pola ścieżki; Eksplorator kopiuje ścieżki w cudzysłowie. */
export function cleanPath(text: string): string {
  return text.trim().replace(/^"+|"+$/g, "");
}
