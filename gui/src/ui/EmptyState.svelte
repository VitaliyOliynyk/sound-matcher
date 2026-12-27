<script lang="ts">
  /** Pusta lista: co zrobić najpierw. */
  import picture from "./app.svg";
  import Button from "./Button.svelte";

  let { onadd, oncsv }: { onadd: () => void; oncsv: () => void } = $props();
</script>

<div>
  <img src={picture} width="72" height="72" alt="" />
  <h1 class="title">Dodaj pierwszą parę plików</h1>
  <p class="hint">
    Przeciągnij tu dwa pliki: ten, z którego bierzesz dźwięk, i ten z obrazem.<br />
    Możesz też upuścić listę par w pliku CSV.
  </p>
  <nav>
    <Button text="Dodaj parę" icon="add" role="primary" onclick={onadd} />
    <Button text="Wczytaj CSV" icon="list" onclick={oncsv} />
  </nav>
</div>

<style>
  div { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }
  h1 { margin: 12px 0 10px; }
  p { margin: 0 0 20px; }
  nav { display: flex; gap: 8px; }
</style>
