/** Formaty liczb i geometria osi czasu. */
import { describe, expect, test } from "vitest";
import type { Analysis, Piece } from "../src/core/events";
import * as texts from "../src/core/texts";
import { LANE, LINK, TOP, View } from "../src/core/timeline";

test.each([[0, "0:00"], [59.6, "1:00"], [75, "1:15"], [3725, "1:02:05"]])("zegar %s", (value, expected) => {
  expect(texts.clock(value)).toBe(expected);
});

test("liczby po polsku", () => {
  expect(texts.clock(1.25, true)).toBe("0:01,3");
  expect([texts.number(-1.5), texts.number(2, 3, true), texts.number(0.04, 0, true)]).toEqual(["−1,5", "+2,000", "+0"]);
  expect([texts.exactTime(3661.5), texts.exactTime(-0.25), texts.exactTime(59.9996)]).toEqual(
    ["01:01:01.500", "-00:00:00.250", "00:01:00.000"]);
  expect([1, 2, 5, 12, 22, 25, 112].map((n) => texts.plural(n, "para", "pary", "par"))).toEqual(
    ["1 para", "2 pary", "5 par", "12 par", "22 pary", "25 par", "112 par"]);
});

test("nazwy i katalogi w obu systemach", () => {
  expect(texts.fileName("C:\\a\\Film. Część.mkv")).toBe("Film. Część.mkv");
  expect(texts.defaultName("/a/Film. Część.2160p.mp4")).toBe("Film. Część.2160p.mkv");
  expect(texts.defaultName("/a/.ukryty")).toBe(".ukryty.mkv");
  expect([texts.folderOf("C:\\a\\b.mkv"), texts.folderOf("/b.mkv"), texts.folderOf("b.mkv")]).toEqual(["C:\\a", "/", ""]);
});

describe("oś czasu", () => {
  const piece = (kind: "src" | "gap", t0: number, t1: number, s0 = 0, confidence = 0.8): Piece =>
    ({ kind, t0, t1, source_t0: s0, source_t1: kind === "src" ? s0 + t1 - t0 : 0, offset: s0 - t0, confidence });
  const data: Analysis = {
    speed: 1, ref_track: 0, reliable_ratio: 0.9, source_duration: 100, target_duration: 100,
    pieces: [piece("src", 0, 40, 5), piece("gap", 40, 50), piece("src", 50, 100, 45, 0.1)],
  };
  const view = View.of(data, 800);
  const at = (time: number, y: number) => view.pieceAt(data.pieces, view.x(time), y);

  test("znajduje odcinki pod wskaźnikiem", () => {
    const picture = TOP + LANE / 2;
    const sound = TOP + LANE + LINK + LANE / 2;
    expect([at(20, picture), at(45, picture), at(80, picture)]).toEqual([0, 1, 2]);
    expect([at(2, sound), at(20, sound), at(60, sound), at(98, sound)]).toEqual([-1, 0, 2, -1]);    // brzegi nieużyte
    expect([at(20, TOP + LANE + LINK / 2), at(48, TOP + LANE + LINK / 2)]).toEqual([0, 2]);          // skośna wstęga
    expect([view.pieceAt(data.pieces, 5, picture), at(20, 500)]).toEqual([-1, -1]);
  });

  test("przybliżanie trzyma punkt pod kursorem i zna granice", () => {
    let v = view;
    for (let i = 0; i < 4; i++) v = v.zoom(1.25, v.time(view.x(30)));
    expect(v.span).toBeLessThan(50);
    expect(v.x(30)).toBeCloseTo(view.x(30), 6);
    const all = v.zoom(1e-6);
    expect([all.from, all.to]).toEqual([0, 100]);
    expect(v.zoom(1e9).span).toBeCloseTo(2);
    expect(v.pan(-99).from).toBe(0);
    expect(v.pan(99).to).toBeCloseTo(100);
    const focus = v.focus(data.pieces[1]!);
    expect([focus.from, focus.to]).toEqual([37, 53]);
  });

  test("podpisy osi nie nachodzą na siebie", () => {
    for (const factor of [1, 7, 40]) {
      const ticks = view.zoom(factor).ticks();
      expect(ticks.length).toBeGreaterThan(2);
      const gapsBetween = ticks.slice(1).map((t, i) => t.x - ticks[i]!.x);
      expect(Math.min(...gapsBetween)).toBeGreaterThanOrEqual(78);
    }
    expect(view.ticks()[0]!.text).toBe("0:00");
  });

  test("opisuje odcinek w dymku", () => {
    expect(texts.describePiece(data.pieces[2]!, false)).toContain("niska, sprawdź ręcznie");
    expect(texts.describePiece(data.pieces[1]!, true)).toContain("Brak w źródle: cisza");
  });
});
