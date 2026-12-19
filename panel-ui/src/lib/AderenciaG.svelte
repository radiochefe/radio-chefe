<script>

  import Chart from "./Chart.svelte";
  import * as F from "./fmt.js";
  import { C, eixoX, eixoY, tooltip } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  import { forcasG, resumoAderencia } from "./aderencia.js";

  let { dados, cor, nome, janela = null } = $props();

  const listas = $derived(dados.map((x) => forcasG(x.tracado).filter((p) => !janela || (p.m >= janela[0] && p.m <= janela[1]))));
  const resumo = $derived(resumoAderencia(listas));
  const g = (v) => (v == null ? "—" : `${F.numero(v, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} g`);

  const op = $derived.by(() => {
    const maior = Math.max(1, ...listas.flat().map((p) => Math.max(Math.abs(p.lat), Math.abs(p.lon))));
    const R = Math.ceil(maior * 2) / 2;
    const circulo = (r) => Array.from({ length: 73 }, (_, k) => [r * Math.cos((k * Math.PI) / 36), r * Math.sin((k * Math.PI) / 36)]);
    const aneis = [];
    for (let r = 1; r <= R; r++) aneis.push({ type: "line", data: circulo(r), showSymbol: false, silent: true, z: 1,
      lineStyle: { color: C.axis, width: 1, type: r === Math.floor(R) ? "solid" : "dashed" }, tooltip: { show: false } });
    if (resumo.limite) aneis.push({ type: "line", data: circulo(resumo.limite), showSymbol: false, silent: true, z: 1,
      lineStyle: { color: C.muted, width: 1.5, type: "dotted" }, tooltip: { show: false } });
    const ticks = { formatter: (v) => F.numero(v), color: C.muted };
    return {
      animation: false,
      grid: { top: 16, bottom: 46, left: "center", width: 330, height: 330 },
      tooltip: tooltip({ trigger: "item", formatter: (p) => p.seriesIndex < aneis.length ? "" :
        `${p.marker}${p.seriesName}<br>${t("ader.dica", { lat: g(Math.abs(p.value[0])), lon: g(p.value[1]),
          m: F.numero(p.value[2], { maximumFractionDigits: 0 }) })}` }),
      xAxis: eixoX({ type: "value", min: -R, max: R, interval: 1, name: t("ader.eixo_x"), nameLocation: "middle", nameGap: 26,
        axisLabel: ticks, splitLine: { show: false } }),
      yAxis: eixoY({ type: "value", min: -R, max: R, interval: 1, name: t("ader.eixo_y"), nameLocation: "middle", nameGap: 30,
        axisLabel: ticks, splitLine: { show: false } }),
      series: [...aneis, ...listas.map((l, i) => ({
        name: nome(dados[i]), type: "scatter", symbolSize: 5, z: 3, itemStyle: { color: cor(i), opacity: 0.7 },
        data: l.map((p) => [p.lat, p.lon, p.m]),
      }))],
    };
  });
</script>

{#if listas.some((l) => l.length >= 5)}
  <Chart option={op} height={400} />
  <div class="tabela" data-teste="aderencia">
    <div class="linha cab"><span></span><span>{t("ader.freada")}</span><span>{t("ader.curva")}</span><span>{t("ader.perto")}</span></div>
    {#each dados as x, i}
      {@const r = resumo.voltas[i]}
      <div class="linha">
        <span class="quem"><i style:background={cor(i)}></i>{nome(x)}</span>
        <span>{g(r.freada)}</span><span>{g(r.curva)}</span>
        <span>{r.perto == null ? "—" : `${Math.round(r.perto * 100)}%`}</span>
      </div>
    {/each}
  </div>
  <div class="muted nota">{t("ader.nota", { g: g(resumo.limite) })}</div>
{:else}
  <div class="muted">{t("ader.sem")}</div>
{/if}

<style>
  .tabela { display: grid; gap: 4px; max-width: 760px; margin: 6px auto 0; font-size: 13px; }
  .linha { display: grid; grid-template-columns: 1fr 120px 120px 150px; gap: 10px; align-items: center; }
  .linha span:not(.quem) { text-align: center; font-variant-numeric: tabular-nums; }
  .cab { color: var(--muted); font-size: 12px; }
  .quem i { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 8px; vertical-align: -1px; }
  .nota { text-align: center; font-size: 12px; margin-top: 10px; }
</style>
