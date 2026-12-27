<script lang="ts">
  /** Brak ffmpeg: bez niego nic nie da się uruchomić. */
  import Button from "./Button.svelte";
  import Icon from "./Icon.svelte";

  let { onchoose }: { onchoose: () => void } = $props();
</script>

<div class="card" role="status">
  <Icon name="warning" tone="warning" size={20} />
  <span>Nie znaleziono programów ffmpeg i ffprobe. Bez nich nie da się odczytać plików.</span>
  <Button text="Wskaż katalog ffmpeg" icon="folder" onclick={onchoose} />
</div>

<style>
  div { display: flex; align-items: center; gap: 10px; padding: 8px 8px 8px 14px; }
  span { flex: 1; }
</style>
