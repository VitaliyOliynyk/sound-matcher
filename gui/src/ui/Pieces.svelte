<script lang="ts">
  /** Tabela odcinków; wybór wiersza i odcinka na osi czasu to to samo. */
  import type { Piece } from "../core/events";
  import { isWeak } from "../core/job";
  import { exactTime, number } from "../core/texts";

  interface Props {
    pieces: readonly Piece[];
    silence: boolean;
    selected: number;
    onselect: (index: number) => void;
  }

  let { pieces, silence, selected, onselect }: Props = $props();
  let box: HTMLElement;

  $effect(() => {
    if (selected >= 0) box.querySelector(`tbody tr:nth-child(${selected + 1})`)?.scrollIntoView({ block: "nearest" });
  });

  function onkeydown(event: KeyboardEvent): void {
    const step = { ArrowUp: -1, ArrowDown: 1 }[event.key];
    if (!step || !pieces.length) return;
    event.preventDefault();
    onselect(Math.min(pieces.length - 1, Math.max(0, selected + step)));
  }
</script>

<div bind:this={box}>
  <table role="grid" aria-label="Odcinki" tabindex="0" {onkeydown}>
    <thead class="caption">
      <tr><th>Obraz od</th><th>Obraz do</th><th>Źródło od</th><th>Źródło do</th><th>Przesunięcie</th><th>Pewność</th></tr>
    </thead>
    <tbody>
      {#each pieces as p, i}
        <!-- svelte-ignore a11y_click_events_have_key_events, a11y_interactive_supports_focus: klawiaturę obsługuje cała tabela -->
        <tr aria-selected={i === selected} onmousedown={() => onselect(i)}>
          <td>{exactTime(p.t0)}</td><td>{exactTime(p.t1)}</td>
          {#if p.kind === "gap"}
            <td colspan="4">{silence ? "luka: cisza" : "luka: zostaje oryginalny dźwięk"}</td>
          {:else}
            <td>{exactTime(p.source_t0)}</td><td>{exactTime(p.source_t1)}</td>
            <td>{number(p.offset, 3, true)} s</td><td>{number(p.confidence, 2)}{isWeak(p) ? "  niska" : ""}</td>
          {/if}
        </tr>
      {/each}
    </tbody>
  </table>
</div>

<style>
  div { flex: 1; min-height: 0; overflow: auto; }
  table { width: 100%; border-spacing: 0; table-layout: fixed; font-variant-numeric: tabular-nums; outline-offset: -2px; }
  th, td { height: 28px; padding: 0 9px; text-align: left; font-weight: 400; white-space: pre; overflow: hidden; text-overflow: ellipsis; }
  th { position: sticky; top: 0; background: var(--surface); border-bottom: 1px solid var(--line); }
  [aria-selected="true"] { background: var(--accent-wash); }
</style>
