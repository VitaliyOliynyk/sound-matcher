<script lang="ts">
  /** Etapy bieżącego zadania: co już za nami, co trwa i ile zostało. */
  import { STAGES, type Stage } from "../core/events";
  import { STAGE_TEXT } from "../core/texts";
  import { ICONS } from "./icons";

  let { stage, fraction }: { stage: Stage | null; fraction: number | null } = $props();
  const RADIUS = 11.5;
  const AROUND = 2 * Math.PI * RADIUS;

  let now = $derived(stage ? STAGES.indexOf(stage) : -1);
</script>

<ol aria-label={stage ? `Etap: ${STAGE_TEXT[stage]}` : "Zadanie jeszcze nie ruszyło"}>
  {#each STAGES as name, i}
    <li class={{ past: i < now, now: i === now }} aria-current={i === now ? "step" : undefined}>
      <svg width="26" height="26" viewBox="0 0 26 26" aria-hidden="true">
        {#if i < now}
          <circle class="full" cx="13" cy="13" r="13" />
          <g class="mark" transform="translate(5 5) scale(0.667)">{@html ICONS.check}</g>
        {:else}
          <circle class="ring" cx="13" cy="13" r={RADIUS} />
          {#if i === now && fraction !== null}
            <circle class="arc" cx="13" cy="13" r={RADIUS} stroke-dasharray="{fraction * AROUND} {AROUND}" transform="rotate(-90 13 13)" />
          {/if}
        {/if}
      </svg>
      <span>{STAGE_TEXT[name]}</span>
    </li>
  {/each}
</ol>

<style>
  ol { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); margin: 0; padding: 0; list-style: none; }
  li { position: relative; display: flex; flex-direction: column; align-items: center; gap: 8px; min-height: 76px; text-align: center; color: var(--ink3); }
  li + li::before {
    content: "";
    position: absolute;
    top: 12px;
    right: calc(50% + 19px);
    width: calc(100% - 38px);
    height: 2px;
    background: var(--border);
  }
  .past { color: var(--ink2); }
  .now { color: var(--ink); }
  .past::before, .now::before { background: var(--accent) !important; }
  span { padding: 0 3px; }

  circle { fill: none; stroke: var(--border); stroke-width: 1.5; }
  .full { fill: var(--accent); stroke: none; }
  .mark { fill: none; stroke: #fff; stroke-width: 3.2; stroke-linecap: round; stroke-linejoin: round; }
  .now .ring { stroke: color-mix(in srgb, var(--accent) 25%, transparent); stroke-width: 2.5; }
  .arc { stroke: var(--accent); stroke-width: 2.5; stroke-linecap: round; }
</style>
