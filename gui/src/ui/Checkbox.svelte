<script lang="ts">
  let { text, checked, onchange }: { text: string; checked: boolean; onchange: (checked: boolean) => void } = $props();
</script>

<label>
  <input type="checkbox" {checked} onchange={(e) => onchange(e.currentTarget.checked)} />
  <span>{text}</span>
</label>

<style>
  label { display: flex; align-items: center; gap: 9px; padding: 4px 0; white-space: nowrap; }
  input {
    appearance: none;
    flex: none;
    width: 18px;
    height: 18px;
    margin: 0;
    background: var(--surface) center / 14px no-repeat;
    border: 1px solid var(--border);
    border-radius: 4px;
  }
  label:hover input { border-color: var(--accent); }
  input:checked { background-color: var(--accent); border-color: var(--accent); background-image: url("./check.svg"); }
</style>
