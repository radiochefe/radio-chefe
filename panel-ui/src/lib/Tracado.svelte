<script>

  import { t } from "./i18n.svelte.js";
  let { pontos = "", tamanho = 120, grosso = 3.2, carro = true } = $props();
  const inicio = $derived(pontos ? pontos.split(" ")[0].split(",").map(Number) : null);
</script>

{#if pontos}
  <svg viewBox="-6 -6 112 112" width={tamanho} height={tamanho} aria-hidden="true">
    <polyline points={pontos} fill="none" stroke="url(#tr-g)" stroke-width={grosso} stroke-linejoin="round" stroke-linecap="round" />
    {#if inicio && carro}
      <circle cx={inicio[0]} cy={inicio[1]} r={grosso * 1.35} fill="var(--track-dot)" />{/if}
    <defs>
      <linearGradient id="tr-g" x1="0" y1="0" x2="1" y2="1">
        <stop offset="0" stop-color="var(--track-a)" /><stop offset="1" stop-color="var(--track-b)" />
      </linearGradient>
    </defs>
  </svg>
{:else}
  <div class="sem" style="width:{tamanho}px;height:{tamanho}px">{t("tr.sem")}</div>
{/if}

<style>
  svg { display: block; flex: none; }
  .sem { display: grid; place-items: center; color: var(--text-muted); font-size: 11px; border: 1px dashed var(--axis); border-radius: 10px; }
</style>
