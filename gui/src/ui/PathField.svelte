<script lang="ts">
  import type { Files } from "../core/backend";
  import { cleanPath } from "../core/pair-draft";
  import Button from "./Button.svelte";
  import { filedrop } from "./drop";

  interface Props {
    title: string;
    value: string;
    files: Files;
    folder?: boolean;
    placeholder?: string;
    startDir?: string;
    onchange: (path: string) => void;
  }

  let { title, value, files, folder = false, placeholder = "", startDir = "", onchange }: Props = $props();
  let input: HTMLInputElement;
  /** Tekst w trakcie pisania; po zmianie z zewnątrz pole pokazuje nową wartość. */
  let text = $derived(value);

  $effect(() => {
    if (text) showEnd(input);
  });

  /** Długa ścieżka pokazuje nazwę pliku, a nie literę dysku, dopóki nikt w niej nie pisze. */
  function showEnd(field: HTMLInputElement): void {
    requestAnimationFrame(() => {                       // okno pary musi być już widoczne
      if (document.activeElement !== field) field.scrollLeft = field.scrollWidth;
    });
  }

  function set(next: string): void {
    text = next;
    onchange(cleanPath(next));
  }

  async function browse(): Promise<void> {
    const start = cleanPath(text) || startDir;
    const chosen = await (folder ? files.pickFolder(title, start) : files.pickFile(title, start, "media"));
    if (chosen) set(chosen);
  }

  const droppable = filedrop(accept);

  async function accept(paths: readonly string[]): Promise<boolean> {
    const [info] = paths.length === 1 ? await files.info(paths) : [];
    if (info?.kind !== (folder ? "folder" : "file")) return false;
    set(paths[0]!);
    return true;
  }
</script>

<div class="path" {@attach droppable}>
  <div class="box">
    <input class={["control", { filled: text }]} type="text" spellcheck="false" autocomplete="off" aria-label={title} {placeholder}
      bind:this={input} value={text} oninput={(e) => set(e.currentTarget.value)}
      onblur={(e) => showEnd(e.currentTarget)} />
    {#if text}
      <div class="clear"><Button text="Wyczyść" icon="close" compact onclick={() => (set(""), input.focus())} /></div>
    {/if}
  </div>
  <Button text={folder ? "Wybierz katalog" : "Wybierz plik"} icon="folder" compact onclick={browse} />
</div>

<style>
  .path { display: flex; align-items: center; gap: 4px; min-width: 0; }
  .box { position: relative; flex: 1; min-width: 0; }
  .filled { padding-right: 32px; }
  .clear { position: absolute; right: 1px; top: -1px; transform: scale(0.85); }
</style>
