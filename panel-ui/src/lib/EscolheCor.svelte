<script>
  import { CORES } from "./camp.js";
  import { t } from "./i18n.svelte.js";
  let { cor = $bindable() } = $props();
</script>

<div class="cores" role="radiogroup" aria-label={t("camp.cor")}>
  {#each Object.entries(CORES) as [k, v] (k)}<button type="button" role="radio" aria-checked={cor === k} aria-label={t(`camp.cor.${k}`)} style:background={v} onclick={() => (cor = k)}></button>{/each}
</div>

<style>
  .cores { display: flex; gap: 10px; }
  button { width: 28px; height: 28px; border-radius: 8px; border: 0; cursor: pointer; }
  button[aria-checked="true"] { outline: 2px solid var(--text-primary); outline-offset: 2px; }
</style>
