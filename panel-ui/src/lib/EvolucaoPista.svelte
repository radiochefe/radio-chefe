<script>

  import * as F from "./fmt.js";
  import Chart from "./Chart.svelte";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "./theme.js";
  import { t } from "./i18n.svelte.js";

  let { cartoes = [], mostrarCartoes = true } = $props();

  let escolhido = $state("");
  const chaveEvo = (c) => `${c.pista_id}|${c.carro}`;
  const evoAtual = $derived(cartoes.find((c) => chaveEvo(c) === escolhido) || cartoes[0]);
  const segundos = (v) => F.numero(v, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

  function minilinha(c) {
    const r = c.sessoes.map((p) => p.recorde), n = r.length, alto = Math.max(...r), baixo = Math.min(...r);
    const x = (i) => (i / n) * 100, y = (v) => (alto === baixo ? 12 : 3 + ((alto - v) / (alto - baixo)) * 18);

    return r.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)} ${x(i + 1).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  }
  const FORMAS = { treino: "circle", dia_teste: "emptyCircle", classificacao: "rect", corrida: "triangle", time_attack: "diamond" };
  const CORES_TIPO = () => ({ treino: C.series[1], dia_teste: C.series[6], classificacao: C.series[3], corrida: C.series[2], time_attack: C.series[4] });

  const tempoEixo = (v) => F.tempo(v).slice(0, -2);
  const opEvolucao = $derived.by(() => {
    const c = evoAtual;
    if (!c) return null;
    const cor = CORES_TIPO();

    const n = c.sessoes.length;
    const tipos = Object.keys(FORMAS).filter((k) => c.sessoes.some((p) => p.tipo === k));
    const ultimo = c.sessoes.at(-1);
    return {
      grid: grade({ top: 14, left: 64, right: 24, bottom: 72 }),
      legend: legenda({ top: undefined, bottom: 0, itemWidth: 11, itemHeight: 11 }),
      tooltip: tooltip({ trigger: "item", formatter: (p) => {
        const s = p.data?.s;
        if (!s) return "";
        return `${F.data(s.inicio)} · ${F.tipo(s.tipo)}<br>${t("est.evo.melhor")}: <b>${F.tempo(s.melhor)}</b><br>${t("est.evo.recorde")}: ${F.tempo(s.recorde)}`;
      } }),
      xAxis: eixoX({ type: "value", name: t("est.evo.eixo"), nameLocation: "middle", nameGap: 30, min: 0.5, max: n + 0.5,
        minInterval: 1, axisLabel: { color: C.muted, hideOverlap: true, formatter: (v) => (Number.isInteger(v) ? String(v) : "") } }),
      yAxis: eixoY({ type: "value", scale: true, inverse: false, axisLabel: { color: C.muted, formatter: tempoEixo } }),
      series: [
        { type: "line", name: t("est.evo.recorde"), step: "end", symbol: "none", z: 2,
          lineStyle: { color: C.series[0], width: 2.5 }, itemStyle: { color: C.series[0] },
          data: [[0.5, c.sessoes[0].recorde], ...c.sessoes.map((p, i) => [i + 1, p.recorde]), [n + 0.5, ultimo.recorde]] },
        ...tipos.map((k) => ({ type: "scatter", name: F.tipo(k), symbol: FORMAS[k], symbolSize: k === "corrida" ? 12 : 10, z: 3,
          itemStyle: { color: cor[k], borderColor: cor[k], borderWidth: k === "dia_teste" ? 2 : 0 },
          data: c.sessoes.filter((p) => p.tipo === k).map((p) => ({ value: [c.sessoes.indexOf(p) + 1, p.melhor], s: p })) })),
      ],
    };
  });

  const outrosCarros = $derived(evoAtual ? cartoes.filter((c) => c.pista_id === evoAtual.pista_id) : []);
</script>

  {#if evoAtual}
    <div class="evolucao">
      {#if mostrarCartoes}<div class="cartoes">
        {#each cartoes as c (chaveEvo(c))}
          <button class="cartao" class:ativo={chaveEvo(c) === chaveEvo(evoAtual)} onclick={() => (escolhido = chaveEvo(c))}>
            <span class="pista">{F.pista(c.pista)}</span>
            <span class="carro">{c.carro}</span>
            <span class="linha"><b class="tempo">{F.tempo(c.recorde)}</b>
              <span class="caiu" class:zero={c.caiu < 0.05}>{c.caiu >= 0.05 ? t("est.evo.caiu", { s: segundos(c.caiu) }) : t("est.evo.igual")}</span></span>
            <svg viewBox="0 0 100 24" preserveAspectRatio="none" aria-hidden="true"><polyline points={minilinha(c)} style:stroke={C.series[0]} /></svg>
            <span class="n">{t("est.evo.sessoes", { n: c.sessoes.length })}</span>
          </button>
        {/each}
      </div>{/if}
      <div class="escolhido"><b>{F.pista(evoAtual.pista)}</b> · {evoAtual.carro}</div>
      {#if outrosCarros.length > 1}

        <div class="carros" role="group" aria-label={t("est.evo.carros")}><span>{t("est.evo.carros")}</span>
          {#each outrosCarros as c (chaveEvo(c))}
            <button class:ativa={chaveEvo(c) === chaveEvo(evoAtual)} onclick={() => (escolhido = chaveEvo(c))}>{c.carro}</button>
          {/each}
        </div>
      {/if}
      <Chart option={opEvolucao} height={320} />
    </div>
  {/if}

<style>
  .cartoes { display: grid; grid-template-columns: repeat(auto-fill, minmax(210px, 1fr)); gap: 10px; max-height: 360px; overflow-y: auto; padding: 2px; }
  .cartao { display: flex; flex-direction: column; gap: 3px; text-align: left; padding: 10px 12px; border-radius: 10px; cursor: pointer;
    border: 1px solid var(--border); background: var(--surface-2); color: var(--text-primary); font: inherit; }
  .cartao.ativo { background: var(--surface-3); box-shadow: inset 0 -2px 0 var(--brand); }
  .cartao .pista { font-weight: 600; font-size: 13.5px; }
  .cartao .carro, .cartao .n { font-size: 12px; color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .cartao .linha { display: flex; align-items: baseline; gap: 8px; flex-wrap: wrap; margin-top: 2px; }
  .cartao .tempo { font-size: 17px; font-variant-numeric: tabular-nums; }
  .cartao .caiu { font-size: 12px; color: var(--good-text); font-weight: 600; }
  .cartao .caiu.zero { color: var(--text-muted); font-weight: 400; }
  .cartao svg { width: 100%; height: 24px; }
  .cartao polyline { fill: none; stroke-width: 1.8; vector-effect: non-scaling-stroke; }
  .escolhido { margin: 14px 0 4px; font-size: 13px; color: var(--text-secondary); }
  .carros { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 4px 0 2px; font-size: 12px; color: var(--text-muted); }
  .carros span { margin-right: 4px; }
  .carros button { padding: 4px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface-2);
    color: var(--text-secondary); font: inherit; font-size: 12.5px; cursor: pointer; }
  .carros button.ativa { background: var(--surface-3); color: var(--text-primary); box-shadow: inset 0 -2px 0 var(--brand); }
</style>
