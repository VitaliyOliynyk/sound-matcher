<script lang="ts">
  /** Menu przy wskaźniku; zamyka je wybór, Esc i kliknięcie obok. */
  import type { MenuItem } from "../core/app";

  let { x, y, items, onclose }: { x: number; y: number; items: readonly (MenuItem | null)[]; onclose: () => void } = $props();
  let box: HTMLElement;
  let width = $state(0);
  let height = $state(0);
  let left = $derived(Math.max(4, Math.min(x, window.innerWidth - width - 4)));
  let top = $derived(Math.max(4, Math.min(y, window.innerHeight - height - 4)));

  $effect(() => box.querySelector<HTMLElement>("button:enabled")?.focus());

  function choose(item: MenuItem): void {
    onclose();
    item.run();
  }

  function onkeydown(event: KeyboardEvent): void {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (event.key === "Escape" || event.key === "Tab") onclose();
    if (step) {
      const all = [...box.querySelectorAll<HTMLElement>("button:enabled")];
      all.at((all.indexOf(document.activeElement as HTMLElement) + step) % all.length)?.focus();
    }
    if (step || event.key === "Escape" || event.key === "Tab") event.preventDefault();
    event.stopPropagation();
  }
</script>

<svelte:window onmousedown={(e) => !box.contains(e.target as Node) && onclose()} onblur={onclose} onresize={onclose} />

<div class="menu" role="menu" tabindex="-1" bind:this={box} bind:offsetWidth={width} bind:offsetHeight={height}
  style:left="{left}px" style:top="{top}px" {onkeydown}>
  {#each items as item}
    {#if item}
      <button type="button" role="menuitem" disabled={!item.enabled} onclick={() => choose(item)}
        onmouseenter={(e) => e.currentTarget.focus()}>{item.text}</button>
    {:else}
      <hr />
    {/if}
  {/each}
</div>

<style>
  .menu {
    position: fixed;
    z-index: 10;
    display: flex;
    flex-direction: column;
    padding: 4px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 8px;
    box-shadow: 0 6px 20px rgb(0 0 0 / 0.18);
    outline: 0;
  }
  button { padding: 6px 24px 6px 12px; text-align: left; background: none; border: 0; border-radius: 4px; outline: 0; }
  button:focus { background: var(--accent-wash); }
  button:disabled { color: var(--ink3); }
  hr { width: calc(100% - 12px); height: 1px; margin: 4px 6px; border: 0; background: var(--line); }
</style>
