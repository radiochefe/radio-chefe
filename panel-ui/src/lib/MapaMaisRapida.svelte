<script>

  import { PASSO_M } from "./calculos.js";
  import { fecharVolta } from "./curvas.js";
  import * as F from "./fmt.js";
  import { t } from "./i18n.svelte.js";

  let { tracado, setores = [], metros = [], cores = [], nomes = [], lado = 420, dica = "cmp.mapa.dica", titulo = null,
        foco = null } = $props();

  const pontos = $derived.by(() => {
    if (!tracado?.d?.length) return [];
    const out = [];
    for (let i = 0; i < tracado.d.length; i++) {
      const x = tracado.mx ? tracado.mx[i] : tracado.x?.[i], y = tracado.my ? tracado.my[i] : tracado.z?.[i];
      if (x != null && y != null) out.push({ x, y, m: tracado.d[i] * PASSO_M });
    }
    return fecharVolta(out);
  });
  const desenho = $derived.by(() => {
    if (pontos.length < 3) return null;
    const xs = pontos.map((p) => p.x), ys = pontos.map((p) => p.y);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const margem = 16, k = (lado - 2 * margem) / (Math.max(x1 - x0, y1 - y0) || 1);
    const dx = (lado - 2 * margem - (x1 - x0) * k) / 2, dy = (lado - 2 * margem - (y1 - y0) * k) / 2;
    const px = (p) => [(p.x - x0) * k + margem + dx, (y1 - p.y) * k + margem + dy];
    const txt = (p) => px(p).map((v) => v.toFixed(1)).join(",");

    const pedacos = setores.map((s, k) => {
      const i0 = pontos.findIndex((p) => p.m >= s.de);
      let i1 = pontos.findIndex((p) => p.m > s.ate);
      if (i1 < 0 || (k === setores.length - 1 && pontos.at(-1).m - s.ate < 150)) i1 = pontos.length - 1;
      const trecho = pontos.slice(Math.max(i0 - 1, 0), i1 + 1);
      return { ...s, linha: trecho.map(txt).join(" ") };
    }).filter((s) => s.linha.includes(" "));

    const corte = (de, ate) => pontos.filter((p) => p.m >= de - PASSO_M && p.m <= ate).map(txt).join(" ");
    const aceso = foco && { linha: corte(foco.de, foco.ate), pedacos: setores.filter((s) => s.ate > foco.de && s.de < foco.ate)
      .map((s) => ({ de: s.de, vencedor: s.vencedor, linha: corte(Math.max(s.de, foco.de), Math.min(s.ate, foco.ate)) }))
      .filter((s) => s.linha.includes(" ")) };

    const [ax, ay] = px(pontos[0]), [bx, by] = px(pontos[Math.min(3, pontos.length - 1)]);
    const n = Math.hypot(bx - ax, by - ay) || 1, nx = -(by - ay) / n * 9, ny = (bx - ax) / n * 9;
    return { base: pontos.map(txt).join(" "), pedacos, aceso, chegada: [ax - nx, ay - ny, ax + nx, ay + ny] };
  });
  const total = $derived(metros.reduce((a, b) => a + b, 0) || 1);
  const ganhou = (s) => {
    const outros = s.tempos.filter((_, i) => i !== s.vencedor);
    return Math.min(...outros) - s.tempos[s.vencedor];
  };
  const segundos = (v) => F.numero(v, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
</script>

{#if desenho}
  <div class="mapa">
    <svg viewBox="0 0 {lado} {lado}" width={lado} height={lado} role="img" aria-label={titulo || t("cmp.mapa.titulo")}>
      <polyline points={desenho.base} class="base" />
      <g class="pedacos" class:apagado={!!foco}>
      {#each desenho.pedacos as s (s.de)}
        <polyline points={s.linha} class="pedaco" style:stroke={cores[s.vencedor]}>
          <title>{t(dica, { m0: Math.round(s.de), m1: Math.round(s.ate), qual: nomes[s.vencedor], s: segundos(ganhou(s)) })}</title>
        </polyline>
      {/each}
      </g>
      {#if desenho.aceso?.linha.includes(" ")}
        <g class="aceso" data-teste="trecho-aceso">
          <polyline points={desenho.aceso.linha} class="contorno" />
          {#each desenho.aceso.pedacos as s (s.de)}<polyline points={s.linha} style:stroke={cores[s.vencedor]} />{/each}
        </g>
      {/if}
      <line x1={desenho.chegada[0]} y1={desenho.chegada[1]} x2={desenho.chegada[2]} y2={desenho.chegada[3]} class="chegada" />
    </svg>
    <ul class="legenda">
      {#each nomes as nome, i}
        <li><span class="cor" style:background={cores[i]}></span><span class="nome">{nome}</span>
          <b>{t("cmp.mapa.pct", { pct: Math.round((metros[i] / total) * 100) })}</b></li>
      {/each}
    </ul>
  </div>
{/if}

<style>
  .mapa { display: flex; flex-direction: column; align-items: center; gap: 12px; }
  svg { display: block; max-width: 100%; height: auto; }
  .base { fill: none; stroke: var(--surface-3); stroke-width: 12; stroke-linejoin: round; stroke-linecap: round; }
  .pedaco { fill: none; stroke-width: 6; stroke-linejoin: round; stroke-linecap: round; }
  .pedaco:hover { stroke-width: 10; }
  .pedacos { transition: opacity .15s; }
  .apagado { opacity: .22; }
  .aceso { pointer-events: none; }
  .aceso polyline { fill: none; stroke-width: 9; stroke-linejoin: round; stroke-linecap: round; }
  .aceso .contorno { stroke: var(--text-primary); stroke-width: 14; }
  .chegada { stroke: var(--text-primary); stroke-width: 3; stroke-linecap: round; }
  .legenda { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; justify-content: center; gap: 8px 22px; font-size: 13px; }
  .legenda li { display: flex; align-items: center; gap: 7px; color: var(--text-secondary); }
  .legenda .cor { width: 14px; height: 6px; border-radius: 3px; flex: none; }
  .legenda b { color: var(--text-primary); font-variant-numeric: tabular-nums; }
</style>
