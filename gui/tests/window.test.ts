/** Okno złożone z prawdziwych komponentów i atrapy systemu. */
import { fireEvent, render, screen, within } from "@testing-library/svelte";
import { tick } from "svelte";
import { beforeEach, expect, test, vi } from "vitest";
import type { FakeBackend } from "../src/backend/fake";
import type { App } from "../src/core/app";
import { DEFAULTS } from "../src/core/options";
import Window from "../src/ui/Window.svelte";
import { addMedia, pairs, startApp, until } from "./helpers";

let app: App;
let backend: FakeBackend;
let errors: string[];
window.addEventListener("error", (event) => errors.push(event.message));
beforeEach(async () => {
  errors = [];
  ({ app, backend } = await startApp());
  render(Window, { app });
});

const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>("button", { name });
const rows = () => within(screen.getByRole("grid", { name: "Lista par" })).getAllByRole("row").slice(1);
const panel = () => screen.getByRole("complementary", { name: "Opcje" });
const drop = (paths: string[], target: Element) => {
  document.elementFromPoint = () => target;
  backend.drop({ x: 1, y: 1, paths });
};

test("przyciski idą za stanem listy", async () => {
  expect([button("Start").disabled, button("Tylko analiza").disabled, button("Usuń").disabled]).toEqual([true, true, true]);
  app.selection.only(app.controller.add(...pairs("slow"))[0]!.id);
  await tick();
  expect([button("Start").disabled, button("Usuń").disabled]).toEqual([false, false]);
  await fireEvent.click(button("Start"));
  await until(() => app.running);
  await tick();
  expect(screen.queryByRole("button", { name: "Start" })).toBeNull();
  expect(button("Usuń").disabled).toBe(true);
  await fireEvent.click(button("Przerwij"));
  await until(() => !app.running);
  await tick();
  expect(button("Start").disabled).toBe(false);
  expect(rows()[0]!.textContent).toContain("Przerwane");
});

test("pusta lista podpowiada, od czego zacząć", async () => {
  const main = within(screen.getByRole("main"));
  await fireEvent.click(main.getByRole("button", { name: "Dodaj parę" }));
  expect(app.form).toEqual({ job: null, source: "", target: "" });
  app.closeForm();
  app.controller.add(...pairs("ok"));
  await tick();
  expect(main.queryByText("Dodaj pierwszą parę plików")).toBeNull();
});

test("szczegóły pokazują wynik i dziennik", async () => {
  app.controller.add(...pairs("weak"));
  await fireEvent.click(button("Start"));
  await until(() => app.controller.list.jobs[0]!.state === "done");
  await tick();
  expect(rows()[0]!.textContent).toContain("Do sprawdzenia");
  const pieces = screen.getByRole("grid", { name: "Odcinki" });
  expect(within(pieces).getAllByRole("row").length).toBe(7);
  await fireEvent.keyDown(screen.getByRole("application", { name: /Oś czasu/ }), { key: "ArrowRight" });
  expect(within(pieces).getAllByRole("row")[1]!.getAttribute("aria-selected")).toBe("true");
  await fireEvent.click(screen.getByRole("tab", { name: "Dziennik" }));
  const log = screen.getByLabelText("Dziennik", { selector: "pre" });
  expect(log.textContent).toBe("„start” zażółć\ndruga linia");
  await fireEvent.click(screen.getByRole("tab", { name: "Odcinki" }));
  await fireEvent.scroll(log);                                    // spóźnione zdarzenie po zniknięciu dziennika
  expect(errors).toEqual([]);
  await fireEvent.click(button("Odtwórz wynik"));
  expect(backend.opened).toEqual(["open /f/out/obraz 0.mkv"]);
});

test("opcje są zapamiętywane", async () => {
  const field = (name: string) => within(panel()).getByLabelText(name);
  await fireEvent.change(field("Kodek, gdy trzeba kodować"), { target: { value: "ac3" } });
  await fireEvent.change(field("Bitrate"), { target: { value: "448k" } });
  await fireEvent.click(field("Zmierz synchronizację wyniku"));
  await fireEvent.change(field("Tolerancja długości"), { target: { value: "1,25 s" } });
  await fireEvent.keyDown(field("Największa zmiana przesunięcia"), { key: "ArrowUp" });
  await fireEvent.input(field("Język"), { target: { value: " pol " } });
  expect(backend.saved).toMatchObject({
    options: { codec: "ac3", bitrate: "448k", verify: false, tolerance: 1.3, max_shift: 310, lang: "pol" } });
  await fireEvent.change(field("Kodek, gdy trzeba kodować"), { target: { value: "flac" } });
  expect(app.controller.options.bitrate).toBeNull();             // FLAC nie ma bitrate'u
  expect((field("Bitrate") as HTMLSelectElement).disabled).toBe(true);
  await fireEvent.change(field("Tolerancja długości"), { target: { value: "bzdura" } });
  expect((field("Tolerancja długości") as HTMLInputElement).value).toBe("1,3 s");
  await fireEvent.click(button("Przywróć domyślne"));
  expect(app.controller.options).toEqual(DEFAULTS);
});

test("panel pokazuje, którego ffmpeg używa program", async () => {
  const used = () => panel().querySelector(".used")!.textContent;
  expect(used()).toContain("/auto/bin");
  await fireEvent.input(within(panel()).getByLabelText("Katalog z ffmpeg"), { target: { value: "/pusty" } });
  await until(() => used()!.includes("Tu go nie ma. Używany: /auto/bin"));
  await fireEvent.input(within(panel()).getByLabelText("Katalog z ffmpeg"), { target: { value: "/auto/bin/" } });
  await until(() => used() === "");
  backend.ffmpeg = null;
  await app.controller.findFfmpeg();
  await tick();
  expect(used()).toContain("Nie znaleziono");
});

test("bez ffmpeg nie da się zacząć, a pasek pozwala go wskazać", async () => {
  app.controller.add(...pairs("ok"));
  backend.ffmpeg = null;
  await app.controller.findFfmpeg();
  await tick();
  expect(button("Start").disabled).toBe(true);
  backend.ffmpeg = "/mój/ffmpeg";
  backend.picks.push("/mój/ffmpeg");
  await fireEvent.click(button("Wskaż katalog ffmpeg"));
  await until(() => app.controller.ffmpeg === "/mój/ffmpeg");
  await tick();
  expect(screen.queryByText(/Nie znaleziono programów/)).toBeNull();
  expect(button("Start").disabled).toBe(false);
});

test("okno pary: odczyt plików, wybór ścieżki i zapis", async () => {
  addMedia(backend, "/f/a.mp4", "/f/b.mkv");
  await fireEvent.keyDown(window, { key: "n", ctrlKey: true });
  const dialog = screen.getByRole("dialog", { name: "Nowa para" });
  const add = within(dialog).getByRole<HTMLButtonElement>("button", { name: "Dodaj parę" });
  expect(add.disabled).toBe(true);
  drop(["/f/a.mp4"], within(dialog).getByLabelText("Źródło dźwięku"));
  await until(() => dialog.textContent!.includes("ścieżki audio: 2"));
  await fireEvent.input(within(dialog).getByLabelText("Plik z obrazem"), { target: { value: '"/f/b.mkv"' } });
  await until(() => !add.disabled);
  await fireEvent.change(within(dialog).getByLabelText("Wzorzec"), { target: { value: "1" } });
  await fireEvent.input(within(dialog).getByLabelText("Nazwa wyniku"), { target: { value: " film " } });
  await fireEvent.submit(dialog.querySelector("form")!);
  expect(app.controller.list.jobs[0]).toMatchObject(
    { source: "/f/a.mp4", target: "/f/b.mkv", srcTrack: 0, refTrack: 1, name: "film" });
  await until(() => screen.queryByRole("dialog") === null);
});

test("pole ścieżki znosi zamknięcie okna pary w trakcie pisania", async () => {
  app.openForm("/f/a.mp4");
  await tick();
  screen.getByLabelText("Źródło dźwięku").focus();
  app.closeForm();
  await tick();
  await new Promise(requestAnimationFrame);
  expect(errors).toEqual([]);
});

test("okno pary otwarte ponownie nie pamięta poprzednich plików", async () => {
  app.openForm("/f/a.mp4", "/f/b.mkv");
  await tick();
  expect(screen.getByLabelText<HTMLInputElement>("Źródło dźwięku").value).toBe("/f/a.mp4");
  app.openForm();
  await tick();
  expect(screen.getByLabelText<HTMLInputElement>("Źródło dźwięku").value).toBe("");
});

test("pliki upuszczone na okno otwierają parę, a na pole tylko je wypełniają", async () => {
  addMedia(backend, "/f/a.mkv", "/f/b.mkv");
  drop(["/f/a.mkv", "/f/b.mkv"], document.querySelector("main")!);
  await until(() => app.form !== null);
  app.closeForm();
  await tick();
  backend.files.info = async (paths) => paths.map((canonical) => ({ kind: "folder", size: 0, canonical }));
  drop(["/wyniki"], within(panel()).getByLabelText("Katalog wynikowy"));
  await until(() => app.controller.options.out_dir === "/wyniki");
  expect(app.form).toBeNull();
});

test("klawiatura na liście i menu", async () => {
  app.controller.add(...pairs("ok", "ok"));
  await tick();
  const grid = screen.getByRole("grid", { name: "Lista par" });
  await fireEvent.mouseDown(rows()[0]!, { button: 0 });
  await fireEvent.keyDown(grid, { key: "ArrowDown" });
  expect(rows().map((r) => r.getAttribute("aria-selected"))).toEqual(["false", "true"]);
  await fireEvent.contextMenu(rows()[0]!, { button: 2 });
  expect(rows()[0]!.getAttribute("aria-selected")).toBe("true");
  await fireEvent.click(screen.getByRole("menuitem", { name: "Usuń z listy" }));
  expect(rows().length).toBe(1);
  await fireEvent.keyDown(grid, { key: "Enter" });
  expect(screen.getByRole("dialog", { name: "Edycja pary" })).toBeTruthy();
});

test("pytanie w oknie: Esc to bezpieczna odpowiedź", async () => {
  app.controller.add(...pairs("ok"));
  backend.outputs.add("/f/out/obraz 0.mkv");
  await fireEvent.click(button("Start"));
  await until(() => app.modals.current !== null);
  await tick();
  const dialog = screen.getByRole("dialog");
  expect(dialog.textContent).toContain("/f/out/obraz 0.mkv");
  dialog.dispatchEvent(new Event("cancel", { cancelable: true }));
  await vi.waitFor(() => expect(screen.queryByRole("dialog")).toBeNull());
  expect(app.running).toBe(false);
});

test("skróty przeglądarki nie gubią listy", async () => {
  for (const [key, ctrlKey] of [["F5", false], ["r", true], ["p", true], ["f", true]] as const) {
    expect(await fireEvent.keyDown(window, { key, ctrlKey })).toBe(false);      // false = zdarzenie zatrzymane
  }
  expect(await fireEvent.keyDown(window, { key: "c", ctrlKey: true })).toBe(true);
});
