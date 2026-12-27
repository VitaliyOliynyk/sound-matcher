<script lang="ts">
  /** Lista par: dwie linie na parę, stan z paskiem postępu, skrót wyniku. */
  import type { App, MenuItem } from "../core/app";
  import { isActive, isSuspicious, type Job, type JobState } from "../core/job";
  import { fileName, result, status, summary } from "../core/texts";
  import Icon from "./Icon.svelte";
  import type { IconName } from "./icons";
  import Menu from "./Menu.svelte";
  import MiddleText from "./MiddleText.svelte";
  import { reactive } from "./reactive";

  const ICONS: Partial<Record<JobState, readonly [IconName, string]>> = {
    waiting: ["clock", "ink3"], done: ["check", "good"], skipped: ["skip", "ink3"],
    failed: ["error", "critical"], cancelled: ["stop", "ink3"],
  };
  const PAGE = 5;

  let { app }: { app: App } = $props();
  // svelte-ignore state_referenced_locally
  const read = reactive(app);
  // svelte-ignore state_referenced_locally
  const { selection } = app;

  let rows = $derived(read().controller.list.jobs.map((job) => ({
    job, icon: icon(job), result: result(job), selected: selection.has(job.id), current: selection.current?.id === job.id })));
  let current = $derived(rows.find((r) => r.current)?.job.id);
  let menu = $state<{ x: number; y: number; items: readonly (MenuItem | null)[] } | null>(null);
  let grid: HTMLElement;

  $effect(() => {
    if (current !== undefined) document.getElementById(`para-${current}`)?.scrollIntoView({ block: "nearest" });
  });

  function icon(job: Job): readonly [IconName, string] {
    return isSuspicious(job) ? ["warning", "warning"] : (ICONS[job.state] ?? ["clock", "ink3"]);
  }

  function select(event: MouseEvent, id: number): void {
    if (event.shiftKey) selection.extendTo(id);
    else if (event.ctrlKey) selection.toggle(id);
    else selection.only(id);
  }

  function onkeydown(event: KeyboardEvent): void {
    const step = { ArrowUp: -1, ArrowDown: 1, PageUp: -PAGE, PageDown: PAGE, Home: -Infinity, End: Infinity }[event.key];
    if (step) selection.move(step, event.shiftKey);
    else if (event.key === "Delete") app.removeSelected();
    else if (event.key === "Enter") app.editCurrent();
    else if (event.ctrlKey && event.key.toLowerCase() === "a") selection.all();
    else return;
    event.preventDefault();
  }

  function openMenu(event: MouseEvent, job?: Job): void {
    event.preventDefault();
    event.stopPropagation();
    if (job && !selection.has(job.id)) selection.only(job.id);
    const row = document.getElementById(`para-${current}`)?.getBoundingClientRect();
    const fromKeyboard = event.button !== 2 && row;     // klawisz menu nie ma położenia wskaźnika
    const items = app.menu();
    if (items.length) menu = { x: fromKeyboard ? row.x + 40 : event.clientX, y: fromKeyboard ? row.bottom - 8 : event.clientY, items };
  }
</script>

<section class="card">
  <div class="table" role="grid" tabindex="0" aria-label="Lista par" aria-multiselectable="true" bind:this={grid}
    aria-activedescendant={current === undefined ? undefined : `para-${current}`} {onkeydown} oncontextmenu={(e) => openMenu(e)}>
    <div class="row head caption" role="row">
      <span role="columnheader">Para</span><span role="columnheader">Stan</span><span role="columnheader">Wynik</span>
    </div>
    {#each rows as { job, icon: [name, tone], result: [first, second], selected, current } (job.id)}
      <!-- svelte-ignore a11y_click_events_have_key_events, a11y_interactive_supports_focus: klawiaturę obsługuje cała lista -->
      <div class={["row", { selected }]} id="para-{job.id}" role="row" aria-selected={selected} aria-current={current}
        onmousedown={(e) => e.button === 0 && select(e, job.id)} ondblclick={() => app.editCurrent()}
        oncontextmenu={(e) => openMenu(e, job)}>
        <div class="pair" role="gridcell" title={`Dźwięk: ${job.source}\nObraz: ${job.target}`}>
          <Icon name="sound" size={16} tone="ink3" /><MiddleText text={fileName(job.source)} />
          <Icon name="film" size={16} tone="ink3" /><span class="hint"><MiddleText text={fileName(job.target)} /></span>
        </div>
        <div role="gridcell">
          {#if isActive(job)}
            <div class="stage"><span>{status(job)}</span>
              {#if job.fraction !== null}<span class="hint">{Math.floor(job.fraction * 100)}%</span>{/if}
            </div>
            <div class={["bar", { stopping: job.state === "cancelling" }]} role="progressbar" aria-label={status(job)}
              aria-valuenow={Math.floor((job.fraction ?? 0) * 100)}>
              {#if job.fraction}<div style:width="{job.fraction * 100}%"></div>{/if}
            </div>
          {:else}
            <div class="state" title={job.message || undefined}>
              <Icon {name} {tone} /><span class={{ hint: job.state === "waiting" }}>{status(job)}</span>
            </div>
          {/if}
        </div>
        <div class="result" role="gridcell" title={job.message || undefined}>
          <div class={{ error: job.state === "failed" }}>{first}</div>
          {#if second}<div class="hint">{second}</div>{/if}
        </div>
      </div>
    {/each}
  </div>
  <footer class="hint">{summary(rows.map((r) => r.job))}</footer>
</section>

{#if menu}
  <Menu {...menu} onclose={() => ((menu = null), grid.focus())} />
{/if}

<style>
  section { display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
  .table { flex: 1; min-height: 0; overflow: hidden auto; scrollbar-gutter: stable; outline: 0; }
  .table:focus-visible .row[aria-current="true"] { outline: 1px solid var(--accent); outline-offset: -2px; }
  .row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) clamp(170px, 25%, 210px) clamp(160px, 30%, 270px);
    align-items: center;
    height: 58px;
    border-bottom: 1px solid var(--line);
    border-left: 3px solid transparent;
  }
  .row > * { min-width: 0; padding: 0 14px 0 11px; }
  .head { position: sticky; top: 0; height: 38px; background: var(--surface); z-index: 1; }
  .selected { background: var(--accent-wash); border-left-color: var(--accent); }

  .pair { display: grid; grid-template-columns: 16px minmax(0, 1fr); gap: 3px 8px; align-items: center; }
  .state { display: flex; align-items: center; gap: 8px; }
  .stage { display: flex; justify-content: space-between; gap: 8px; white-space: nowrap; }
  .bar { height: 5px; margin-top: 7px; border-radius: 3px; background: color-mix(in srgb, var(--accent) 20%, transparent); }
  .bar div { height: 100%; min-width: 5px; border-radius: 3px; background: var(--accent); }
  .stopping { background: color-mix(in srgb, var(--ink3) 20%, transparent); }
  .stopping div { background: var(--ink3); }
  .result div { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  footer { padding: 7px 14px 8px; border-top: 1px solid var(--line); }
</style>
