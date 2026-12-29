<script>

  import { PASSO_M } from "./calculos.js";
  import { fecharVolta } from "./curvas.js";

  let { tracado, de = 0, ate = 0, titulo = "", lado = 190, apagado = false } = $props();

  const pontos = $derived.by(() => {
    if (!tracado?.d?.length) return [];
    const out = [];
    for (let i = 0; i < tracado.d.length; i++) {
      const x = tracado.mx ? tracado.mx[i] : tracado.x?.[i], y = tracado.my ? tracado.my[i] : tracado.z?.[i];
      if (x == null || y == null) continue;
      out.push({ x, y, m: tracado.d[i] * PASSO_M });
    }
    return fecharVolta(out);
  });
  const desenho = $derived.by(() => {
    if (pontos.length < 3) return null;
    const xs = pontos.map((p) => p.x), ys = pontos.map((p) => p.y);
    const x0 = Math.min(...xs), y1 = Math.max(...ys);
    const maior = Math.max(Math.max(...xs) - x0, y1 - Math.min(...ys)) || 1;
    const margem = 12, k = (lado - 2 * margem) / maior;
    const dx = (lado - 2 * margem - (Math.max(...xs) - x0) * k) / 2, dy = (lado - 2 * margem - (y1 - Math.min(...ys)) * k) / 2;
    const xy = (p) => `${((p.x - x0) * k + margem + dx).toFixed(1)},${((y1 - p.y) * k + margem + dy).toFixed(1)}`;
    const trecho = ate > de ? pontos.filter((p) => p.m >= de && p.m <= ate) : [];
    return { pista: pontos.map(xy).join(" "), trecho: trecho.map(xy).join(" "), largada: xy(pontos[0]),
      comeco: trecho.length ? xy(trecho[0]) : null };
  });
</script>

{#if desenho}
  <div class="mini" role="img" aria-label={titulo}>
    {#if titulo}<div class="titulo" class:apagado>{titulo}</div>{/if}
    <svg width={lado} height={lado} viewBox="0 0 {lado} {lado}">
      <polyline points={desenho.pista} class="pista" />
      {#if desenho.trecho}<polyline points={desenho.trecho} class="trecho" />{/if}
      <circle cx={desenho.largada.split(",")[0]} cy={desenho.largada.split(",")[1]} r="3.5" class="largada" />
      {#if desenho.comeco}<circle cx={desenho.comeco.split(",")[0]} cy={desenho.comeco.split(",")[1]} r="3.5" class="comeco" />{/if}
    </svg>
  </div>
{/if}

<style>
  .mini { background: var(--surface-1); border: 1px solid var(--border-strong); border-radius: 10px; padding: 8px;
          pointer-events: none; }
  .titulo.apagado { font-weight: 400; color: var(--text-muted); }
  .titulo { font-size: 12.5px; font-weight: 600; color: var(--text-primary); margin: 0 2px 4px; max-width: 190px; }
  svg { display: block; }
  .pista { fill: none; stroke: var(--text-muted); stroke-width: 3; stroke-linejoin: round; stroke-linecap: round; opacity: 0.55; }
  .trecho { fill: none; stroke: var(--brand); stroke-width: 6; stroke-linejoin: round; stroke-linecap: round; }
  .largada { fill: var(--text-secondary); }
  .comeco { fill: #fff; stroke: var(--brand); stroke-width: 2; }
</style>
