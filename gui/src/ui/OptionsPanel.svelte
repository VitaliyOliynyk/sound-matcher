<script lang="ts">
  /** Panel opcji wspólnych dla całej listy. */
  import type { Files } from "../core/backend";
  import type { FfmpegFolder } from "../core/controller";
  import { DEFAULTS, type Options } from "../core/options";
  import Button from "./Button.svelte";
  import Checkbox from "./Checkbox.svelte";
  import MiddleText from "./MiddleText.svelte";
  import NumberField from "./NumberField.svelte";
  import PathField from "./PathField.svelte";

  interface Props {
    options: Options;
    ffmpeg: FfmpegFolder;
    files: Files;
    onchange: (options: Options) => void;
  }

  const CODEC_TEXT = { auto: "Jak w źródle (zalecane)", aac: "AAC", ac3: "AC3", eac3: "E-AC3", flac: "FLAC (bezstratny)" };
  const GAP_TEXT = { original: "Oryginalnym dźwiękiem", silence: "Ciszą" };
  const BITRATES = ["192k", "256k", "384k", "448k", "640k", "768k"];

  let { options, ffmpeg, files, onchange }: Props = $props();
  let bitrates = $derived(options.bitrate && !BITRATES.includes(options.bitrate) ? [...BITRATES, options.bitrate] : BITRATES);
  let lossless = $derived(options.codec === "flac");
  /** Program sam szuka ffmpeg, gdy pole jest puste albo błędne; tu widać, którego naprawdę użyje. */
  let used = $derived.by(() => {
    if (ffmpeg === undefined) return "Szukam ffmpeg…";
    if (ffmpeg === null) return "Nie znaleziono ffmpeg i ffprobe";
    if (!options.ffmpeg_dir) return ffmpeg;
    return sameFolder(options.ffmpeg_dir, ffmpeg) ? "" : `Tu go nie ma. Używany: ${ffmpeg}`;
  });

  function sameFolder(a: string, b: string): boolean {
    const plain = (p: string) => p.replace(/[\\/]+$/, "").replaceAll("/", "\\");
    return plain(a) === plain(b);
  }

  function set(change: Partial<Options>): void {
    const next = { ...options, ...change };
    onchange(next.codec === "flac" ? { ...next, bitrate: null } : next);
  }

  const orNull = (text: string) => text.trim() || null;
</script>

<aside aria-label="Opcje">
  <h2 class="section">Zapis</h2>
  <div class="field"><span class="caption">Katalog wynikowy</span>
    <PathField title="Katalog wynikowy" folder {files} placeholder="„out” obok pliku z obrazem"
      value={options.out_dir ?? ""} onchange={(path) => set({ out_dir: orNull(path) })} />
  </div>
  <label class="field"><span class="caption">Kodek, gdy trzeba kodować</span>
    <select class="control" value={options.codec} onchange={(e) => set({ codec: e.currentTarget.value })}>
      {#each Object.entries(CODEC_TEXT) as [value, text]}<option {value}>{text}</option>{/each}
    </select>
  </label>
  <label class="field"><span class="caption">Bitrate</span>
    <select class="control" value={options.bitrate ?? ""} disabled={lossless}
      onchange={(e) => set({ bitrate: orNull(e.currentTarget.value) })}>
      <option value="">Domyślny dla kodeka</option>
      {#each bitrates as b}<option value={b}>{b.replace(/k$/, " kb/s")}</option>{/each}
    </select>
  </label>
  <label class="field"><span class="caption">Luki wypełnij</span>
    <select class="control" value={options.fill_gaps} onchange={(e) => set({ fill_gaps: e.currentTarget.value })}>
      {#each Object.entries(GAP_TEXT) as [value, text]}<option {value}>{text}</option>{/each}
    </select>
  </label>

  <h2 class="section">Nowa ścieżka</h2>
  <label class="field"><span class="caption">Język</span>
    <input class="control" type="text" spellcheck="false" placeholder="ze źródła, np. pol" value={options.lang ?? ""}
      oninput={(e) => set({ lang: orNull(e.currentTarget.value) })} />
  </label>
  <label class="field"><span class="caption">Tytuł</span>
    <input class="control" type="text" spellcheck="false" placeholder="ze źródła" value={options.title ?? ""}
      oninput={(e) => set({ title: orNull(e.currentTarget.value) })} />
  </label>

  <h2 class="section">Dopasowanie</h2>
  <Checkbox text="Analizuj także przy równych długościach" checked={options.force} onchange={(force) => set({ force })} />
  <Checkbox text="Zawsze koduj dźwięk od nowa" checked={options.reencode} onchange={(reencode) => set({ reencode })} />
  <Checkbox text="Zostaw flagę „domyślne” w napisach" checked={options.keep_sub_defaults}
    onchange={(keep_sub_defaults) => set({ keep_sub_defaults })} />
  <Checkbox text="Zmierz synchronizację wyniku" checked={options.verify} onchange={(verify) => set({ verify })} />
  <div class="field gap"><span class="caption">Długości są równe, gdy różnica nie przekracza</span>
    <NumberField title="Tolerancja długości" value={options.tolerance} top={60} step={0.1} digits={1}
      onchange={(tolerance) => set({ tolerance })} />
  </div>
  <div class="field"><span class="caption">Największa zmiana przesunięcia</span>
    <NumberField title="Największa zmiana przesunięcia" value={options.max_shift} top={3600} step={10} digits={0}
      onchange={(max_shift) => set({ max_shift })} />
  </div>

  <h2 class="section">Program</h2>
  <div class="field"><span class="caption">Katalog z ffmpeg</span>
    <PathField title="Katalog z ffmpeg" folder {files} placeholder={ffmpeg === null ? "wskaż katalog" : "znaleziony automatycznie"}
      value={options.ffmpeg_dir ?? ""} onchange={(path) => set({ ffmpeg_dir: orNull(path) })} />
    <span class="caption used"><MiddleText text={used} tail={24} /></span>
  </div>
  <div><Button text="Przywróć domyślne" role="quiet" onclick={() => onchange(DEFAULTS)} /></div>
</aside>

<style>
  aside {
    width: 318px;
    min-width: max-content;                             /* przy szerszej czcionce systemu panel rośnie razem z tekstem */
    padding: 16px 14px 18px 18px;
    overflow: hidden auto;
    scrollbar-gutter: stable;
    background: var(--surface);
    border-left: 1px solid var(--line);
  }
  h2 { margin: 22px 0 6px; font-size: 1em; }
  h2:first-child { margin-top: 0; }
  .field { display: flex; flex-direction: column; gap: 4px; margin-bottom: 10px; }
  .gap { margin-top: 6px; }
  .used { min-height: 1.4em; }
</style>
