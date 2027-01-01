<script>

  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Chart from "../lib/Chart.svelte";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import { numerosDaCorrida, mesmosPilotos } from "../lib/analise.js";
  import { C, eixoX, eixoY, tooltip, grade } from "../lib/theme.js";
  import { t } from "../lib/i18n.svelte.js";

  let { a, voltar, inicial = {}, guardar = () => {} } = $props();
  let da = $state(null), db = $state(null), lista = $state(null);
  let outra = $state(inicial.outra ?? "");
  const LARANJA = "#e8833a";
  const cores = $derived([C.series[0], LARANJA]);

  let principal = $state(inicial.principal ?? a ?? ""), corridas = $state(null);
  $effect(() => guardar({ principal, outra }));
  api("corridas", { tipo: "corrida" }).then((l) => {
    corridas = l.filter((s) => !s.compactada && s.voltas > 1);
    if (!principal) principal = (corridas.find((s) => corridas.some((x) => x.id !== s.id && x.pista_id === s.pista_id)) || corridas[0])?.id ?? "";
    if (principal) abrir();
    else lista = [];
  });

  async function abrir() {
    const id = principal, r = await api("corrida", id);
    if (id !== principal) return;
    da = r;
    lista = corridas.filter((s) => s.id !== id);
    if (!lista.some((s) => s.id === outra)) {
      const longe = (s) => Math.abs(new Date(s.inicio) - new Date(r.sessao.inicio));
      const boas = lista.filter((s) => s.pista_id === r.sessao.pista_id);
      const iguais = boas.filter((s) => s.carro === r.sessao.carro);
      outra = (iguais.length ? iguais : boas).sort((x, y) => longe(x) - longe(y))[0]?.id ?? "";
    }
  }
  let pedido = 0;
  $effect(() => {
    const id = outra, n = ++pedido;
    db = null;
    if (id) api("corrida", id).then((r) => { if (n === pedido) db = r; });
  });
  const daPista = $derived((lista || []).filter((s) => s.pista_id === da?.sessao.pista_id));
  const deFora = $derived((lista || []).filter((s) => s.pista_id !== da?.sessao.pista_id));

  const par = $derived(da && db ? [da, db].sort((x, y) => (x.sessao.inicio < y.sessao.inicio ? -1 : 1)) : null);
  const nums = $derived(par?.map(numerosDaCorrida));
  const mesma = $derived(!!par && par[0].sessao.pista_id === par[1].sessao.pista_id);
  const comparavel = $derived(mesma && par[0].sessao.classe === par[1].sessao.classe);
  const UMA = { minimumFractionDigits: 1, maximumFractionDigits: 1 }, DUAS = { minimumFractionDigits: 2, maximumFractionDigits: 2 };
  const com = (x, op, u, antes = "") => (x == null ? "—" : `${antes}${F.numero(x, op)} ${u}`);

  const linhas = $derived.by(() => {
    if (!nums) return [];
    const [x, y] = nums;
    const fim = (n) => `${F.pos(n.largada)} → ${n.abandono ? t("cc.abandono") : F.pos(n.chegada)}`;
    const l = (chave, f, campo, vale = true) => [t(`cc.${chave}`), f(x[campo]), f(y[campo]), vale && x[campo] != null && y[campo] != null ? x[campo] - y[campo] : 0];
    const cabe = comparavel;
    return [
      [t("cc.largou_chegou"), fim(x), fim(y), x.chegada && y.chegada ? x.chegada - y.chegada : 0],
      l("lider", (v) => com(v, UMA, "s"), "lider"), l("melhor", F.tempo, "melhor", cabe), ...(x.molhado || y.molhado ? [l("seco", F.tempo, "seco", cabe), l("molhado", F.tempo, "molhado", cabe)] : [l("ritmo", F.tempo, "seco", cabe)]),
      l("varia", (v) => com(v, DUAS, "s", "±"), "varia", cabe), l("box", (v) => com(v, { maximumFractionDigits: 0 }, "s"), "box", mesma),
      l("anuladas", (v) => v, "anuladas"), l("punicoes", (v) => v, "punicoes"), l("danos", (v) => v, "danos"),
      l("consumo", (v) => com(v, DUAS, "L"), "consumo", false),
    ];
  });
  const choveu = $derived(!!nums?.some((n) => n.molhado));
  const nomeC = (i) => t(i ? "cc.corrida2" : "cc.corrida1");

  const eixoVolta = $derived(par ? eixoX({ type: "value", name: t("cor.eixo_volta"), nameLocation: "middle", nameGap: 26, minInterval: 1, min: 1,
    max: Math.max(...par.map((d) => d.voltas.at(-1)?.n || 1)) }) : null);
  const dica = (f) => tooltip({ trigger: "axis", formatter: (ps) => `<b>${t("cor.volta_n", { n: ps[0].value[0] })}</b><br>${ps
    .map((p) => `${p.marker}${p.seriesName}: <b>${f(p.data)}</b>${p.data.pit ? ` · ${t("cor.box")}` : ""}`).join("<br>")}` });
  const opTempos = $derived.by(() => {
    if (!par) return null;
    const teto = Math.max(...nums.flatMap((n) => [n.seco || 0, n.molhado || 0])) * 1.08;
    if (!teto) return null;
    return { grid: grade({ left: 64 }), tooltip: dica((d) => F.tempo(d.real)), xAxis: eixoVolta,
      yAxis: eixoY({ type: "value", scale: true, max: teto, axisLabel: { color: C.muted, formatter: (v) => F.tempo(v).replace(/\.\d+$/, "") } }),
      series: par.map((d, i) => ({ type: "line", name: nomeC(i), showSymbol: true, lineStyle: { width: 2.2, color: cores[i] }, itemStyle: { color: cores[i] },
        data: d.voltas.filter((v) => v.tempo > 0).map((v) => ({ value: [v.n, Math.min(v.tempo, teto)], real: v.tempo, pit: v.pit, symbol: "circle",
          symbolSize: v.pit ? 11 : 6, itemStyle: v.pit ? { color: C.surface, borderColor: cores[i], borderWidth: 2 } : { color: cores[i] } })),
        markLine: !choveu && nums[i].seco ? { symbol: "none", silent: true, label: { show: false }, data: [{ yAxis: nums[i].seco }],
          lineStyle: { color: cores[i], type: "dashed", width: 1.3, opacity: 0.8 } } : undefined })) };
  });
  const opPosicoes = $derived.by(() => {
    if (!par) return null;
    const campo = (d) => (d.sessao.multiclasse && d.voltas.some((v) => v.posicao_classe) ? "posicao_classe" : "posicao");
    const pts = par.map((d) => d.voltas.filter((v) => v[campo(d)]).map((v) => ({ value: [v.n, v[campo(d)]], pit: v.pit })));
    if (pts.some((p) => p.length < 2)) return null;
    return { grid: grade(), tooltip: dica((d) => `P${d.value[1]}`), xAxis: eixoVolta,
      yAxis: eixoY({ type: "value", inverse: true, min: 1, max: Math.max(...pts.flat().map((p) => p.value[1]), 3), minInterval: 1,
        axisLabel: { color: C.muted, formatter: (v) => `P${v}` } }),
      series: pts.map((data, i) => ({ type: "line", name: nomeC(i), data, symbol: "circle", symbolSize: 5, lineStyle: { width: 2.2, color: cores[i] }, itemStyle: { color: cores[i] } })) };
  });
  const pilotos = $derived(par ? mesmosPilotos(par[0], par[1]) : []);
  const LISTA = 10;
  let todos = $state(false);
  const opcao = (s) => `${F.data(s.inicio)} · ${F.carroCurto(s.carro)} · ${s.abandono ? t("cc.abandono") : F.pos(s.chegada_classe || s.chegada)}`;
</script>

{#snippet ritmo(x)}
  {#if x == null}<span class="muted">—</span>
  {:else if Math.abs(x) < 0.05}<span class="muted">{t("cc.igual")}</span>
  {:else}<span class={x < 0 ? "pior" : "melhor"}>{t(x < 0 ? "cc.rapido" : "cc.lento", { s: F.numero(Math.abs(x), UMA) })}</span>{/if}
{/snippet}

<div class="tela" data-teste="comparar-corridas">
  <button class="btn" onclick={voltar}>← {t("bv.voltar")}</button>
  {#if lista && !da}<div class="cabeca"><h1>{t("cc.titulo")}</h1></div><div class="card vazio">{t("cc.nenhuma")}</div>
  {:else if !da || !lista}
    <Esqueleto tipo="corrida" />
  {:else}
    <div class="cabeca"><div><h1>{t("cc.titulo")}</h1>
        <div class="sub">{F.pista(da.sessao.pista)} · {F.carroCurto(da.sessao.carro)} · {F.data(da.sessao.inicio)}</div></div>
      {#if lista.length}
        <div class="escolhas"><label>{t("cc.esta")}
          <select value={principal} onchange={(e) => { principal = e.target.value; outra = ""; da = null; abrir(); }} aria-label={t("cc.esta")} data-teste="esta-corrida">
            {#each corridas as s (s.id)}<option value={s.id}>{F.pista(s.pista)} · {opcao(s)}</option>{/each}
          </select></label>
        <label>{t("cc.escolha")}
          <select bind:value={outra} aria-label={t("cc.escolha")} data-teste="outra-corrida">
            {#if !outra}<option value="">{t("cc.vazia")}</option>{/if}
            {#if daPista.length}<optgroup label={t("cc.mesma_pista")}>{#each daPista as s (s.id)}<option value={s.id}>{opcao(s)}</option>{/each}</optgroup>{/if}
            {#if deFora.length}<optgroup label={t("cc.outras")}>{#each deFora as s (s.id)}<option value={s.id}>{F.pista(s.pista)} · {opcao(s)}</option>{/each}</optgroup>{/if}
          </select></label></div>
      {/if}
    </div>
    {#if !lista.length}<div class="card vazio">{t("cc.nenhuma")}</div>
    {:else if !outra}<div class="card vazio">{t("cc.vazia")}</div>
    {:else if !par}<Esqueleto tipo="tabela" />
    {:else}
      <div class="dupla">
        {#each par as d, i (d.sessao.id)}
          <div class="card resumo" style:border-left-color={cores[i]}>
            <div><div class="qual">{nomeC(i)}</div>
              <div class="muted">{mesma ? "" : `${F.pista(d.sessao.pista)} · `}{F.dia(d.sessao.inicio)} {t("cc.linha", { h: F.hora(d.sessao.inicio), v: d.sessao.voltas, n: d.sessao.carros })}</div></div>
            <div class="direita"><div class="pos" class:aband={nums[i].abandono}>{nums[i].abandono ? t("cc.abandono") : F.pos(nums[i].chegada)}</div>
              <div class="muted">{nums[i].largada ? t("sl.largou", { pos: F.pos(nums[i].largada) }) : ""}</div></div>
          </div>
        {/each}
      </div>
      {#if !comparavel}<div class="muted aviso">{t("cc.outra_pista")}</div>{/if}
      <div class="corpo">
        <div class="card"><h2>{t("cc.lado")}</h2>
          <table><thead><tr><th></th><th class="num" style:color={`color-mix(in srgb, ${cores[0]} var(--forca-classe), var(--text-primary))`}>{nomeC(0)}</th><th class="num" style:color={`color-mix(in srgb, ${cores[1]} var(--forca-classe), var(--text-primary))`}>{nomeC(1)}</th></tr></thead>
            <tbody>{#each linhas as [nome, x, y, dif] (nome)}
              <tr><td class="secondary">{nome}</td><td class="num" class:melhor={dif < -0.004}>{x}</td><td class="num" class:melhor={dif > 0.004}>{y}</td></tr>
            {/each}</tbody></table>
          <div class="muted dica">{t("cc.verde")}</div>
        </div>
        <div class="card">
          {#if opTempos}
            <h2>{t("cc.tempos")}</h2>
            <Chart option={opTempos} height={270} />
            <div class="legenda">
              {#each nums as n, i}<span><i style:background={cores[i]}></i>{nomeC(i)}{#if n.seco}: <b>{t(n.molhado ? "cc.leg_seco" : "cc.leg_ritmo", { tempo: F.tempo(n.seco) })}</b>{/if}{#if n.molhado}{n.seco ? ", " : ": "}<b>{t("cc.leg_molhado", { tempo: F.tempo(n.molhado) })}</b>{/if}</span>{/each}
              <span><i class="vazada"></i>{t("cc.leg_box")}</span>{#if !choveu}<span class="muted">{t("cc.leg_linha")}</span>{/if}
            </div>
          {/if}
          {#if opPosicoes}<h2 class="segundo">{t("cc.posicoes")}</h2><Chart option={opPosicoes} height={210} />{/if}
        </div>
      </div>
      {#if pilotos.length}
        <div class="card" style="margin-top: 14px"><h2>{t("cc.mesmos")}</h2>
          <div class="rola"><table>
            <thead><tr><th>{t("cor.piloto")}</th><th class="num">{nomeC(0)}</th><th class="num">{nomeC(1)}</th>{#if comparavel}<th class="num">{t("cc.ritmo_em", { qual: nomeC(0) })}</th><th class="num">{t("cc.ritmo_em", { qual: nomeC(1) })}</th>{/if}</tr></thead>
            <tbody>{#each todos ? pilotos : pilotos.slice(0, LISTA) as p, i (i)}
              <tr><td>{p.nome}</td><td class="num">{F.pos(p.a)}</td><td class="num">{F.pos(p.b)}</td>
                {#if comparavel}<td class="num">{@render ritmo(p.ra)}</td><td class="num">{@render ritmo(p.rb)}</td>{/if}</tr>
            {/each}</tbody></table></div>
          {#if pilotos.length > LISTA}<button class="btn mini" onclick={() => (todos = !todos)}>{todos ? `${t("comum.menos")} ▲` : `${t("comum.mais", { n: pilotos.length - LISTA })} ▼`}</button>{/if}
        </div>
      {/if}
    {/if}
  {/if}
</div>

<style>
  .cabeca { margin-top: 14px; }
  .escolhas { display: flex; flex-wrap: wrap; gap: 10px 16px; justify-content: flex-end; } .escolhas label { display: grid; gap: 4px; font-size: 13px; color: var(--text-secondary); } .escolhas select { max-width: 330px; }
  label.acoes { font-size: 13px; color: var(--text-secondary); }
  label.acoes select { max-width: 420px; }
  .dupla { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-bottom: 14px; }
  .corpo { display: grid; grid-template-columns: minmax(360px, 2fr) minmax(0, 3fr); gap: 14px; }
  @media (max-width: 1100px) { .corpo { grid-template-columns: 1fr; } }
  .resumo { border-left: 4px solid; display: flex; justify-content: space-between; align-items: center; gap: 14px; }
  .qual { font-size: 18px; font-weight: 700; }
  .direita { text-align: right; }
  .pos { font-family: var(--num); font-size: 38px; font-weight: 700; line-height: 1; }
  .pos.aband { font-size: 22px; color: var(--critical-text); }
  .melhor { color: var(--good-text); font-weight: 600; }
  .pior { color: var(--critical-text); }
  .aviso { margin: 0 0 12px; font-size: 13px; }
  .dica { font-size: 12px; margin-top: 10px; }
  .legenda { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 12.5px; color: var(--text-secondary); }
  .legenda i { display: inline-block; width: 11px; height: 11px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
  .legenda i.vazada { border-radius: 50%; border: 2px solid var(--text-secondary); }
  .segundo { margin-top: 18px; }
  .rola { overflow-x: auto; }
</style>
