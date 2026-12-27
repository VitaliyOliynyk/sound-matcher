<script lang="ts">
  /** Dziennik zadania; trzyma się końca, dopóki użytkownik go nie przewinie. */
  let { lines }: { lines: readonly string[] } = $props();
  let box: HTMLElement;
  let pinned = true;

  $effect(() => {
    if (lines.length && pinned) box.scrollTop = box.scrollHeight;
  });
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex: przewijanie z klawiatury -->
<pre class="selectable" tabindex="0" aria-label="Dziennik" bind:this={box}
  onscroll={({ currentTarget: log }) => (pinned = log.scrollHeight - log.scrollTop - log.clientHeight < 30)}>{lines.join("\n")}</pre>

<style>
  pre {
    flex: 1;
    min-height: 0;
    margin: 0;
    padding: 6px 4px;
    overflow: auto;
    font-family: Consolas, "Cascadia Mono", "Ubuntu Mono", "DejaVu Sans Mono", monospace;
    white-space: pre;
    outline-offset: -3px;
  }
</style>
