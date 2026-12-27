import { vi } from "vitest";
import { FakeBackend, MEDIA } from "../src/backend/fake";
import { App } from "../src/core/app";
import { pair, type Pair } from "../src/core/job";

export async function startApp(backend = new FakeBackend()): Promise<{ app: App; backend: FakeBackend }> {
  const app = new App(backend);
  await app.start();
  await vi.waitFor(() => expectTrue(app.controller.ffmpeg !== undefined));
  return { app, backend };
}

/** Pary, których przebieg wybiera początek nazwy pliku źródłowego (patrz `FakeBackend`). */
export function pairs(...scenarios: string[]): Pair[] {
  return scenarios.map((s, i) => pair(`/f/${s}-${i}.mp4`, `/f/obraz ${i}.mkv`));
}

export function addMedia(backend: FakeBackend, ...paths: string[]): void {
  paths.forEach((path, i) => backend.media.set(path, { ...MEDIA, size: MEDIA.size * (i + 1) }));
}

export function expectTrue(value: boolean): void {
  if (!value) throw new Error("jeszcze nie");
}

export function until(test: () => boolean): Promise<void> {
  return vi.waitFor(() => expectTrue(test()));
}

export async function run(app: App, options: { analyzeOnly?: boolean } = {}): Promise<void> {
  await app.controller.start(options);
  await until(() => !app.running);
}
