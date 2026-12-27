<script lang="ts">
  /** Okno pary: dwa pliki, wybór ścieżek i nazwa wyniku. */
  import type { App, PairForm } from "../core/app";
  import { FileDraft, problem } from "../core/pair-draft";
  import { defaultName } from "../core/texts";
  import Button from "./Button.svelte";
  import FileCard from "./FileCard.svelte";
  import { modal } from "./modal";
  import { reactive } from "./reactive";

  let { app, form }: { app: App; form: PairForm } = $props();
  const ffmpegDir = () => app.controller.options.ffmpeg_dir;
  // jedno okno to jedna para: `form` nie zmienia się, dopóki okno jest otwarte
  // svelte-ignore state_referenced_locally
  const { backend } = app;
  const cancellable = modal(() => app.closeForm());
  const source = new FileDraft(backend, ffmpegDir, true);
  const target = new FileDraft(backend, ffmpegDir, false);
  const readSource = reactive(source);
  const readTarget = reactive(target);
  // svelte-ignore state_referenced_locally
  let name = $state(form.job?.name ?? "");
  // svelte-ignore state_referenced_locally
  void source.set(form.source, form.job?.srcTrack ?? null);
  // svelte-ignore state_referenced_locally
  void target.set(form.target, form.job?.refTrack ?? null);

  let reason = $derived(problem(readSource(), readTarget()));

  function submit(event: SubmitEvent): void {
    event.preventDefault();
    if (reason !== null) return;
    app.submitForm({ source: source.path, target: target.path, srcTrack: source.track ?? 0, refTrack: target.track,
      name: name.trim() || null });
  }

  function swap(): void {
    const [a, b] = [source.path, target.path];
    void source.set(b);
    void target.set(a);
  }
</script>

<dialog {@attach cancellable} aria-label={form.job ? "Edycja pary" : "Nowa para"}>
  <form onsubmit={submit}>
    <FileCard draft={source} files={backend.files} startDir={app.settings.lastDir} icon="sound" title="Źródło dźwięku"
      hint="plik, z którego bierzemy ścieżkę" example="Na przykład polska wersja filmu w 720p" trackTitle="Ścieżka" />
    <div class="swap"><Button text="Zamień pliki miejscami" icon="swap" compact onclick={swap} /></div>
    <FileCard draft={target} files={backend.files} startDir={app.settings.lastDir} icon="film" title="Plik z obrazem"
      hint="do niego dopasujemy dźwięk" example="Na przykład wydanie 2160p bez polskiej ścieżki" trackTitle="Wzorzec"
      anyTrack="Automatycznie, najlepiej pasująca" />
    <label class="name"><span class="hint">Nazwa wyniku</span>
      <input class="control" type="text" spellcheck="false" bind:value={name} placeholder={defaultName(readTarget().path)} />
    </label>
    <footer>
      <span class="error" role="status">{reason ?? ""}</span>
      <Button text="Anuluj" onclick={() => app.closeForm()} />
      <Button text={form.job ? "Zapisz" : "Dodaj parę"} role="primary" submit disabled={reason !== null} />
    </footer>
  </form>
</dialog>

<style>
  dialog { width: min(660px, calc(100vw - 40px)); }
  .swap { display: flex; justify-content: center; padding: 6px 0; }
  .name { display: flex; align-items: center; gap: 10px; margin-top: 16px; white-space: nowrap; }
  footer { display: flex; align-items: center; gap: 8px; margin-top: 18px; }
  footer .error { flex: 1; }
</style>
