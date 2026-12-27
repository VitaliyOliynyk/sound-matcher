<script lang="ts">
  /** Szczegóły bieżącej pary: liczby, oś czasu, tabela odcinków i dziennik. */
  import type { App } from "../core/app";
  import { isActive, type Job } from "../core/job";
  import { fileName, figures, whyNoTimeline } from "../core/texts";
  import { View } from "../core/timeline";
  import Button from "./Button.svelte";
  import Log from "./Log.svelte";
  import MiddleText from "./MiddleText.svelte";
  import Pieces from "./Pieces.svelte";
  import StageSteps from "./StageSteps.svelte";
  import Timeline from "./Timeline.svelte";

  /** `silence`: luki wypełnia cisza zamiast oryginalnego dźwięku. */
  let { app, job, silence }: { app: App; job: Job | null; silence: boolean } = $props();

  let analysis = $derived(job?.analysis ?? null);
  let output = $derived(job?.result?.output ?? null);
  let page = $derived(!job ? "empty" : isActive(job) && !analysis ? "steps" : !analysis || job.state === "failed" ? "why" : "result");
  /** Wartość początkowa, do której widok wraca z każdą nową analizą. */
  const startWith = <T,>(value: T, _forEach: unknown): T => value;
  let width = $state(0);
  let view = $derived(analysis && View.of(analysis, 640));
  let shown = $derived(view && width ? view.resized(width) : view);
  let selected = $derived(startWith(-1, analysis));
  let tab = $derived<"pieces" | "log">(analysis ? "pieces" : "log");
</script>

<section class="card">
  {#if job}
    <header>
      <h2 class="title"><MiddleText text={fileName(job.target)} /></h2>
      {#if output}
        <Button text="Odtwórz wynik" icon="play" role="quiet" onclick={() => app.open(output)} />
        <Button text="Pokaż w folderze" icon="folder" role="quiet" onclick={() => app.reveal(output)} />
      {/if}
    </header>

    <div class="chart" bind:clientWidth={width}>
      {#if page === "steps"}
        <StageSteps stage={job.stage} fraction={job.fraction} />
      {:else if page === "why"}
        <p class={["selectable", job.state === "failed" ? "error" : "hint"]}>{whyNoTimeline(job)}</p>
      {:else if analysis && shown}
        <div class="figures">
          {#each figures(job) as figure}
            <div><div class="caption">{figure.caption}</div><div class="value">{figure.value}</div></div>
          {/each}
          <span class="tools">
            <Button text="Oddal (−)" icon="minus" compact onclick={() => (view = shown!.zoom(1 / 1.5))} />
            <Button text="Przybliż (+)" icon="add" compact onclick={() => (view = shown!.zoom(1.5))} />
            <Button text="Pokaż całość (0)" icon="fit" compact onclick={() => (view = shown!.fit())} />
          </span>
        </div>
        <Timeline {analysis} drifts={job.verified?.drifts ?? []} {silence} view={shown} {selected}
          onview={(next) => (view = next)} onselect={(i) => (selected = i)} />
      {/if}
    </div>

    <div class="tabs" role="tablist">
      {#if analysis}
        <button type="button" role="tab" aria-selected={tab === "pieces"} onclick={() => (tab = "pieces")}>Odcinki</button>
      {/if}
      <button type="button" role="tab" aria-selected={tab === "log"} onclick={() => (tab = "log")}>Dziennik</button>
    </div>
    {#if tab === "pieces" && analysis}
      <Pieces pieces={analysis.pieces} {silence} {selected} onselect={(i) => (selected = i)} />
    {:else}
      {#key job.id}<Log lines={job.log} />{/key}
    {/if}
  {/if}
</section>

<style>
  section { display: flex; flex-direction: column; min-height: 0; min-width: 0; padding: 12px 14px 10px 18px; }
  header { display: flex; align-items: center; gap: 4px; min-height: 32px; }
  h2 { flex: 1; min-width: 0; margin: 0; }
  .chart { flex: none; display: grid; align-content: center; min-height: 212px; }
  p { margin: 0; max-height: 200px; overflow: auto; text-align: center; }
  .figures { display: flex; align-items: flex-end; gap: 26px; margin: 4px 0 6px; white-space: nowrap; }
  .tools { display: flex; gap: 4px; margin-left: auto; }
  .tabs { display: flex; gap: 20px; margin-top: 6px; border-bottom: 1px solid var(--line); }
  .tabs button { padding: 7px 2px 9px; color: var(--ink2); background: none; border: 0; border-bottom: 2px solid transparent; }
  .tabs button:hover { color: var(--ink); }
  .tabs [aria-selected="true"] { color: var(--ink); border-bottom-color: var(--accent); }
</style>
