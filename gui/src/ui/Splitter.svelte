<script lang="ts">
  /** Dwa panele jeden pod drugim z uchwytem do zmiany proporcji. */
  import type { Snippet } from "svelte";

  interface Props {
    /** Część wysokości dla górnego panelu; null = układ domyślny. */
    ratio: number | null;
    first: Snippet;
    second: Snippet;
    onchange: (ratio: number) => void;
  }

  const DEFAULT = 0.4;
  const HANDLE = 12;
  const MIN_FIRST = 122;
  const MIN_SECOND = 380;

  let { ratio, first, second, onchange }: Props = $props();
  let box: HTMLElement;
  let height = $state(0);
  let dragged = $state<number | null>(null);
  let shown = $derived(limit(dragged ?? ratio ?? DEFAULT));

  function limit(value: number): number {
    const room = Math.max(MIN_FIRST, height - HANDLE);
    return Math.max(MIN_FIRST / room, Math.min(1 - MIN_SECOND / room, value));
  }

  function onpointerdown(event: PointerEvent & { currentTarget: HTMLElement }): void {
    event.currentTarget.setPointerCapture(event.pointerId);
    dragged = shown;
  }

  function onpointermove(event: PointerEvent): void {
    if (dragged === null) return;
    dragged = limit((event.clientY - box.getBoundingClientRect().top - HANDLE / 2) / (height - HANDLE));
  }

  function onpointerup(): void {
    if (dragged !== null) onchange(dragged);
    dragged = null;
  }

  function onkeydown(event: KeyboardEvent): void {
    const step = { ArrowUp: -0.03, ArrowDown: 0.03 }[event.key];
    if (!step) return;
    event.preventDefault();
    onchange(limit(shown + step));
  }
</script>

<div class="split" bind:this={box} bind:clientHeight={height} style:grid-template-rows="minmax(0, {shown}fr) {HANDLE}px minmax(0, {1 - shown}fr)">
  <div class="pane">{@render first()}</div>
  <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions: uchwyt według wzorca ARIA „window splitter” -->
  <div class="handle" role="separator" tabindex="0" aria-orientation="horizontal" aria-label="Wysokość listy"
    aria-valuenow={Math.round(shown * 100)} {onpointerdown} {onpointermove} {onpointerup} onlostpointercapture={onpointerup} {onkeydown}></div>
  <div class="pane">{@render second()}</div>
</div>

<style>
  .split { flex: 1; display: grid; min-height: 0; }
  .pane { display: grid; min-height: 0; min-width: 0; }
  .handle { cursor: row-resize; touch-action: none; border-radius: 4px; }
</style>
