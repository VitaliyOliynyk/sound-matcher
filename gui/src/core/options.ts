/**
 * Opcje konsoli i jej stałe. `console.json` to odpowiedź konsoli na pytanie `hello`, zapisana przy budowaniu,
 * żeby okno pojawiało się od razu; zgodność pilnuje test `tests/test_service.py`.
 */
import constants from "./console.json";

export interface Options {
  source: string | null;
  target: string | null;
  out_dir: string | null;
  name: string | null;
  force: boolean;
  analyze_only: boolean;
  tolerance: number;
  src_track: number;
  ref_track: number | null;
  fill_gaps: string;
  reencode: boolean;
  codec: string;
  bitrate: string | null;
  keep_sub_defaults: boolean;
  lang: string | null;
  title: string | null;
  max_shift: number;
  verify: boolean;
  overwrite: boolean;
  ffmpeg_dir: string | null;
}

export const DEFAULTS: Readonly<Options> = constants.defaults;
export const CODECS: readonly string[] = constants.codecs;
/** Rozszerzenia plików wideo i audio, bez kropki. */
export const MEDIA: readonly string[] = constants.media;
export const LOW_CONFIDENCE = constants.low_confidence;
export const REVIEW_MS = constants.review_ms;

/** Ustawienia pary albo pojedynczego przebiegu, a nie całej listy. */
const NOT_SHARED = new Set<string>([
  "source", "target", "name", "src_track", "ref_track", "analyze_only", "overwrite",
]);
const SHARED = Object.keys(DEFAULTS).filter((key) => !NOT_SHARED.has(key)) as (keyof Options)[];

/** Do zapisania: tylko to, co różni się od domyślnych. */
export function toSaved(options: Options): Partial<Options> {
  return Object.fromEntries(SHARED.filter((k) => options[k] !== DEFAULTS[k]).map((k) => [k, options[k]]));
}

/** Zapisane opcje; pola nieznane, uszkodzone i nieistniejące kodeki są pomijane. */
export function fromSaved(saved: unknown): Options {
  const values = (typeof saved === "object" && saved !== null ? saved : {}) as Record<string, unknown>;
  const known = SHARED.filter((k) => k in values && sameKind(values[k], DEFAULTS[k]));
  const options = { ...DEFAULTS, ...Object.fromEntries(known.map((k) => [k, values[k]])) };
  return CODECS.includes(options.codec) ? options : { ...options, codec: DEFAULTS.codec };
}

/** Pola bez wartości domyślnej to teksty. */
function sameKind(value: unknown, fallback: unknown): boolean {
  return fallback === null ? value === null || typeof value === "string" : typeof value === typeof fallback;
}
