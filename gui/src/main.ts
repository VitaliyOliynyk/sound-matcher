/** Złożenie okna: prawdziwy system w programie, atrapa w przeglądarce. */
import { mount } from "svelte";
import type { Backend } from "./core/backend";
import { App } from "./core/app";
import Window from "./ui/Window.svelte";
import "./ui/style.css";

async function connect(): Promise<Backend> {
  if (import.meta.env.DEV) return (await import("./backend/demo")).demoBackend();
  return (await import("./backend/tauri")).tauriBackend();
}

const app = new App(await connect());
await app.start();
if (import.meta.env.DEV) Object.assign(window, { app });      // podgląd stanów z konsoli przeglądarki
mount(Window, { target: document.body, props: { app } });
await app.backend.shell.show();
