<script>
  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Chart from "../lib/Chart.svelte";
  import Icon from "../lib/Icon.svelte";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "../lib/theme.js";
  import { t, lingua } from "../lib/i18n.svelte.js";

  let { ir } = $props();
  let opcoes = $state({ pistas: [], carros: [] });

  let filtro = $state({ pista_id: "", carro: "", periodo: "" });
  let e = $state(null);

  api("filtros").then((o) => (opcoes = o));
  $effect(() => {
    api("estatisticas", { ...filtro }).then((r) => (e = r));
  });

  const pct = (a, b) => (b ? `${Math.round((100 * a) / b)}%` : "—");
  const sinal = (v) => (v == null ? "—" : (Math.round(v) > 0 ? "+" : "") + Math.round(v));
  const media = (v) => (v == null ? "—" : "P" + Math.round(v));

  const rotSemana = (d) => (lingua.atual === "en" ? `${d.slice(5, 7)}/${d.slice(8, 10)}` : `${d.slice(8, 10)}/${d.slice(5, 7)}`);

  const PERIODOS = [["", "est.p.total"], ["semana", "est.p.semana"], ["mes", "est.p.mes"], ["ano", "est.p.ano"]];
  const passo = $derived(filtro.periodo === "semana" ? "dia" : filtro.periodo === "mes" ? "semana" : "mês");
  const serie = $derived(e ? (passo === "dia" ? e.dias : passo === "semana" ? e.semanas : e.evolucao) : []);
  const rotulos = $derived(serie.map((m) => (passo === "dia" ? rotSemana(m.periodo) : passo === "semana" ? t("est.sem", { dia: rotSemana(m.periodo) })
    : F.mes(m.periodo))));

  const opCorridas = $derived(serie.length ? {
    grid: grade({ top: 34 }), tooltip: tooltip({ trigger: "axis" }), legend: legenda(),
    xAxis: eixoX({ type: "category", data: rotulos }),
    yAxis: eixoY({ type: "value", minInterval: 1 }),
    series: [
      { type: "bar", name: t("est.corridas"), data: serie.map((m) => m.corridas), barMaxWidth: 28, itemStyle: { color: C.series[0], borderRadius: [4, 4, 0, 0] } },
      { type: "bar", name: t("ini.podios"), data: serie.map((m) => m.podios), barMaxWidth: 28, itemStyle: { color: C.series[2], borderRadius: [4, 4, 0, 0] } },
    ],
  } : null);

  const opMedia = $derived.by(() => {
    if (!serie.some((m) => m.media != null || m.quali != null)) return null;
    const todas = serie.flatMap((m) => [m.media, m.quali]).filter((v) => v != null).map((v) => Math.round(v));

    const pior = Math.min(Math.max(...todas), 15) + 1;
    const barra = (v, cor) => (v == null ? { value: null }
      : { value: Math.max(pior - Math.round(v), 0.5), pos: Math.round(v), itemStyle: { color: cor, borderRadius: [4, 4, 0, 0] } });
    const rotulo = { show: true, position: "top", color: C.text, fontWeight: 700, formatter: (p) => (p.data?.pos ? `P${p.data.pos}` : "") };
    return {
      grid: grade({ top: 40, left: 16 }), legend: legenda(),
      tooltip: tooltip({ trigger: "axis", formatter: (ps) => `${ps[0].axisValue}<br>` + ps.map((p) =>
        `${p.marker}${p.seriesName}: <b>${p.data?.pos ? "P" + p.data.pos : "—"}</b>`).join("<br>") }),
      xAxis: eixoX({ type: "category", data: rotulos }),
      yAxis: eixoY({ type: "value", show: false, max: pior }),
      series: [
        { type: "bar", name: t("sl.quali"), data: serie.map((m) => barra(m.quali, C.series[3])), barMaxWidth: 26, barGap: "20%", label: rotulo,
          itemStyle: { color: C.series[3] } },
        { type: "bar", name: t("est.resultado"), data: serie.map((m) => barra(m.media, C.series[0])), barMaxWidth: 26, label: rotulo,
          itemStyle: { color: C.series[0] } },
      ],
    };
  });

  const opChegadas = $derived(e && e.chegadas.length ? {
    grid: grade(), tooltip: tooltip({ trigger: "axis", valueFormatter: (v) => t(v === 1 ? "est.n_corrida" : "est.n_corridas", { n: v }) }),
    xAxis: eixoX({ type: "category", data: e.chegadas.map((c) => c.pos) }),
    yAxis: eixoY({ type: "value", minInterval: 1 }),
    series: [{ type: "bar", name: t("est.corridas"), barMaxWidth: 26,
      data: e.chegadas.map((c, i) => ({ value: c.n, itemStyle: { color: i < 3 && c.pos !== "P11+" && Number(c.pos.slice(1)) <= 3 ? C.series[2] : C.series[0], borderRadius: [4, 4, 0, 0] } })) }],
  } : null);

  function barrasDeitadas(lista, nome, cor) {
    if (!lista || !lista.length) return null;
    const l = lista.slice(0, 10);
    return {
      grid: grade({ left: 8, right: 26, top: 6, bottom: 6, containLabel: true }), tooltip: tooltip({ trigger: "axis" }),
      xAxis: eixoX({ type: "value", minInterval: 1, show: false }),
      yAxis: eixoY({ type: "category", data: l.map((x) => x[nome]).reverse(), splitLine: { show: false },
        axisLabel: { color: C.text2, width: 170, overflow: "truncate" } }),
      series: [{ type: "bar", name: t("est.corridas"), data: l.map((x) => x.n).reverse(), barMaxWidth: 16,
        label: { show: true, position: "right", color: C.muted }, itemStyle: { color: cor, borderRadius: [0, 4, 4, 0] } }],
    };
  }
  const opClasse = $derived(e ? barrasDeitadas(e.por_classe, "classe", C.series[0]) : null);
  const opPista = $derived(e ? barrasDeitadas(e.por_pista.map((x) => ({ ...x, nome: F.pista(x.nome) })), "nome", C.series[1]) : null);
  const opCarro = $derived(e ? barrasDeitadas(e.por_carro, "nome", C.series[3]) : null);
  const altura = (l) => Math.max(160, Math.min(10, l?.length || 0) * 30 + 20);
</script>
<div class="tela">

<div class="cabeca"><div><h1>{t("est.titulo")}</h1><div class="sub">{t("est.sub")}</div></div></div>

<div class="filtros">
  <select bind:value={filtro.pista_id} aria-label={t("tab.pista")}>
    <option value="">{t("hist.todas_pistas")}</option>
    {#each opcoes.pistas as p}<option value={p.pista_id}>{F.pista(p.pista)}</option>{/each}
  </select>
  <select bind:value={filtro.carro} aria-label={t("tab.carro")}>
    <option value="">{t("hist.todos_carros")}</option>
    {#each opcoes.carros as c}<option value={c.carro}>{c.carro}</option>{/each}
  </select>
  <div class="seletor periodo" role="tablist" aria-label={t("est.periodo")}>
    {#each PERIODOS as [v, k]}<button class:ativa={filtro.periodo === v} onclick={() => (filtro.periodo = v)}>{t(k)}</button>{/each}
  </div>
  {#if filtro.periodo}<span class="muted dica">{filtro.periodo === "semana" ? t("est.7dias") : filtro.periodo === "mes" ? t("est.30dias") : t("est.12meses")}</span>{/if}
</div>

{#if e}
  <div class="tiles cinco">
    <div class="tile"><div class="label"><Icon nome="bandeira" tamanho={13} />{t("est.corridas")}</div><div class="value">{e.corridas}</div>
      <div class="sub">{t(e.abandonos === 1 ? "est.abandono" : "est.abandonos", { n: e.abandonos })}</div></div>
    <div class="tile"><div class="label"><Icon nome="trofeu" tamanho={13} />{t("ini.vitorias")}</div><div class="value">{e.vitorias}</div>
      <div class="sub">{t("est.das_terminadas", { pct: pct(e.vitorias, e.terminadas) })}</div></div>
    <div class="tile"><div class="label"><Icon nome="podio" tamanho={13} />{t("ini.podios")}</div><div class="value">{e.podios}</div>
      <div class="sub">{t("est.das_terminadas", { pct: pct(e.podios, e.terminadas) })}</div></div>
    <div class="tile"><div class="label"><Icon nome="relogio" tamanho={13} />Poles</div><div class="value">{e.poles}</div>
      <div class="sub">{t("est.das_qualis", { pct: pct(e.poles, e.qualis) })}</div></div>
    <div class="tile"><div class="label"><Icon nome="raio" tamanho={13} />{t("ini.vmr")}</div><div class="value">{e.voltas_rapidas}</div>
      <div class="sub">{t("est.das_corridas", { pct: pct(e.voltas_rapidas, e.corridas) })}</div></div>
    <div class="tile"><div class="label"><Icon nome="volante" tamanho={13} />{t("ini.quali")}</div><div class="value">{media(e.media_quali)}</div>
      <div class="sub">{t(e.qualis === 1 ? "ini.quali_sub1" : "ini.quali_sub", { n: e.qualis })}</div></div>
    <div class="tile"><div class="label"><Icon nome="corridas" tamanho={13} />{t("ini.resultado")}</div><div class="value">{media(e.media_chegada)}</div>
      <div class="sub">{t("ini.resultado_sub")}</div></div>
    <div class="tile"><div class="label"><Icon nome="seta_cima" tamanho={13} />{t("ini.ganhas")}</div><div class="value">{sinal(e.ganho_medio)}</div>
      <div class="sub">{t("est.ganhas_sub")}</div></div>
    <div class="tile"><div class="label"><Icon nome="distancia" tamanho={13} />{t("est.distancia")}</div><div class="value">{F.numero(e.km)} km</div>
      <div class="sub">{t("est.n_voltas", { n: e.voltas })}</div></div>
    <div class="tile"><div class="label"><Icon nome="pistas" tamanho={13} />{t("menu.pistas")}</div><div class="value">{e.por_pista.length}</div>
      <div class="sub">{t(e.por_carro.length === 1 ? "est.n_carro" : "est.n_carros", { n: e.por_carro.length })}</div></div>
  </div>

  <div class="duas">
    {#if opCorridas}
      <div class="card">
        <h2>{t(`est.corridas_por.${passo}`)}</h2>
        <Chart option={opCorridas} height={240} />
      </div>
    {/if}
    {#if opMedia}<div class="card"><h2>{t(`est.media_por.${passo}`)} <span class="nota">{t("est.nota_barra")}</span></h2><Chart option={opMedia} height={240} /></div>{/if}
    {#if opChegadas}<div class="card"><h2>{t("est.onde_chega")}</h2><Chart option={opChegadas} height={240} /></div>{/if}
    {#if opClasse}<div class="card"><h2>{t("est.por_classe")}</h2><Chart option={opClasse} height={altura(e.por_classe)} /></div>{/if}
    {#if opPista}<div class="card"><h2>{t("est.por_pista")}</h2><Chart option={opPista} height={altura(e.por_pista)} /></div>{/if}
    {#if opCarro}<div class="card"><h2>{t("est.carros")}</h2><Chart option={opCarro} height={altura(e.por_carro)} /></div>{/if}
  </div>
{/if}
</div>

<style>
  .tiles.cinco { grid-template-columns: repeat(5, minmax(0, 1fr)); }
  @media (max-width: 1150px) { .tiles.cinco { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  .duas { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 14px; margin-top: 14px; align-items: start; }
  .titulo { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
  .titulo h2 { margin-bottom: 0; }
  .filtros { align-items: center; }
  .seletor.periodo { padding: 3px; } .seletor.periodo button { padding: 7px 14px; font-size: 13px; }
  .dica { font-size: 12px; }
  .nota { font-size: 11px; font-weight: 400; text-transform: none; letter-spacing: 0; color: var(--text-muted); margin-left: 8px; }
  .seletor { display: inline-flex; background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px; padding: 2px; }
  .seletor button { background: none; border: 0; padding: 4px 12px; border-radius: 7px; cursor: pointer; color: var(--text-secondary); font-size: 12.5px; }
  .seletor button.ativa { background: var(--surface-3); color: var(--text-primary); box-shadow: inset 0 -2px 0 var(--brand); }
</style>
