<script lang="ts">
  /** Pytanie albo komunikat; Esc oznacza bezpieczną odpowiedź. */
  import type { Modal } from "../core/modals";
  import Button from "./Button.svelte";
  import Icon from "./Icon.svelte";
  import { modal as open } from "./modal";

  let { modal, onanswer }: { modal: Modal; onanswer: (value: unknown) => void } = $props();
  const cancellable = open(() => onanswer(modal.safe));
</script>

<dialog {@attach cancellable} aria-labelledby="message-title">
  <div class="body">
    <Icon name={modal.icon === "warning" ? "warning" : "question"} tone={modal.icon === "warning" ? "warning" : "accent"} size={28} />
    <div>
      <h2 class="title" id="message-title">{modal.title}</h2>
      <p class="selectable">{modal.text}</p>
    </div>
  </div>
  <footer>
    {#each modal.choices as choice}
      <Button text={choice.text} role={choice.role} autofocus={choice.value === modal.safe} onclick={() => onanswer(choice.value)} />
    {/each}
  </footer>
</dialog>

<style>
  dialog { width: min(560px, calc(100vw - 60px)); }
  .body { display: flex; gap: 14px; max-height: calc(100vh - 180px); overflow: auto; }
  h2 { margin: 0 0 6px; }
  p { margin: 0; }
  footer { display: flex; justify-content: flex-end; gap: 8px; margin-top: 18px; }
</style>
