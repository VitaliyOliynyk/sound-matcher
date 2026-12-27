/** Geometria osi czasu: górny tor to obraz, dolny to źródło dźwięku, a wstęga łączy odpowiadające sobie fragmenty. */
import type { Analysis, Piece } from "./events";
import { clock } from "./texts";

export const LEFT = 62;                 // miejsce na nazwy torów
export const RIGHT = 16;
export const TOP = 24;                  // pas znaczników nad obrazem
export const LANE = 24;
export const LINK = 40;
export const AXIS = 28;
export const SOURCE_TOP = TOP + LANE + LINK;
export const HEIGHT = SOURCE_TOP + LANE + AXIS;
const STEPS = [0.1, 0.2, 0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200];
const MIN_VIEW = 2;                     // najmniejszy widoczny zakres [s]
const TICK_WIDTH = 78;                  // najmniejszy odstęp podpisów [px]

export interface Rect {
  readonly x: number;
  readonly y: number;
  readonly width: number;
  readonly height: number;
}

export interface Tick {
  readonly x: number;
  readonly text: string;
}

/** Widoczny zakres czasu na pasku o danej szerokości. Niezmienny: każda zmiana daje nowy widok. */
export class View {
  private constructor(
    readonly total: number,
    readonly width: number,
    readonly from: number,
    readonly to: number,
  ) {}

  static of(analysis: Analysis, width: number): View {
    const total = Math.max(analysis.target_duration, analysis.source_duration, MIN_VIEW);
    return new View(total, width, 0, total);
  }

  get #plot(): number {
    return Math.max(1, this.width - LEFT - RIGHT);
  }

  get span(): number {
    return this.to - this.from;
  }

  /** Czas odpowiadający jednemu pikselowi. */
  get perPixel(): number {
    return this.span / this.#plot;
  }

  x(time: number): number {
    return LEFT + (time - this.from) / this.perPixel;
  }

  time(x: number): number {
    return this.from + (x - LEFT) * this.perPixel;
  }

  resized(width: number): View {
    return new View(this.total, width, this.from, this.to);
  }

  fit(): View {
    return this.at(0, this.total);
  }

  /** factor > 1 przybliża; `center` [s] zostaje w tym samym miejscu ekranu. */
  zoom(factor: number, center = (this.from + this.to) / 2): View {
    const span = Math.min(this.total, Math.max(MIN_VIEW, this.span / factor));
    return this.at(center - ((center - this.from) / this.span) * span, span);
  }

  /** Przesuwa o ułamek widocznego zakresu. */
  pan(fraction: number): View {
    return this.at(this.from + fraction * this.span, this.span);
  }

  focus(piece: Piece): View {
    const span = Math.min(this.total, Math.max(MIN_VIEW, (piece.t1 - piece.t0) * 1.6));
    return this.at((piece.t0 + piece.t1 - span) / 2, span);
  }

  at(from: number, span: number): View {
    const start = Math.min(Math.max(0, from), this.total - span);
    return new View(this.total, this.width, start, start + span);
  }

  ticks(): readonly Tick[] {
    const step = STEPS.find((s) => s / this.perPixel >= TICK_WIDTH) ?? STEPS.at(-1)!;
    const ticks: Tick[] = [];
    for (let k = Math.floor(this.from / step); k <= Math.floor(this.to / step); k++) {
      const x = this.x(k * step);
      if (x >= LEFT - 1 && x <= this.width - RIGHT + 1) ticks.push({ x, text: clock(k * step, step < 1) });
    }
    return ticks;
  }

  /** Prostokąt na torze; 2 px przerwy między sąsiadami, a krótkie fragmenty zawsze widoczne. */
  bar(t0: number, t1: number, y: number): Rect {
    const x = this.x(t0);
    return { x, y, width: Math.max(2, this.x(t1) - x - 2), height: LANE };
  }

  /** Narożniki wstęgi łączącej fragment obrazu z fragmentem źródła. */
  link(p: Piece): readonly (readonly [number, number])[] {
    const upper = this.bar(p.t0, p.t1, TOP);
    const lower = this.bar(p.source_t0, p.source_t1, SOURCE_TOP);
    const y0 = TOP + LANE + 2;
    const y1 = SOURCE_TOP - 2;
    return [[upper.x, y0], [upper.x + upper.width, y0], [lower.x + lower.width, y1], [lower.x, y1]];
  }

  /** Numer odcinka pod wskaźnikiem albo -1. */
  pieceAt(pieces: readonly Piece[], x: number, y: number): number {
    if (x < LEFT || x > this.width - RIGHT) return -1;
    const t = this.time(x);
    const find = (test: (p: Piece) => boolean) => pieces.findIndex(test);
    if (y <= TOP + LANE + 1) {
      const slack = 3 * this.perPixel;                  // wąską lukę łatwiej trafić
      const gap = find((p) => p.kind === "gap" && p.t0 - slack <= t && t <= p.t1 + slack);
      return gap >= 0 ? gap : find((p) => p.t0 <= t && t <= p.t1);
    }
    if (y < SOURCE_TOP) return find((p) => p.kind === "src" && contains(this.link(p), x, y));
    if (y <= SOURCE_TOP + LANE) return find((p) => p.kind === "src" && p.source_t0 <= t && t <= p.source_t1);
    return -1;
  }
}

/** Czy punkt leży w czworokącie o poziomych bokach (górnym i dolnym). */
function contains(corners: readonly (readonly [number, number])[], x: number, y: number): boolean {
  const [a, b, c, d] = corners as [Point, Point, Point, Point];
  const k = (y - a[1]) / (d[1] - a[1]);
  return k >= 0 && k <= 1 && x >= a[0] + k * (d[0] - a[0]) && x <= b[0] + k * (c[0] - b[0]);
}

type Point = readonly [number, number];
