<script>
  import { api } from "../lib/api.svelte.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import * as F from "../lib/fmt.js";
  import Chart from "../lib/Chart.svelte";
  import Icon from "../lib/Icon.svelte";
  import EvolucaoPista from "../lib/EvolucaoPista.svelte";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "../lib/theme.js";
  import * as P from "../lib/periodo.js";
  import { t, lingua } from "../lib/i18n.svelte.js";

  let { ir, inicial = {}, guardar = () => {} } = $props();
  let opcoes = $state({ pistas: [], carros: [], ligas: [] });

  let filtro = $state({ pista_id: "", carro: "", periodo: "", ref: "", modo: "", camp: "", ...(inicial.filtro || {}) });
  $effect(() => guardar({ filtro: { ...filtro } }));
  let e = $state(null);

  api("filtros").then((o) => {
    opcoes = o;

    const vale = (o.ligas || []).flatMap((l) => [`liga:${l.id}`, ...l.camps.map((c) => c.id)]);
    if (filtro.camp && filtro.camp !== "todos" && !vale.includes(filtro.camp)) filtro.camp = "";
  });
  let pedido = 0;
  $effect(() => {
    const n = ++pedido;
    api("estatisticas", { ...filtro }).then((r) => { if (n === pedido) e = r; });
  });

  const sinal = (v) => (v == null ? "—" : (Math.round(v) > 0 ? "+" : "") + Math.round(v));
  const media = (v) => (v == null ? "—" : "P" + Math.round(v));

  const MODOS = [["", "est.m.todas"], ["online", "est.m.online"], ["offline", "est.m.ia"]];
  const PERIODOS = [["", "est.p.total"], ["ano", "est.p.ano"], ["mes", "est.p.mes"], ["semana", "est.p.semana"]];

  const PASSO = { semana: "dia", mes: "semana" };
  const passo = $derived(PASSO[e?.periodo] || "mês");
  const serie = $derived(e?.serie || []);
  const lista = (k) => t(k).split(",");
  const diaMes = (iso) => (lingua.atual === "en" ? `${Number(iso.slice(5, 7))}/${Number(iso.slice(8))}` : `${Number(iso.slice(8))}/${Number(iso.slice(5, 7))}`);

  const viraAno = (s) => s.de.slice(0, 4) !== s.ate.slice(0, 4);
  const comAno = (iso) => `${diaMes(iso)}/${iso.slice(2, 4)}`;
  const faixa = (s) => viraAno(s) ? t("est.faixa", { de: comAno(s.de), ate: comAno(s.ate) }) : (s.de === s.ate ? diaMes(s.de) : t("est.faixa", { de: diaMes(s.de), ate: diaMes(s.ate) }));
  const rotulos = $derived(serie.map((m, i) => (passo === "dia" ? `${(viraAno({ de: serie[0].de, ate: serie[6].de }) ? comAno : diaMes)(m.de)}\n${lista("est.dias_semana")[i]}`
    : passo === "semana" ? `${t("est.semana_n", { n: i + 1 })}\n${faixa(m)}` : F.mes(m.de.slice(0, 7)))));

  const meses = $derived(passo === "mês" && serie.length ? P.eixoDosMeses(serie.map((m) => m.de.slice(0, 7))) : null);
  const eixoTempo = () => eixoX({ type: "category", data: rotulos,
    ...(meses?.centro ? { name: meses.centro, nameLocation: "middle", nameGap: 32, nameTextStyle: { color: C.text2, fontSize: 13, fontWeight: 600 } } : {}),
    axisLabel: { color: C.text2, lineHeight: 17, interval: meses ? (i) => meses.aparece[i] : 0,
      ...(meses ? { formatter: (v, i) => v.split(" ")[0] + (meses.ano[i] ? `\n${meses.ano[i]}` : "") } : {}) } });
  const pe = $derived(meses?.centro ? { bottom: 52 } : {});

  const ref = $derived(filtro.ref || e?.hoje || "");
  const anos = $derived(e ? P.anos(e.primeira, e.hoje) : []);
  const pode = (n) => P.pode(filtro.periodo, P.andar(filtro.periodo, ref, n), e.primeira, e.hoje);
  const andar = (n) => (filtro.ref = P.prender(P.andar(filtro.periodo, ref, n), e.primeira, e.hoje));
  const trocarPeriodo = (v) => { filtro.ref = P.aoTrocar(filtro.periodo, v, ref, e?.primeira || "", e?.hoje || ""); filtro.periodo = v; };
  const irMes = (ano, mes) => (filtro.ref = P.noMes(ano, mes, e.primeira, e.hoje));

  const inteira = (s) => { const [de, ate] = P.limites("semana", s.de); return { de, ate }; };

  const nota = $derived.by(() => {
    if (!e || !serie.length) return "";
    const mesDe = (iso) => lista("est.meses")[Number(iso.slice(5, 7)) - 1];
    if (e.periodo === "mes") return t("est.nota_mes", { mes: mesDe(serie[0].de) });
    const [a, b] = [serie[0].de, serie.at(-1).ate];
    return e.periodo === "semana" && a.slice(0, 7) !== b.slice(0, 7) ? t("est.nota_vira", { a: mesDe(a), b: mesDe(b) }) : "";
  });

  const opCorridas = $derived(serie.length ? {
    grid: grade({ top: 34, ...pe }), tooltip: tooltip({ trigger: "axis" }), legend: legenda(),
    xAxis: eixoTempo(),
    yAxis: eixoY({ type: "value", minInterval: 1 }),
    series: [
      { type: "bar", name: t("est.corridas"), data: serie.map((m) => m.corridas), barMaxWidth: 28, itemStyle: { color: C.series[0], borderRadius: [4, 4, 0, 0] } },
      { type: "bar", name: t("ini.podios"), data: serie.map((m) => m.podios), barMaxWidth: 28, itemStyle: { color: C.series[2], borderRadius: [4, 4, 0, 0] } },
    ],
  } : null);

  const opMedia = $derived.by(() => {
    if (!serie.length) return null;
    const todas = serie.flatMap((m) => [m.media, m.quali]).filter((v) => v != null).map((v) => Math.round(v));

    const pior = Math.min(Math.max(1, ...todas), 15) + 1;
    const barra = (v, cor) => (v == null ? { value: null }
      : { value: Math.max(pior - Math.round(v), 0.5), pos: Math.round(v), itemStyle: { color: cor, borderRadius: [4, 4, 0, 0] } });
    const rotulo = { show: true, position: "top", color: C.text, fontWeight: 700, formatter: (p) => (p.data?.pos ? `P${p.data.pos}` : "") };
    return {
      grid: grade({ top: 40, left: 16, ...pe }), legend: legenda(),
      tooltip: tooltip({ trigger: "axis", formatter: (ps) => `${ps[0].axisValue.replace("\n", " · ")}<br>` + ps.map((p) =>
        `${p.marker}${p.seriesName}: <b>${p.data?.pos ? "P" + p.data.pos : "—"}</b>`).join("<br>") }),
      xAxis: eixoTempo(),
      yAxis: eixoY({ type: "value", show: false, max: pior }),
      series: [
        { type: "bar", name: t("sl.quali"), data: serie.map((m) => barra(m.quali, C.series[3])), barMaxWidth: 26, barGap: "20%", label: rotulo,
          itemStyle: { color: C.series[3] } },
        { type: "bar", name: t("est.resultado"), data: serie.map((m) => barra(m.media, C.series[0])), barMaxWidth: 26, label: rotulo,
          itemStyle: { color: C.series[0] } },
      ],
    };
  });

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
  const opCarro = $derived(e ? barrasDeitadas(e.por_carro, "nome", C.series[3]) : null);
  const altura = (l) => Math.max(160, Math.min(10, l?.length || 0) * 30 + 20);

</script>
<div class="tela">

<div class="cabeca"><div><h1>{t(`est.titulo${filtro.modo ? "." + filtro.modo : ""}`)}{#if filtro.modo === "offline"}<small class="contra">{t("est.contra_ia")}</small>{/if}</h1><div class="sub">{t("est.sub")}</div></div></div>

<div class="fixos">
<div class="filtros">
  <select bind:value={filtro.pista_id} aria-label={t("tab.pista")}>
    <option value="">{t("hist.todas_pistas")}</option>
    {#each opcoes.pistas as p}<option value={p.pista_id}>{F.pista(p.pista)}</option>{/each}
  </select>
  <select bind:value={filtro.carro} aria-label={t("tab.carro")}>
    <option value="">{t("hist.todos_carros")}</option>
    {#each opcoes.carros as c}<option value={c.carro}>{c.carro}</option>{/each}
  </select>
  {#if opcoes.ligas?.length}<select bind:value={filtro.camp} aria-label={t("est.camp")} data-teste="est-camp">
    <option value="">{t("est.camp_nao")}</option>
    <option value="todos">{t("est.camp_todos")}</option>
    {#each opcoes.ligas as l (l.id)}<optgroup label={l.nome || t("est.camp_sem_liga")}>
      {#if l.id && l.camps.length > 1}<option value={`liga:${l.id}`}>{t("est.camp_liga", { nome: l.nome })}</option>{/if}
      {#each l.camps as c (c.id)}<option value={c.id}>{c.nome}</option>{/each}</optgroup>{/each}
  </select>{/if}
  <div class="seletor periodo modo" role="tablist" aria-label={t("est.modo")}>
    {#each MODOS as [v, k]}<button class:ativa={filtro.modo === v} onclick={() => (filtro.modo = v)}>{t(k)}</button>{/each}
  </div>
  <div class="seletor periodo" role="tablist" aria-label={t("est.periodo")}>
    {#each PERIODOS as [v, k]}<button class:ativa={filtro.periodo === v} onclick={() => trocarPeriodo(v)}>{t(k)}</button>{/each}
  </div>
</div>

{#if e && filtro.periodo}
  <div class="quando">
    <button class="seta" onclick={() => andar(-1)} disabled={!pode(-1)} aria-label={t("est.anterior")}>‹</button>
    {#if filtro.periodo !== "ano"}
      <select class="mes" value={Number(ref.slice(5, 7))} onchange={(ev) => irMes(Number(ref.slice(0, 4)), Number(ev.target.value))} aria-label={t("est.p.mes")}>
        {#each lista("est.meses") as m, i}<option value={i + 1} disabled={!P.pode("mes", `${ref.slice(0, 4)}-${String(i + 1).padStart(2, "0")}-01`, e.primeira, e.hoje)}>{m}</option>{/each}
      </select>
    {/if}
    <select class="ano" value={Number(ref.slice(0, 4))} onchange={(ev) => irMes(Number(ev.target.value), Number(ref.slice(5, 7)))} aria-label={t("est.p.ano")}>
      {#each anos as a}<option value={a}>{a}</option>{/each}
    </select>
    <button class="seta" onclick={() => andar(1)} disabled={!pode(1)} aria-label={t("est.proximo")}>›</button>
    {#if filtro.periodo === "semana"}
      <div class="semanas">
        {#each P.semanasDoMes(ref) as s, i}
          <button class:ativa={s.de <= ref && ref <= s.ate} disabled={s.de > e.hoje} onclick={() => (filtro.ref = s.de)}>
            {t("est.semana_n", { n: i + 1 })}<small>{faixa(inteira(s))}</small></button>
        {/each}
      </div>
    {/if}
  </div>
{/if}
</div>

{#if !e}
  <Esqueleto tipo="estatisticas" />
{:else}
  <div class="tiles cinco">
    <div class="tile"><div class="label"><Icon nome="bandeira" tamanho={13} />{t("est.corridas")}</div><div class="value">{e.corridas}</div>
      <div class="sub">{t(e.abandonos === 1 ? "est.abandono" : "est.abandonos", { n: e.abandonos })}</div></div>
    <div class="tile"><div class="label"><Icon nome="trofeu" tamanho={13} />{t("ini.vitorias")}</div><div class="value">{e.vitorias}</div>
      <div class="sub">{t("est.das_corridas", { pct: F.pct(e.vitorias, e.corridas) })}</div></div>
    <div class="tile"><div class="label"><Icon nome="podio" tamanho={13} />{t("ini.podios")}</div><div class="value">{e.podios}</div>
      <div class="sub">{t("est.das_corridas", { pct: F.pct(e.podios, e.corridas) })}</div></div>
    <div class="tile"><div class="label"><Icon nome="relogio" tamanho={13} />Poles</div><div class="value">{e.poles}</div>
      <div class="sub">{t("est.das_qualis", { pct: F.pct(e.poles, e.qualis_pole) })}</div></div>
    <div class="tile"><div class="label"><Icon nome="raio" tamanho={13} />{t("ini.vmr")}</div><div class="value">{e.voltas_rapidas}</div>
      <div class="sub">{t("est.das_corridas", { pct: F.pct(e.voltas_rapidas, e.corridas) })}</div></div>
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

  {#if e.periodo && !e.corridas}<p class="muted vazio">{t("est.vazio")}</p>{/if}
  <div class="duas">
    {#if opCorridas}
      <div class="card larga">
        <h2>{t(`est.corridas_por.${passo}`)} {#if nota}<span class="nota">{nota}</span>{/if}</h2>
        <Chart option={opCorridas} height={270} />
      </div>
    {/if}
    {#if opMedia}<div class="card larga"><h2>{t(`est.media_por.${passo}`)} <span class="nota">{t("est.nota_barra")}</span></h2><Chart option={opMedia} height={270} /></div>{/if}
    {#if opClasse}<div class="card"><h2>{t("est.por_classe")}</h2><Chart option={opClasse} height={altura(e.por_classe)} /></div>{/if}
    {#if opCarro}<div class="card"><h2>{t("est.carros")}</h2><Chart option={opCarro} height={altura(e.por_carro)} /></div>{/if}
  </div>
  {#if e.evolucao?.length}
    <div class="card evolucao"><h2>{t("est.evo.titulo")} <span class="nota">{t("est.evo.sub")}</span></h2>
      <EvolucaoPista cartoes={e.evolucao} /></div>
  {/if}
{/if}
</div>

<style>
  .contra { margin-left: 10px; font-size: 15px; font-weight: 500; letter-spacing: 0; color: var(--text-muted); }
  .tiles.cinco { grid-template-columns: repeat(5, minmax(0, 1fr)); }
  @media (max-width: 1150px) { .tiles.cinco { grid-template-columns: repeat(3, minmax(0, 1fr)); } }
  .duas { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 14px; margin-top: 14px; align-items: start; }
  .titulo { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
  .titulo h2 { margin-bottom: 0; }
  .filtros { align-items: center; }
  .seletor.periodo { padding: 3px; } .seletor.periodo button { padding: 7px 14px; font-size: 13px; }
  .larga { grid-column: 1 / -1; }
  .vazio { margin: 14px 0 0; }
  .quando { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 0 0 14px; }
  .quando .seta { width: 34px; height: 34px; border-radius: 9px; border: 1px solid var(--border); background: var(--surface-2);
    color: var(--text-primary); font-size: 20px; line-height: 1; cursor: pointer; }
  .quando button:disabled { opacity: .35; cursor: default; }
  .semanas { display: flex; flex-wrap: wrap; gap: 6px; margin-left: 8px; }
  .semanas button { display: flex; flex-direction: column; align-items: center; gap: 1px; padding: 5px 12px; border-radius: 9px;
    border: 1px solid var(--border); background: var(--surface-2); color: var(--text-primary); font-size: 12.5px; cursor: pointer; }
  .semanas small { font-size: 11px; color: var(--text-muted); }
  .semanas button.ativa { background: var(--surface-3); box-shadow: inset 0 -2px 0 var(--brand); }
  .nota { font-size: 11px; font-weight: 400; text-transform: none; letter-spacing: 0; color: var(--text-muted); margin-left: 8px; }
  .seletor { display: inline-flex; background: var(--surface-2); border: 1px solid var(--border); border-radius: 9px; padding: 2px; }
  .seletor button { background: none; border: 0; padding: 4px 12px; border-radius: 7px; cursor: pointer; color: var(--text-secondary); font-size: 12.5px; }
  .seletor button.ativa { background: var(--surface-3); color: var(--text-primary); box-shadow: inset 0 -2px 0 var(--brand); }
  .evolucao { margin-top: 14px; }
  .fixos { padding-bottom: 0; }
</style>
