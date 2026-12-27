<script lang="ts">
  import { number } from "../core/texts";

  interface Props {
    title: string;
    value: number;
    top: number;
    step: number;
    digits: number;
    onchange: (value: number) => void;
  }

  let { title, value, top, step, digits, onchange }: Props = $props();
  let shown = $derived(`${number(value, digits)} s`);

  function set(next: number): void {
    onchange(Number(Math.min(top, Math.max(0, next)).toFixed(digits)));
  }

  function commit(input: HTMLInputElement): void {
    const typed = Number.parseFloat(input.value.replace(",", "."));
    if (Number.isFinite(typed)) set(typed);
    input.value = shown;                                // także wtedy, gdy wartość się nie zmieniła
  }

  function onkeydown(event: KeyboardEvent & { currentTarget: HTMLInputElement }): void {
    const direction = { ArrowUp: 1, ArrowDown: -1 }[event.key];
    if (direction) {
      event.preventDefault();
      set(value + direction * step);
    } else if (event.key === "Enter") {
      commit(event.currentTarget);
    }
  }
</script>

<input class="control" type="text" inputmode="decimal" role="spinbutton" aria-label={title} aria-valuenow={value} aria-valuemin="0"
  aria-valuemax={top} value={shown} onchange={(e) => commit(e.currentTarget)} {onkeydown} />
