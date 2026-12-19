<script>

  import Chart from "./Chart.svelte";
  import * as F from "./fmt.js";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  import { voltasComPneus, temperaturaNormal, faixa, psi, extremos } from "./pneus.js";

  let { voltas } = $props();

  const lista = $derived(voltasComPneus(voltas));
  const normal = $derived(temperaturaNormal(voltas));
  let escolhida = $state(null);
  const n = $derived(lista.some((v) => v.n === escolhida) ? escolhida : lista.at(-1)?.n);
  const volta = $derived(lista.find((v) => v.n === n));
  const pos = $derived(lista.findIndex((v) => v.n === n));
  const ext = $derived(volta ? extremos(volta.pneus) : null);

  const NOMES = ["de", "dd", "te", "td"];
  const cor = (temp) => ({ frio: C.seq[1], morno: C.seq[3], ok: C.good, quente: C.warning, muito: C.critical })[faixa(temp, normal)] || C.axis;

  const faixas = (i, p) => (i % 2 === 0 ? [p[2], p[1], p[0]] : [p[0], p[1], p[2]]);
  const grau = (v) => (v == null ? "—" : `${Math.round(v)}°`);
  const POS = [[0, 22], [110, 22], [0, 178], [110, 178]];

  const opVida = $derived.by(() => {
    if (lista.length < 2) return null;
    return {
      animation: false,
      grid: grade({ bottom: 62, left: 46 }),
      tooltip: tooltip({ trigger: "axis", valueFormatter: (v) => `${F.numero(v, { maximumFractionDigits: 1 })}%` }),
      legend: legenda({ top: "auto", bottom: 0 }),
      xAxis: eixoX({ type: "value", min: lista[0].n, max: lista.at(-1).n, minInterval: 1, name: t("av.volta"),
        nameLocation: "middle", nameGap: 26 }),
      yAxis: eixoY({ type: "value", scale: true, axisLabel: { color: C.muted, formatter: (v) => `${F.numero(v)}%` } }),
      series: NOMES.map((k, i) => ({
        name: t(`pneus.${k}`), type: "line", showSymbol: false, smooth: false, lineStyle: { width: 2 },
        itemStyle: { color: C.series[i] },
        data: lista.map((v) => [v.n, v.pneus[i][4]]),
        ...(i === 0 ? { markLine: { symbol: "none", silent: true, label: { show: false },
          lineStyle: { color: C.muted, type: "dashed" }, data: [{ xAxis: n }] } } : {}),
      })),
    };
  });
</script>

{#if volta}
  <div class="escolha">
    <button class="btn" disabled={pos <= 0} onclick={() => (escolhida = lista[pos - 1].n)} aria-label={t("pneus.anterior")}>‹</button>
    <strong>{t("pneus.volta", { n })}</strong>
    <button class="btn" disabled={pos >= lista.length - 1} onclick={() => (escolhida = lista[pos + 1].n)} aria-label={t("pneus.proxima")}>›</button>
    {#if lista.length > 2}
      <input type="range" min="0" max={lista.length - 1} value={pos} aria-label={t("pneus.volta", { n })}
        oninput={(e) => (escolhida = lista[+e.currentTarget.value].n)} />
    {/if}
    {#if volta.pit}<span class="etiqueta">{t("pneus.box")}</span>{/if}
  </div>

  <div class="carro" data-teste="pneus-volta">
    {#each [0, 1, 2, 3] as i}
      {@const p = volta.pneus[i]}
      <div class="info" class:direita={i % 2 === 1} style="grid-area: {['a', 'b', 'c', 'd'][i]}">
        <div class="nome">{t(`pneus.${NOMES[i]}`)}{#if ext && ext.diferenca >= 4 && ext.quente === i}<span class="marca quente">{t("pneus.mais_quente")}</span>{/if}{#if ext && ext.diferenca >= 4 && ext.frio === i}<span class="marca frio">{t("pneus.mais_frio")}</span>{/if}</div>
        <div class="temps">
          <span title={t("pneus.dentro")}>{t("pneus.dentro_c")} <b style:color={cor(p[0])}>{grau(p[0])}</b></span>
          <span title={t("pneus.meio")}>{t("pneus.meio_c")} <b style:color={cor(p[1])}>{grau(p[1])}</b></span>
          <span title={t("pneus.fora")}>{t("pneus.fora_c")} <b style:color={cor(p[2])}>{grau(p[2])}</b></span>
        </div>
        <div class="linha">
          {#if p[3] != null}<span>{F.numero(psi(p[3]), { minimumFractionDigits: 1, maximumFractionDigits: 1 })} psi</span>{/if}
          {#if p[4] != null}<span>{t("pneus.vida", { v: F.numero(p[4], { maximumFractionDigits: 0 }) })}</span>{/if}
          {#if p[5] != null}<span class="muted">{t("pneus.freio", { v: Math.round(p[5]) })}</span>{/if}
        </div>
      </div>
    {/each}
    <svg viewBox="0 0 150 264" class="desenho" style="grid-area: m" role="img" aria-label={t("pneus.titulo")}>
      <rect x="30" y="8" width="90" height="248" rx="34" fill="none" stroke={C.axis} stroke-width="2" />
      <rect x="52" y="96" width="46" height="62" rx="10" fill="none" stroke={C.axis} stroke-width="1.5" />
      <path d="M58 20 L75 8 L92 20" fill="none" stroke={C.axis} stroke-width="2" />
      {#each POS as [x, y], i}
        {#each faixas(i, volta.pneus[i]) as temp, k}
          <rect x={x + k * 13.33} y={y} width="13.33" height="64" fill={cor(temp)}
            rx={k === 0 || k === 2 ? 4 : 0} />
        {/each}
        <rect x={x} y={y} width="40" height="64" rx="4" fill="none" stroke={C.surface} stroke-width="1.5" />
      {/each}
    </svg>
  </div>

  <div class="muted legenda-cores">
    <span><i style:background={C.seq[1]}></i>{t("pneus.frio")}</span>
    <span><i style:background={C.seq[3]}></i>{t("pneus.morno")}</span>
    <span><i style:background={C.good}></i>{t("pneus.ok")}</span>
    <span><i style:background={C.warning}></i>{t("pneus.quente")}</span>
    <span><i style:background={C.critical}></i>{t("pneus.muito")}</span>
    {#if normal != null}<span class="nota">{t("pneus.normal", { v: Math.round(normal) })}</span>{/if}
  </div>

  {#if opVida}
    <h3 class="sub-titulo">{t("pneus.vida_titulo")}</h3>
    <Chart option={opVida} height={240} onclick={(e) => (escolhida = Array.isArray(e.value) ? e.value[0] : escolhida)} />
  {/if}
{/if}

<style>
  .escolha { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
  .escolha strong { min-width: 70px; text-align: center; }
  .escolha input[type="range"] { flex: 1; min-width: 160px; max-width: 360px; accent-color: var(--accent, #3987e5); }
  .etiqueta { font-size: 12px; padding: 2px 8px; border-radius: 6px; border: 1px solid var(--border); color: var(--text2); }
  .carro { display: grid; grid-template-columns: 1fr 170px 1fr; grid-template-areas: "a m b" "c m d"; gap: 8px 18px;
    align-items: center; max-width: 760px; margin: 0 auto; }
  .desenho { width: 150px; height: 264px; justify-self: center; }
  .info { text-align: right; }
  .info.direita { text-align: left; }
  .nome { font-weight: 600; margin-bottom: 4px; }
  .temps, .linha { display: flex; gap: 10px; flex-wrap: wrap; font-size: 13px; }
  .info:not(.direita) .temps, .info:not(.direita) .linha { justify-content: flex-end; }
  .temps b { font-variant-numeric: tabular-nums; }
  .linha { margin-top: 3px; color: var(--text2); }
  .marca { font-size: 11px; font-weight: 500; margin-left: 6px; padding: 1px 6px; border-radius: 5px; border: 1px solid var(--border); }
  .marca.quente { color: var(--warning, #fab219); }
  .marca.frio { color: #6da7ec; }
  .legenda-cores { display: flex; gap: 14px; flex-wrap: wrap; justify-content: center; font-size: 12px; margin-top: 12px; }
  .legenda-cores i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
  .legenda-cores .nota { flex-basis: 100%; text-align: center; }
  .sub-titulo { font-size: 14px; margin: 18px 0 4px; }
</style>
