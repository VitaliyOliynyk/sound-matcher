<script lang="ts">
  /**
   * Oś czasu wyniku: skąd w źródle pochodzi dźwięk każdego fragmentu obrazu. Przesunięcie widać jako skos wstęgi,
   * a cięcie albo lukę jako przerwę. Geometrię liczy `core/timeline.ts`.
   */
  import type { Analysis, Drift } from "../core/events";
  import { isWeak } from "../core/job";
  import { describePiece, gaps, number } from "../core/texts";
  import { HEIGHT, LANE, LEFT, RIGHT, SOURCE_TOP, TOP, type Rect, type View } from "../core/timeline";
  import Icon from "./Icon.svelte";

  interface Props {
    analysis: Analysis;
    drifts: readonly Drift[];
    silence: boolean;
    view: View;
    selected: number;
    onview: (view: View) => void;
    onselect: (index: number) => void;
  }

  let { analysis, drifts, silence, view, selected, onview, onselect }: Props = $props();
  const id = $props.id();

  let hovered = $state(-1);
  let pointer = $state({ x: 0, y: 0 });
  let drag: { x: number; view: View } | null = null;

  let pieces = $derived(analysis.pieces);
  let bars = $derived(pieces.map((p, i) => ({
    index: i, gap: p.kind === "gap", weak: isWeak(p), strong: i === selected || i === hovered,
    upper: view.bar(p.t0, p.t1, TOP),
    lower: p.kind === "src" ? view.bar(p.source_t0, p.source_t1, SOURCE_TOP) : null,
    link: p.kind === "src" ? view.link(p).map((c) => c.join(",")).join(" ") : "",
  })));
  let marks = $derived(drifts.map((d) => {
    const x = view.x(d.t0);
    return { x, width: Math.max(4, view.x(d.t1) - x), ms: d.ms };
  }));
  let legend = $derived([
    { kind: "source", text: "dźwięk ze źródła", shown: true },
    { kind: "weak", text: "niska pewność", shown: pieces.some(isWeak) },
    { kind: silence ? "silence" : "gap", text: silence ? "luka: cisza" : "luka: oryginalny dźwięk", shown: gaps(analysis).length > 0 },
    { kind: "drift", text: "rozjazd > 40 ms", shown: drifts.length > 0 },
  ].filter((entry) => entry.shown));

  /** Zaokrąglenie nie może być większe niż pół szerokości. */
  const round = (r: Rect) => Math.min(4, r.width / 2);

  function position(event: MouseEvent & { currentTarget: Element }): { x: number; y: number } {
    const box = event.currentTarget.getBoundingClientRect();
    return { x: event.clientX - box.left, y: event.clientY - box.top };
  }

  function onpointermove(event: PointerEvent & { currentTarget: Element }): void {
    const at = position(event);
    if (drag) {
      onview(drag.view.pan((drag.x - at.x) * drag.view.perPixel / drag.view.span));
      return;
    }
    pointer = at;
    hovered = view.pieceAt(pieces, at.x, at.y);
  }

  function onpointerdown(event: PointerEvent & { currentTarget: Element }): void {
    if (event.button !== 0) return;
    const at = position(event);
    const index = view.pieceAt(pieces, at.x, at.y);
    if (index >= 0) onselect(index);
    drag = { x: at.x, view };
    event.currentTarget.setPointerCapture(event.pointerId);
  }

  /** Na fragmencie: przybliża go; obok: pokazuje całość. */
  function ondblclick(event: MouseEvent & { currentTarget: Element }): void {
    const at = position(event);
    const piece = pieces[view.pieceAt(pieces, at.x, at.y)];
    onview(piece ? view.focus(piece) : view.fit());
  }

  function wheel(node: Element): () => void {
    const onwheel = (event: Event) => {                 // aktywny słuchacz: strona nie może się przy tym przewijać
      const { deltaX, deltaY, clientX } = event as WheelEvent;
      event.preventDefault();
      if (Math.abs(deltaX) > Math.abs(deltaY)) onview(view.pan(deltaX / 1000));
      else onview(view.zoom(1.25 ** (-deltaY / 100), view.time(clientX - node.getBoundingClientRect().left)));
    };
    node.addEventListener("wheel", onwheel, { passive: false });
    return () => node.removeEventListener("wheel", onwheel);
  }

  function onkeydown(event: KeyboardEvent): void {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key];
    if (step) onselect(Math.min(pieces.length - 1, Math.max(0, selected + step)));
    else if (event.key === "+") onview(view.zoom(1.5));
    else if (event.key === "-") onview(view.zoom(1 / 1.5));
    else if (event.key === "0") onview(view.fit());
    else return;
    event.preventDefault();
  }
</script>

{#snippet bar(rect: Rect, kind: string)}
  <rect {...rect} rx={round(rect)} class={kind} />
  {#if kind === "weak" || kind === "gap"}<rect {...rect} rx={round(rect)} fill="url(#{id}-{kind})" />{/if}
{/snippet}

<div class="timeline">
  <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions: wykres z obsługą klawiatury -->
  <svg width={view.width} height={HEIGHT} role="application" tabindex="0" aria-label="Oś czasu dopasowania" {@attach wheel}
    {onpointermove} {onpointerdown} onpointerup={() => (drag = null)} onpointercancel={() => (drag = null)}
    onpointerleave={() => (hovered = -1)} {ondblclick} {onkeydown}>
    <defs>
      <pattern id="{id}-weak" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
        <line y2="4" class="weak-line" />
      </pattern>
      <pattern id="{id}-gap" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(-45)">
        <line y2="4" class="gap-line" />
      </pattern>
      <clipPath id="{id}-plot"><rect x={LEFT - 1} y="0" width={view.width - LEFT - RIGHT + 2} height={SOURCE_TOP + LANE + 1} /></clipPath>
    </defs>

    <text class="name" x={LEFT - 10} y={TOP + LANE / 2}>Obraz</text>
    <text class="name" x={LEFT - 10} y={SOURCE_TOP + LANE / 2}>Dźwięk</text>
    {#each view.ticks() as tick}
      <line class="tick" x1={tick.x} x2={tick.x} y1={SOURCE_TOP + LANE + 4} y2={SOURCE_TOP + LANE + 8} />
      <text class="time" x={tick.x} y={SOURCE_TOP + LANE + 17}>{tick.text}</text>
    {/each}

    <g clip-path="url(#{id}-plot)">
      <rect {...view.bar(0, analysis.source_duration, SOURCE_TOP)} rx="4" class="unused" />
      {#each bars as b (b.index)}
        {#if b.lower}<polygon points={b.link} class={["link", { strong: b.strong }]} />{/if}
      {/each}
      {#each bars as b (b.index)}
        {#if b.lower}
          {@render bar(b.upper, b.weak ? "weak" : "source")}
          {@render bar(b.lower, b.weak ? "weak" : "source")}
        {/if}
      {/each}
      {#each bars.filter((b) => b.gap) as b (b.index)}
        <!-- luki na wierzchu, bo bywają węższe niż piksel -->
        <rect x={b.upper.x - 2} y={TOP} width={b.upper.width + 4} height={LANE} class="under" />
        {@render bar(b.upper, silence ? "silence" : b.upper.width > 4 ? "gap" : "thin")}
      {/each}
      {#each bars.filter((b) => b.weak) as b (b.index)}
        <g transform="translate({(Math.max(b.upper.x, LEFT) + Math.min(b.upper.x + b.upper.width, view.width - RIGHT)) / 2 - 8} 3)">
          <Icon name="warning" tone="warning" size={16} />
        </g>
      {/each}
      {#each marks as { x, width, ms }}
        <rect {x} y={TOP - 5} {width} height="3" rx="1.5" class="drift" />
        <text class="ms" x={x + width / 2} y={(TOP - 6) / 2}>{number(ms, 0, true)} ms</text>
      {/each}
      {#each [bars[selected]?.upper, bars[selected]?.lower] as r}
        {#if r}
          <rect x={r.x + 0.75} y={r.y + 0.75} width={Math.max(1, r.width - 1.5)} height={r.height - 1.5} rx={round(r)} class="chosen" />
        {/if}
      {/each}
    </g>
  </svg>

  <ul class="legend">
    {#each legend as entry}
      <li>
        <svg width="16" height="10" aria-hidden="true">
          {#if entry.kind === "drift"}<rect y="3.5" width="16" height="3" rx="1.5" class="drift" />
          {:else}{@render bar({ x: 0.5, y: 0.5, width: 15, height: 9 }, entry.kind)}{/if}
        </svg>
        {entry.text}
      </li>
    {/each}
  </ul>

  {#if hovered >= 0 && pieces[hovered]}
    <div class={["tip", { left: pointer.x > view.width / 2 }]} role="tooltip" style:--x="{pointer.x}px" style:--y="{pointer.y + 18}px">
      {describePiece(pieces[hovered]!, silence)}
    </div>
  {/if}
</div>

<style>
  .timeline { position: relative; min-width: 0; }
  svg { display: block; overflow: visible; touch-action: none; }
  text { font-size: 0.895em; fill: var(--ink2); dominant-baseline: central; text-anchor: middle; }
  .name { text-anchor: end; }
  .ms { fill: var(--ink); }
  .tick { stroke: var(--border); }

  .unused { fill: var(--raised); }
  .link { fill: var(--accent); opacity: 0.15; }
  .strong { opacity: 0.34; }
  .source { fill: var(--accent); }
  .weak { fill: var(--accent); opacity: 0.4; }
  .weak-line { stroke: var(--accent); stroke-width: 1.5; }
  .under { fill: var(--surface); }
  .gap { fill: var(--gap); opacity: 0.45; }
  .thin { fill: var(--gap); }
  .gap-line { stroke: var(--gap); stroke-width: 1.5; }
  .silence { fill: none; stroke: var(--gap); }
  .drift { fill: var(--critical); }
  .chosen { fill: none; stroke: var(--ink); stroke-width: 1.5; }

  .legend { display: flex; flex-wrap: wrap; gap: 2px 14px; margin: 4px 0 0 62px; padding: 0; list-style: none; color: var(--ink2); font-size: 0.895em; }
  .legend li { display: flex; align-items: center; gap: 7px; }

  .tip {
    position: absolute;
    left: var(--x);
    top: var(--y);
    z-index: 5;
    padding: 5px 8px;
    white-space: pre;
    pointer-events: none;
    background: var(--raised);
    border: 1px solid var(--border);
    border-radius: 6px;
  }
  .tip.left { transform: translateX(-100%); }
</style>
