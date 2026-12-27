<script lang="ts">
  import Icon from "./Icon.svelte";
  import type { IconName } from "./icons";

  interface Props {
    text: string;
    icon?: IconName;
    role?: "normal" | "primary" | "danger" | "quiet";
    /** Sama ikona; tekst zostaje w dymku i dla czytników ekranu. */
    compact?: boolean;
    tip?: string;
    disabled?: boolean;
    pressed?: boolean;
    submit?: boolean;
    autofocus?: boolean;
    onclick?: () => void;
  }

  let { text, icon, role = "normal", compact = false, tip = compact ? text : "", disabled = false, pressed,
    submit = false, autofocus = false, onclick }: Props = $props();
</script>

<!-- svelte-ignore a11y_autofocus: tylko bezpieczna odpowiedź w oknach pytań -->
<button type={submit ? "submit" : "button"} class={[role, { compact }]} title={tip || undefined}
  aria-label={compact ? text : undefined} aria-pressed={pressed} {disabled} {autofocus} onclick={() => onclick?.()}>
  {#if icon}<Icon name={icon} />{/if}
  {#if !compact}<span>{text}</span>{/if}
</button>

<style>
  button {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 7px;
    flex: none;
    height: 32px;
    padding: 0 15px;
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 6px;
    white-space: nowrap;
  }
  button :global(svg) { color: var(--ink2); }
  button:hover { background: var(--raised); }
  button:active { background: var(--line); }
  button:disabled { color: var(--ink3); border-color: var(--line); background: transparent; }
  button:disabled :global(svg) { color: var(--ink3); }

  .primary { background: var(--button); border-color: var(--button); color: #fff; font-weight: 600; }
  .primary :global(svg) { color: #fff; }
  .primary:hover, .primary:active { background: var(--button-hover); border-color: var(--button-hover); }
  .primary:focus-visible { outline-color: var(--ink); }
  .primary:disabled { background: var(--raised); border-color: var(--raised); color: var(--ink3); }

  .danger { color: var(--critical); }

  .quiet, .compact { background: transparent; border-color: transparent; padding: 0 9px; }
  .compact { width: 34px; padding: 0; }
  .quiet:disabled, .compact:disabled { border-color: transparent; }
</style>
