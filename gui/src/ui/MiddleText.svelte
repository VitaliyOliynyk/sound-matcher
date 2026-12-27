<script lang="ts">
  /** Jedna linia tekstu skracana w środku, żeby końcówka nazwy pliku była zawsze widoczna. */
  let { text, tail = 14 }: { text: string; tail?: number } = $props();

  let cut = $derived(Math.max(0, text.length - tail));
</script>

<span class="middle" title={text}><span class="head">{text.slice(0, cut)}</span><span class="tail">{text.slice(cut)}</span></span>

<style>
  /* szerokość 0: długi tekst skraca się do miejsca, zamiast je rozpychać */
  .middle { display: flex; width: 0; min-width: 100%; white-space: pre; }
  .head { overflow: hidden; text-overflow: ellipsis; }
  .tail { flex: none; max-width: 100%; overflow: hidden; }
</style>
