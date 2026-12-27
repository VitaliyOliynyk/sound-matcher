/** Polecenia okna, zaznaczenie i zamykanie. */
import { beforeEach, expect, test } from "vitest";
import type { FakeBackend } from "../src/backend/fake";
import { MEDIA } from "../src/backend/fake";
import type { App } from "../src/core/app";
import { pair } from "../src/core/job";
import { FileDraft, cleanPath, guessRoles, problem } from "../src/core/pair-draft";
import { addMedia, pairs, startApp, until } from "./helpers";

let app: App;
let backend: FakeBackend;
beforeEach(async () => ({ app, backend } = await startApp()));

const ids = () => app.selection.selected.map((j) => j.id);

test("pary czekającej w kolejce nie można edytować", async () => {
  app.controller.add(...pairs("slow", "ok"));
  await app.controller.start();
  app.selection.only(app.controller.list.jobs[1]!.id);
  app.editCurrent();
  expect(app.form).toBeNull();
  expect(app.modals.current?.title).toContain("kolejce");
  app.modals.answer(null);
  app.controller.cancel();
  await until(() => !app.running);
  app.editCurrent();
  expect(app.form?.job).toBe(app.controller.list.jobs[1]);
});

test("edycja czyści stary wynik i zostawia parę na miejscu", async () => {
  app.submitForm(pair("/f/ok-0.mp4", "/f/a.mkv"));
  await app.controller.start();
  await until(() => !app.running);
  app.editCurrent();
  app.submitForm(pair("/f/ok-0.mp4", "/f/b.mkv", { name: "nowa" }));
  const [job] = app.controller.list.jobs;
  expect(app.controller.list.jobs.length).toBe(1);
  expect([job!.state, job!.result, job!.name]).toEqual(["waiting", null, "nowa"]);
  expect(app.settings.lastDir).toBe("/f");
});

test("usuwanie przenosi zaznaczenie na sąsiednią parę", () => {
  const [a, b, c] = app.controller.add(...pairs("ok", "ok", "ok"));
  app.selection.only(b!.id);
  app.removeSelected();
  expect(app.selection.current?.id).toBe(c!.id);
  app.removeSelected();
  expect(app.selection.current?.id).toBe(a!.id);
  app.removeSelected();
  expect(app.selection.current).toBeNull();
  expect(app.canRemove).toBe(false);
});

test("zaznaczanie z Ctrl, Shift i strzałkami", () => {
  const [a, b, c, d] = app.controller.add(...pairs("a", "b", "c", "d")).map((j) => j.id) as [number, number, number, number];
  const s = app.selection;
  s.only(b);
  s.extendTo(d);
  expect(ids()).toEqual([b, c, d]);
  s.extendTo(a);                                                 // zakres liczy się od zwykłego kliknięcia
  expect(ids()).toEqual([a, b]);
  s.toggle(d);
  expect(ids()).toEqual([a, b, d]);
  s.toggle(a);
  expect(ids()).toEqual([b, d]);
  s.only(c);
  s.move(-1);
  expect(ids()).toEqual([b]);
  s.move(1, true);
  expect(ids()).toEqual([b, c]);
  s.move(100);
  expect([ids(), s.current?.id]).toEqual([[d], d]);
  s.all();
  expect(ids().length).toBe(4);
});

test("menu zależy od zaznaczenia", async () => {
  expect(app.menu()).toEqual([]);
  app.controller.add(...pairs("ok", "ok"));
  app.selection.all();
  const enabled = () => Object.fromEntries(app.menu().filter((i) => i !== null).map((i) => [i.text, i.enabled]));
  expect(enabled()).toMatchObject({ "Uruchom zaznaczone": true, "Edytuj…": false, "Pokaż wynik w folderze": false });
  app.selection.only(app.controller.list.jobs[1]!.id);
  app.menu()[0]!.run();
  await until(() => app.controller.list.jobs[1]!.state === "done");
  expect(app.controller.list.jobs[0]!.state).toBe("waiting");
  app.menu().find((i) => i?.text === "Pokaż wynik w folderze")!.run();
  expect(backend.opened).toEqual(["reveal /f/out/obraz 1.mkv"]);
});

// ---------------------------------------------------------------- upuszczone pliki

test("dwa upuszczone pliki: większy jest obrazem", async () => {
  addMedia(backend, "/f/mały.mkv", "/f/duży.mkv");
  await app.openFiles(["/f/duży.mkv", "/f/mały.mkv"]);
  expect(app.form).toMatchObject({ job: null, source: "/f/mały.mkv", target: "/f/duży.mkv" });
  const infos = await backend.files.info(["/f/mały.mkv", "/f/duży.mkv"]);
  expect(guessRoles(["/f/mały.mkv", "/f/duży.mkv"], infos)).toEqual(["/f/mały.mkv", "/f/duży.mkv"]);
});

test("jeden plik, lista CSV, za dużo plików i nieistniejące", async () => {
  addMedia(backend, "/f/a.mkv", "/f/b.mkv", "/f/c.mkv");
  backend.lists.set("/f/L.CSV", [{ source: "/f/a.mp4", target: "/f/b.mkv" }]);
  await app.openFiles(["/f/L.CSV"]);
  expect(app.controller.list.jobs.length).toBe(1);
  expect(app.selection.current).toBe(app.controller.list.jobs[0]);
  await app.openFiles(["/f/a.mkv"]);
  expect(app.form).toMatchObject({ source: "/f/a.mkv", target: "" });
  app.closeForm();
  await app.openFiles(["/f/a.mkv", "/f/b.mkv", "/f/c.mkv"]);
  expect(app.form).toBeNull();
  expect(app.modals.current?.title).toBe("Upuść dwa pliki naraz");
  app.modals.answer(null);
  await app.openFiles(["/f/nie ma.mkv"]);
  expect(app.form).toBeNull();
});

test("wybór listy CSV zapamiętuje katalog", async () => {
  backend.lists.set("/listy/moja.csv", [{ source: "/f/a.mp4", target: "/f/b.mkv" }]);
  backend.picks.push("/listy/moja.csv");
  await app.chooseCsv();
  expect(app.controller.list.jobs.length).toBe(1);
  expect(backend.saved).toMatchObject({ lastDir: "/listy" });
});

// ---------------------------------------------------------------- ffmpeg

test("wskazany katalog bez ffmpeg daje komunikat", async () => {
  backend.ffmpeg = null;
  backend.picks.push("/pusty");
  await app.chooseFfmpeg();
  expect(app.controller.options.ffmpeg_dir).toBe("/pusty");
  expect(app.modals.current?.title).toBe("W tym katalogu nie ma ffmpeg");
});

test("spóźniona odpowiedź o ffmpeg nie nadpisuje nowszej", async () => {
  const answers: ((folder: string) => void)[] = [];
  backend.core.ffmpegFolder = () => new Promise((resolve) => answers.push(resolve));
  app.controller.setOptions({ ...app.controller.options, ffmpeg_dir: "/a" });
  app.controller.setOptions({ ...app.controller.options, ffmpeg_dir: "/ab" });
  answers[1]!("/nowy");
  answers[0]!("/stary");
  await until(() => app.controller.ffmpeg === "/nowy");
});

test("ffmpeg zainstalowany w trakcie pracy okna jest zauważany po powrocie do niego", async () => {
  backend.ffmpeg = null;
  await app.controller.findFfmpeg();
  app.controller.add(...pairs("ok"));
  expect(app.canStart).toBe(false);
  backend.ffmpeg = "/nowy/bin";
  backend.focus();
  await until(() => app.canStart);
});

// ---------------------------------------------------------------- zamykanie

test("bezczynne okno zamyka się od razu", () => {
  backend.clickClose();
  expect(backend.closed).toBe(true);
});

test.each([[false, false], [true, true]])("zamykanie w trakcie pracy: przerwać? %s", async (stop, closed) => {
  app.controller.add(...pairs("slow"));
  await app.controller.start();
  backend.clickClose();
  backend.clickClose();                                          // drugie kliknięcie nie mnoży pytań
  expect(app.modals.current?.title).toBe("Przerwać pracę i zamknąć?");
  app.modals.answer(stop);
  expect(app.modals.current).toBeNull();
  if (closed) {
    await until(() => backend.closed);
    expect(app.running).toBe(false);
    return;
  }
  await Promise.resolve();
  expect([backend.closed, app.running]).toEqual([false, true]);
  app.controller.cancel();
  await until(() => !app.running);
});

// ---------------------------------------------------------------- okno pary

const draft = (first = true) => new FileDraft(backend, () => null, first);

test("okno pary odczytuje pliki i pamięta ścieżkę", async () => {
  addMedia(backend, "/f/a.mp4", "/f/b.mkv");
  const source = draft();
  const target = draft(false);
  expect(problem(source, target)).toBe("");
  await source.set("/f/a.mp4");
  await target.set("/f/b.mkv", 1);
  expect([source.track, target.track, problem(source, target)]).toEqual([0, 1, null]);
  await target.set("/f/b.mkv", 9);                               // takiej ścieżki w pliku nie ma
  expect(target.track).toBeNull();
});

test("powody, dla których pary nie można zapisać", async () => {
  addMedia(backend, "/f/a.mp4", "/f/b.mkv");
  backend.media.set("/f/nieme.mkv", { ...MEDIA, audio: [] });
  backend.media.set("/f/sam dźwięk.mka", { ...MEDIA, video: null });
  backend.media.set("/f/tekst.mkv", { size: 5 } as never);
  const reason = async (s: string, t: string) => {
    const [source, target] = [draft(), draft(false)];
    await Promise.all([source.set(s), target.set(t)]);
    return problem(source, target);
  };
  expect(await reason("/f/a.mp4", "/f/a.mp4")).toContain("ten sam plik");
  expect(await reason("/f/nieme.mkv", "/f/b.mkv")).toContain("nie ma ścieżek audio");
  expect(await reason("/f/a.mp4", "/f/sam dźwięk.mka")).toContain("nie zawiera wideo");
  expect(await reason("/f/nie ma.mp4", "/f/b.mkv")).toBe("Nie ma takiego pliku.");
  expect(await reason("/f/a.mp4", "/f/tekst.mkv")).toContain("umie odczytać ffmpeg");
});

test("nowszy wybór unieważnia trwający odczyt", async () => {
  addMedia(backend, "/f/a.mp4", "/f/b.mkv");
  const file = draft();
  const old = file.set("/f/a.mp4");
  await file.set("/f/b.mkv");
  await old;
  expect([file.path, file.info?.size]).toEqual(["/f/b.mkv", MEDIA.size * 2]);
});

test("ścieżka skopiowana z Eksploratora", () => {
  expect(cleanPath(' "C:\\Film ą\\a.mkv" ')).toBe("C:\\Film ą\\a.mkv");
});
