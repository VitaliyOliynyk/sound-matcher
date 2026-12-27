<script lang="ts">
  /** Okno główne: lista par, szczegóły bieżącej pary i panel opcji. */
  import type { App } from "../core/app";
  import Banner from "./Banner.svelte";
  import Button from "./Button.svelte";
  import Details from "./Details.svelte";
  import { dispatchDrop, filedrop } from "./drop";
  import EmptyState from "./EmptyState.svelte";
  import Message from "./Message.svelte";
  import OptionsPanel from "./OptionsPanel.svelte";
  import PairDialog from "./PairDialog.svelte";
  import PairTable from "./PairTable.svelte";
  import { reactive } from "./reactive";
  import Splitter from "./Splitter.svelte";

  let { app }: { app: App } = $props();
  // okno żyje tak długo jak program, więc `app` się nie zmienia
  // svelte-ignore state_referenced_locally
  const read = reactive(app);
  // svelte-ignore state_referenced_locally
  const { controller, backend } = app;

  let shown = $derived.by(() => {
    const a = read();
    return {
      jobs: controller.list.jobs, current: a.selection.current, options: controller.options, ffmpeg: controller.ffmpeg,
      running: a.running, canStart: a.canStart, canCancel: a.canCancel, canRemove: a.canRemove,
      form: a.form, modal: a.modals.current, split: a.settings.split,
    };
  });
  let showOptions = $state(true);

  const droppable = filedrop((paths) => (void app.openFiles(paths), true));
  backend.shell.onDrop((drop) => void dispatchDrop(drop));

  /** Skróty programu; skróty przeglądarki (odświeżenie, druk, szukanie) nie mają tu sensu i zgubiłyby listę. */
  function onkeydown(event: KeyboardEvent): void {
    const key = event.key.toLowerCase();
    if (key === "f5" || key === "f7" || (event.ctrlKey && ["r", "p", "f", "g", "j", "u", "s"].includes(key))) {
      event.preventDefault();
    }
    if (!event.ctrlKey || event.altKey || shown.form || shown.modal) return;
    if (key === "n") app.openForm();
    else if (key === "o") void app.chooseCsv();
    else return;
    event.preventDefault();
  }

  function oncontextmenu(event: MouseEvent): void {
    const text = (event.target as Element).closest("input[type=text], .selectable");
    if (!text) event.preventDefault();                  // menu przeglądarki tylko tam, gdzie kopiuje się tekst
  }
</script>

<svelte:window {onkeydown} {oncontextmenu} />

<div class="window" {@attach droppable}>
  <header>
    <Button text="Dodaj parę" icon="add" onclick={() => app.openForm()} />
    <Button text="Wczytaj CSV" icon="list" onclick={() => app.chooseCsv()} />
    <Button text="Usuń" icon="trash" tip="Usuń zaznaczone pary z listy (Delete)" disabled={!shown.canRemove}
      onclick={() => app.removeSelected()} />
    <span class="space"></span>
    {#if shown.running}
      <Button text="Przerwij" icon="stop" disabled={!shown.canCancel} onclick={() => controller.cancel()} />
    {:else}
      <Button text="Tylko analiza" icon="search" tip="Pokaż dopasowanie bez zapisywania pliku" disabled={!shown.canStart}
        onclick={() => controller.start({ analyzeOnly: true })} />
      <Button text="Start" icon="play" role="primary" tip="Uruchom pary, które nie mają jeszcze wyniku"
        disabled={!shown.canStart} onclick={() => controller.start()} />
    {/if}
    <Button text="Pokaż albo ukryj opcje" icon="sliders" compact pressed={showOptions}
      onclick={() => (showOptions = !showOptions)} />
  </header>

  <main>
    {#if shown.ffmpeg === null}
      <Banner onchoose={() => app.chooseFfmpeg()} />
    {/if}
    {#if shown.jobs.length}
      <Splitter ratio={shown.split} onchange={(ratio) => (app.settings.split = ratio)}>
        {#snippet first()}<PairTable {app} />{/snippet}
        {#snippet second()}<Details {app} job={shown.current} silence={shown.options.fill_gaps === "silence"} />{/snippet}
      </Splitter>
    {:else}
      <EmptyState onadd={() => app.openForm()} oncsv={() => app.chooseCsv()} />
    {/if}
  </main>

  {#if showOptions}
    <OptionsPanel options={shown.options} ffmpeg={shown.ffmpeg} files={backend.files}
      onchange={(options) => controller.setOptions(options)} />
  {/if}

  {#if shown.form}
    {#key shown.form}<PairDialog {app} form={shown.form} />{/key}
  {/if}
  {#if shown.modal}
    {#key shown.modal}
      <Message modal={shown.modal} onanswer={(value) => app.modals.answer(value)} />
    {/key}
  {/if}
</div>

<style>
  .window { display: grid; grid-template: auto minmax(0, 1fr) / minmax(0, 1fr) auto; height: 100vh; }
  header {
    grid-column: 1 / -1;
    display: flex;
    align-items: center;
    gap: 8px;
    padding: 10px 12px 10px 16px;
    background: var(--surface);
    border-bottom: 1px solid var(--line);
  }
  .space { flex: 1; }
  main { display: flex; flex-direction: column; gap: 12px; min-width: 0; min-height: 0; padding: 14px; }
</style>
