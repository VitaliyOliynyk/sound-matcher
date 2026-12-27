<script lang="ts">
  /** Plik z podpowiedzią, co w nim jest, i wyborem ścieżki audio. */
  import type { Files } from "../core/backend";
  import type { FileDraft } from "../core/pair-draft";
  import { mediaText, trackText } from "../core/texts";
  import Icon from "./Icon.svelte";
  import type { IconName } from "./icons";
  import MiddleText from "./MiddleText.svelte";
  import PathField from "./PathField.svelte";
  import { reactive } from "./reactive";

  interface Props {
    draft: FileDraft;
    files: Files;
    startDir: string;
    icon: IconName;
    title: string;
    hint: string;
    example: string;
    trackTitle: string;
    /** Pozycja „automatycznie”; bez niej trzeba wybrać konkretną ścieżkę. */
    anyTrack?: string;
  }

  let { draft, files, startDir, icon, title, hint, example, trackTitle, anyTrack }: Props = $props();
  // svelte-ignore state_referenced_locally
  const read = reactive(draft);

  let file = $derived.by(() => {
    const { path, info, error, reading, track } = read();
    return { path, info, track, text: reading ? "Odczytuję plik…" : error || (info ? mediaText(info) : example) };
  });
  let tracks = $derived(file.info?.audio ?? []);
  let choices = $derived(tracks.length + (anyTrack ? 1 : 0));
</script>

<section class="card">
  <h2><Icon name={icon} tone="accent" size={22} /><span class="section">{title}</span><span class="hint">{hint}</span></h2>
  <PathField {title} {files} {startDir} value={file.path} placeholder="Przeciągnij plik albo wybierz" onchange={(path) => draft.set(path)} />
  <div class="hint"><MiddleText text={file.text} tail={24} /></div>
  <label><span class="hint">{trackTitle}</span>
    <select class="control" disabled={!file.info || choices < 2} value={String(file.track)}
      onchange={(e) => draft.setTrack(e.currentTarget.value === "null" ? null : Number(e.currentTarget.value))}>
      {#if anyTrack}<option value="null">{anyTrack}</option>{/if}
      {#each tracks as track}<option value={String(track.index)}>{trackText(track)}</option>{/each}
      {#if !choices}<option value="null">–</option>{/if}
    </select>
  </label>
</section>

<style>
  section { display: flex; flex-direction: column; gap: 9px; padding: 14px 16px; }
  h2 { display: flex; align-items: center; gap: 10px; margin: 0; font-size: 1em; font-weight: 400; }
  label { display: flex; align-items: center; gap: 10px; }
</style>
