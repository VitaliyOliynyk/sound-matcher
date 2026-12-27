/** Kolejka, kontroler i proces zadania. */
import { beforeEach, expect, test } from "vitest";
import type { FakeBackend } from "../src/backend/fake";
import type { App } from "../src/core/app";
import { isSuspicious } from "../src/core/job";
import { DEFAULTS, fromSaved, toSaved } from "../src/core/options";
import { pairs, run, startApp, until } from "./helpers";

let app: App;
let backend: FakeBackend;
beforeEach(async () => ({ app, backend } = await startApp()));

const states = () => app.controller.list.jobs.map((j) => j.state);
const jobs = () => app.controller.list.jobs;

// ---------------------------------------------------------------- ustawienia

test("opcje przeżywają zapis bez ustawień pojedynczego przebiegu", () => {
  const options = { ...DEFAULTS, out_dir: "/x/ą", codec: "flac", verify: false, max_shift: 90, ffmpeg_dir: "/ff" };
  const saved = JSON.parse(JSON.stringify(toSaved({ ...options, overwrite: true, analyze_only: true, name: "x" })));
  expect(Object.keys(saved).sort()).toEqual(["codec", "ffmpeg_dir", "max_shift", "out_dir", "verify"]);
  expect(fromSaved(saved)).toEqual(options);
});

test.each([null, "zepsute", [], { codec: "nieznany", obce: 1 }, { tolerance: "dużo", lang: 5 }])(
  "uszkodzone ustawienia %j dają domyślne", (saved) => expect(fromSaved(saved)).toEqual(DEFAULTS));

// ---------------------------------------------------------------- przebieg

test("lista idzie po kolei i przeżywa błędy", async () => {
  app.controller.add(...pairs("ok", "fail", "crash", "weak"));
  const order: number[] = [];
  const { onStarted } = app.controller.queue;
  app.controller.queue.onStarted = (id) => (order.push(id), onStarted(id));
  await run(app);
  const [ok, fail, crash, weak] = jobs() as [any, any, any, any];
  expect(order).toEqual(jobs().map((j) => j.id));
  expect(states()).toEqual(["done", "failed", "failed", "done"]);
  expect(ok.log).toEqual(["„start” zażółć", "druga linia"]);
  expect(ok.verified.p95_ms).toBe(1.2);
  expect(isSuspicious(ok)).toBe(false);
  expect(fail.message).toMatch(/^Brak dopasowania/);
  expect(crash.message).toMatch(/kod 7[^]*coś się wysypało/);
  expect(isSuspicious(weak)).toBe(true);
  expect(backend.alerts).toBe(1);
  expect(app.selection.current).toBe(weak);                      // lista szła za bieżącą parą
});

test("Start uruchamia tylko pary bez wyniku", async () => {
  app.controller.add(...pairs("ok", "fail"));
  await run(app);
  const first = jobs()[0]!.result;
  await run(app);
  expect(jobs()[0]!.result).toBe(first);
});

test("gdy wszystko gotowe, Start powtarza całą listę", async () => {
  app.controller.add(...pairs("ok"));
  await run(app);
  const first = jobs()[0]!.result;
  await run(app);
  expect(jobs()[0]!.result).not.toBe(first);
});

test("Start po samej analizie zapisuje plik", async () => {
  app.controller.add(...pairs("ok"));
  await run(app, { analyzeOnly: true });
  expect(jobs()[0]!.result?.mode).toBe("analysis");
  await run(app);
  expect(jobs()[0]!.result?.mode).toBe("encode");
});

test("przerwanie kończy bieżącą parę, a reszta czeka dalej", async () => {
  app.controller.add(...pairs("slow", "ok"));
  await app.controller.start();
  await until(() => jobs()[0]!.stage === "scan" && jobs()[0]!.fraction === 0.5);
  app.controller.cancel();
  expect(states()[0]).toBe("cancelling");
  expect(app.canCancel).toBe(false);
  await until(() => !app.running);
  expect(states()).toEqual(["cancelled", "waiting"]);
  expect(backend.removed).toEqual(["/f/out/obraz 0.part.mkv"]);
  expect(backend.alerts).toBe(0);
});

test("usunięta para nie uruchomi się z kolejki", async () => {
  app.controller.add(...pairs("slow", "ok", "ok"));
  await app.controller.start();
  const [first, second, third] = jobs() as [any, any, any];
  expect(app.controller.queue.isWaiting(second.id)).toBe(true);
  expect(app.controller.queue.isWaiting(first.id)).toBe(false);
  app.controller.remove([app.controller.list.get(first.id)!, second]);       // trwająca para zostaje
  expect(jobs().map((j) => j.id)).toEqual([first.id, third.id]);
  expect(app.controller.queue.isWaiting(second.id)).toBe(false);
  expect(app.controller.queue.isWaiting(third.id)).toBe(true);
  app.controller.cancel();
  await until(() => !app.running);
});

test("brak programu konsolowego jest zgłaszany przy każdej parze", async () => {
  backend.processes.start = (_args, listener) => {
    listener.exit({ code: null, stderr: "", error: "Nie mogę uruchomić sound-matcher" });    // jeszcze w trakcie startu
    return () => {};
  };
  app.controller.add(...pairs("ok", "ok"));
  await run(app);
  expect(states()).toEqual(["failed", "failed"]);
  expect(jobs()[0]!.message).toContain("Nie mogę uruchomić");
});

test("linie spoza protokołu trafiają do opisu błędu", async () => {
  backend.processes.start = (_args, listener) => {
    listener.line("Traceback: brak pamięci");
    listener.exit({ code: 3, stderr: "" });
    return () => {};
  };
  app.controller.add(...pairs("ok"));
  await run(app);
  expect(jobs()[0]!.message).toMatch(/kod 3[^]*brak pamięci/);
});

// ---------------------------------------------------------------- istniejące wyniki

const answer = async (value: unknown) => {
  await until(() => app.modals.current !== null);
  const { text } = app.modals.current!;
  app.modals.answer(value);
  return text;
};

test.each([
  [null, ["waiting", "waiting"], 0], ["skip", ["skipped", "done"], 1], ["overwrite", ["done", "done"], 2],
])("istniejący wynik, odpowiedź %s", async (value, expected, ran) => {
  app.controller.add(...pairs("ok", "ok"));
  backend.outputs.add("/f/out/obraz 0.mkv");
  const started = app.controller.start();
  expect(await answer(value)).toBe("/f/out/obraz 0.mkv");
  await started;
  await until(() => !app.running);
  expect(states()).toEqual(expected);
  const outputs = jobs().map((j) => j.result?.output ?? "").filter(Boolean);
  expect(outputs.length).toBe(ran);
  expect(outputs.every((o) => o.endsWith("|1"))).toBe(value === "overwrite" || value === null);
});

test("pominięcie zachowuje wynik z tej sesji", async () => {
  app.controller.add(...pairs("ok"));
  await run(app);
  backend.outputs.add("/f/out/obraz 0.mkv");
  const started = app.controller.start();
  await answer("skip");
  await started;
  expect(states()).toEqual(["done"]);
});

test("sama analiza nie pyta o wyniki", async () => {
  app.controller.add(...pairs("ok"));
  backend.outputs.add("/f/out/obraz 0.mkv");
  await run(app, { analyzeOnly: true });
  expect(states()).toEqual(["done"]);
});

test("błąd planu zatrzymuje start i trafia do użytkownika", async () => {
  backend.core.plan = async () => Promise.reject(new Error("• a.mp4 i b.mp4 → obraz 0.mkv"));
  app.controller.add(...pairs("ok"));
  await app.controller.start();
  expect(app.running).toBe(false);
  expect(app.modals.current?.text).toContain("obraz 0.mkv");
});

test("podwójne kliknięcie Start uruchamia listę raz", async () => {
  app.controller.add(...pairs("ok"));
  await Promise.all([app.controller.start(), app.controller.start()]);
  await until(() => !app.running);
  expect(backend.planned.length).toBe(1);
});

test("lista CSV", async () => {
  backend.lists.set("/f/dobra.csv", [{ source: "/f/a.mp4", target: "/f/b.mkv" }]);
  expect((await app.controller.loadCsv("/f/dobra.csv")).length).toBe(1);
  expect((await app.controller.loadCsv("/f/zła.csv")).length).toBe(0);
  expect(jobs().map((j) => [j.source, j.target])).toEqual([["/f/a.mp4", "/f/b.mkv"]]);
  expect(app.modals.current?.text).toContain("zła.csv");
});
