<script>
  import { api, comparacao, comparar } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Chart from "../lib/Chart.svelte";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "../lib/theme.js";
  import { t } from "../lib/i18n.svelte.js";
  import { tempoAcumulado, limitesSetores, deltaAcumulado } from "../lib/calculos.js";

  let { ir } = $props();
  let dados = $state([]);
  let pistas = $state([]);
  let pistaEscolhida = $state("");
  let sugestoes = $state([]);

  api("filtros").then((o) => (pistas = o.pistas));

  $effect(() => {
    const v = comparacao.voltas.map((x) => [...x]);
    api("comparar", v).then((r) => (dados = r));
  });

  $effect(() => {
    if (!pistaEscolhida && dados.length && pistas.length) pistaEscolhida = pistasDe(dados)[0] || "";
  });

  $effect(() => {
    if (pistaEscolhida) api("melhores_voltas", pistaEscolhida, null, 12).then((l) => (sugestoes = l));
  });

  function pistasDe(r) {
    return [...new Set(r.map((x) => pistas.find((p) => p.pista === x.pista)?.pista_id).filter(Boolean))];
  }

  const nome = (x) => `${t("cor.volta_n", { n: x.n })} · ${F.tempo(x.tempo)} · ${F.carroCurto(x.carro)} · ${F.dia(x.inicio)}`;
  const cor = (i) => C.series[i];

  const series = $derived(dados.map((x) => ({ x, mapa: tempoAcumulado(x.tracado) })));

  const limitesSetor = $derived(series.length ? limitesSetores(series[0].mapa, series[0].x.setores) : null);

  const textoSetores = $derived(limitesSetor
    ? limitesSetor.map((l, i) => `${t("mp.setor", { n: i + 1 })}: ${Math.round(l[0])}–${Math.round(l[1])} m`).join(" · ") : "");

  const dadosMarcasSetor = $derived(limitesSetor
    ? [limitesSetor[0][1], limitesSetor[1][1]].map((xAxis, i) => ({ xAxis, label: { formatter: t("mp.setor", { n: i + 2 }) } }))
    : []);
  const estiloMarcaSetor = { lineStyle: { type: "dashed", color: C.axis, opacity: 0.5 },
    label: { color: C.axis, fontSize: 10, position: "insideEndTop" } };

  function linha(campo, mult = 1) {
    return series.map((s, i) => ({
      name: nome(s.x), type: "line", showSymbol: false, lineStyle: { width: 2, color: cor(i) }, itemStyle: { color: cor(i) },
      data: [...s.mapa.entries()].map(([d, p]) => [d * 20, p[campo] * mult]),
    }));
  }

  const opVel = $derived(series.length ? {
    grid: grade({ top: 40 }), legend: legenda(), tooltip: tooltip({ trigger: "axis",
      valueFormatter: (v) => `${Math.round(v)} km/h` }),
    xAxis: eixoX({ type: "value", name: t("cmp.metros"), nameLocation: "middle", nameGap: 26 }),
    yAxis: eixoY({ type: "value", name: "km/h" }), dataZoom: [{ type: "inside" }],
    series: linha("v").map((s, i) => i === 0 && dadosMarcasSetor.length
      ? { ...s, markLine: { symbol: "none", silent: true, ...estiloMarcaSetor, data: dadosMarcasSetor } } : s),
  } : null);

  const opDelta = $derived.by(() => {
    if (series.length < 2) return null;
    const ref = series[0].mapa;
    const out = series.slice(1).map((s, k) => ({
      name: nome(s.x), type: "line", showSymbol: false, lineStyle: { width: 2, color: cor(k + 1) },
      itemStyle: { color: cor(k + 1) },
      data: deltaAcumulado(ref, s.mapa),
    }));
    return {
      grid: grade({ top: 40 }), legend: legenda(),
      tooltip: tooltip({ trigger: "axis", valueFormatter: (v) => `${F.delta(v)} s` }),
      xAxis: eixoX({ type: "value", name: t("cmp.metros"), nameLocation: "middle", nameGap: 26 }),
      yAxis: eixoY({ type: "value", name: t("cmp.eixo_delta", { n: series[0].x.n }) }),
      dataZoom: [{ type: "inside" }],
      series: out.map((s, i) => i === 0 ? { ...s, markLine: { symbol: "none", silent: true,
        data: [{ yAxis: 0, label: { show: false }, lineStyle: { color: C.axis, width: 1 } }, ...dadosMarcasSetor],
        lineStyle: estiloMarcaSetor.lineStyle, label: estiloMarcaSetor.label } } : s),
    };
  });

  const opPedal = (campo, titulo) => series.length ? {
    grid: grade({ top: 12, bottom: 30 }), tooltip: tooltip({ trigger: "axis", valueFormatter: (v) => `${Math.round(v)}%` }),
    xAxis: eixoX({ type: "value" }), yAxis: eixoY({ type: "value", min: 0, max: 100, name: titulo }),
    dataZoom: [{ type: "inside" }], series: linha(campo, 100),
  } : null;

  function tirar(i) {
    comparacao.voltas = comparacao.voltas.filter((_, k) => k !== i);
  }
</script>
<div class="tela">

<div class="cabeca"><div><h1>{t("menu.comparar")}</h1><div class="sub">{t("cmp.sub")}</div></div></div>

<div class="card">
  <h2>{t("cmp.na_comparacao")}</h2>
  {#if !comparacao.voltas.length}
    <div class="muted">{t("cmp.vazio")}</div>
  {/if}
  <div class="chips">
    {#each dados as x, i}
      <span class="chip"><span class="bolinha" style="background:{cor(i)}"></span>{nome(x)}
        <button aria-label={t("cmp.tirar")} onclick={() => tirar(i)}>✕</button></span>
    {/each}
  </div>
  <div class="filtros" style="margin-top: 12px; margin-bottom: 0">
    <select bind:value={pistaEscolhida} aria-label={t("tab.pista")}>
      <option value="">{t("cmp.escolha_pista")}</option>
      {#each pistas as p}<option value={p.pista_id}>{F.pista(p.pista)}</option>{/each}
    </select>
    {#if comparacao.voltas.length}<button class="btn" onclick={() => (comparacao.voltas = [])}>{t("hist.limpar")}</button>{/if}
  </div>
  {#if pistaEscolhida && sugestoes.length}
    <table style="margin-top: 10px">
      <thead><tr><th class="num">{t("cmp.melhores")}</th><th>{t("tab.carro")}</th><th>{t("cmp.sessao")}</th><th>{t("tab.quando")}</th><th></th></tr></thead>
      <tbody>
        {#each sugestoes as v}
          <tr><td class="num"><strong>{F.tempo(v.tempo)}</strong> <span class="muted">{t("cor.volta_min", { n: v.n })}</span></td>
            <td>{v.carro}</td><td>{F.tipo(v.tipo)}</td><td class="muted">{F.data(v.inicio)}</td>
            <td><button class="btn mini" disabled={comparacao.voltas.some((c) => c[0] === v.sessao && c[1] === v.n)}
              onclick={() => comparar(v.sessao, v.n)}>{t("cmp.comparar")}</button></td></tr>
        {/each}
      </tbody>
    </table>
  {:else if pistaEscolhida}
    <div class="muted" style="margin-top: 10px">{t("cmp.nenhuma")}</div>
  {/if}
</div>

{#if opVel}
  <div class="card" style="margin-top: 14px"><h2>{t("cmp.velocidade")}</h2>
    {#if textoSetores}<div class="muted setores">{textoSetores}</div>{/if}
    <Chart option={opVel} height={300} /></div>
{/if}
{#if opDelta}
  <div class="card" style="margin-top: 14px"><h2>{t("cmp.delta")}</h2>
    {#if textoSetores}<div class="muted setores">{textoSetores}</div>{/if}
    <Chart option={opDelta} height={260} /></div>
{/if}
{#if series.length}
  <div class="duas">
    <div class="card"><h2>{t("cmp.acelerador")}</h2><Chart option={opPedal("a", "%")} height={200} /></div>
    <div class="card"><h2>{t("cmp.freio")}</h2><Chart option={opPedal("f", "%")} height={200} /></div>
  </div>
{/if}
</div>

<style>
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .chip { display: inline-flex; align-items: center; gap: 8px; background: var(--surface-2); border: 1px solid var(--border);
          border-radius: 999px; padding: 4px 6px 4px 10px; }
  .chip button { background: none; border: 0; color: var(--text-muted); cursor: pointer; }
  .bolinha { width: 10px; height: 4px; border-radius: 2px; }
  .setores { font-size: 12px; margin-bottom: 6px; }
  .duas { display: grid; grid-template-columns: repeat(auto-fit, minmax(380px, 1fr)); gap: 14px; margin-top: 14px; }
  .btn.mini { padding: 2px 8px; font-size: 12px; }
</style>
