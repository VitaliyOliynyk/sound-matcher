<script lang="ts">
  import { ICONS, type IconName } from "./icons";

  let { name, size = 18, tone = "" }: { name: IconName; size?: number; tone?: string } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"
  stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" style:color={tone && `var(--${tone})`}>
  <!-- eslint-disable-next-line svelte/no-at-html-tags: stałe z icons.ts -->
  {@html ICONS[name]}
</svg>

<style>
  svg { flex: none; display: block; }
</style>
