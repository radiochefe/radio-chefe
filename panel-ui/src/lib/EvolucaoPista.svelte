<script>

  import * as F from "./fmt.js";
  import Chart from "./Chart.svelte";
  import { C, eixoX, eixoY, tooltip, grade } from "./theme.js";
  import { t } from "./i18n.svelte.js";

  let { cartoes: todos = [], mostrarCartoes = true } = $props();

  let escolhido = $state("");

  let ordem = $state("recentes");
  const cartoes = $derived(ordem === "recentes" ? todos : [...todos].sort((a, b) => (ordem === "maior" ? b.caiu - a.caiu : a.caiu - b.caiu)));
  const ordenar = (o) => { ordem = o; escolhido = ""; };
  const chaveEvo = (c) => `${c.pista_id}|${c.carro}`;
  const evoAtual = $derived(cartoes.find((c) => chaveEvo(c) === escolhido) || cartoes[0]);
  const segundos = (v) => F.numero(v, { minimumFractionDigits: 1, maximumFractionDigits: 1 });

  function minilinha(c) {
    const r = c.sessoes.map((p) => p.recorde), n = r.length, alto = Math.max(...r), baixo = Math.min(...r);
    const x = (i) => (i / n) * 100, y = (v) => (alto === baixo ? 12 : 3 + ((alto - v) / (alto - baixo)) * 18);

    return r.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)} ${x(i + 1).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
  }

  const TIPOS = $derived({ treino: C.series[1], dia_teste: C.series[6], classificacao: "#a86f00", corrida: "#15805b", time_attack: C.series[4] });
  const letra = (k) => t(`est.evo.letra.${k}`);
  const tipos = $derived(Object.keys(TIPOS).filter((k) => evoAtual?.sessoes.some((p) => p.tipo === k)));
  const muitas = $derived((evoAtual?.sessoes.length || 0) > 28);

  const teto = $derived.by(() => {
    if (!evoAtual) return null;
    const v = evoAtual.sessoes.map((p) => p.melhor), limite = evoAtual.recorde * 1.055, dentro = v.filter((x) => x <= limite);
    return dentro.length >= 2 && dentro.length < v.length ? Math.max(...dentro) : null;
  });
  const batidas = $derived((evoAtual?.sessoes || []).filter((p, i, s) => !i || p.recorde < s[i - 1].recorde));

  const tempoEixo = (v) => F.tempo(v).slice(0, -2);
  const opEvolucao = $derived.by(() => {
    const c = evoAtual;
    if (!c) return null;
    const n = c.sessoes.length, ultimo = c.sessoes.at(-1);
    const vs = c.sessoes.map((p) => Math.min(p.melhor, teto ?? Infinity)), baixo = c.recorde, alto = Math.max(...vs);
    const folga = Math.max(0.3, (alto - baixo) * 0.16), dia = (i) => (c.sessoes[i]?.inicio || "").slice(0, 10);
    const bateu = new Set(batidas.slice(1).map((p) => p.id));
    return {
      grid: grade({ top: 30, left: 64, right: 30, bottom: 30 }),
      tooltip: tooltip({ trigger: "item", formatter: (p) => {
        const s = p.data?.s;
        if (!s) return "";
        return `<b>${F.tipo(s.tipo)}</b> · ${F.data(s.inicio)}<br>${t("est.evo.melhor")}: <b>${F.tempo(s.melhor)}</b><br>`
          + (s.melhor > s.recorde ? t("est.evo.acima", { s: segundos(s.melhor - s.recorde), r: F.tempo(s.recorde) }) : t("est.evo.bateu"));
      } }),

      xAxis: eixoX({ type: "value", min: 0, max: n + 1, interval: 1, axisLabel: { color: C.muted, hideOverlap: true, showMinLabel: true,
        formatter: (v) => { const i = Math.round(v) - 1; return Math.abs(v - i - 1) < 0.01 && i >= 0 && i < n && dia(i) !== dia(i - 1) ? F.dia(c.sessoes[i].inicio) : ""; } } }),
      yAxis: eixoY({ type: "value", min: baixo - folga, max: alto + folga, axisLabel: { color: C.muted, formatter: tempoEixo, showMinLabel: false, showMaxLabel: false } }),
      series: [
        { type: "line", step: "end", symbol: "none", z: 2, silent: true, clip: true,
          lineStyle: { color: C.series[0], width: 2.5 }, areaStyle: { color: C.series[0], opacity: 0.1, origin: "start" },
          data: [[0, c.sessoes[0].recorde], ...c.sessoes.map((p, i) => [i + 1, p.recorde]), [n + 1, ultimo.recorde]] },
        { type: "scatter", symbol: "circle", z: 3, symbolSize: muitas ? 10 : 22, clip: false,
          data: c.sessoes.map((p, i) => ({ value: [i + 1, vs[i]], s: p,
            itemStyle: { color: TIPOS[p.tipo], borderColor: bateu.has(p.id) ? C.text : C.surface, borderWidth: 2 },
            label: { show: !muitas, formatter: letra(p.tipo), color: "#fff", fontSize: 11, fontWeight: 700 } })) },

        { type: "scatter", symbolSize: 1, silent: true, z: 4, itemStyle: { color: "transparent" }, clip: false,
          data: c.sessoes.flatMap((p, i) => {
            const fora = p.melhor > vs[i], rec = p === batidas.at(-1);
            return fora || rec ? [{ value: [i + 1, vs[i]], label: { show: true, position: fora ? "top" : "bottom", distance: 13, color: rec ? C.text : C.text2,
              fontWeight: rec ? 700 : 400, fontSize: 12, formatter: (fora ? "↑ " : "") + F.tempo(p.melhor) } }] : [];
          }) },
      ],
    };
  });

  const outrosCarros = $derived(evoAtual ? cartoes.filter((c) => c.pista_id === evoAtual.pista_id) : []);
</script>

  {#if evoAtual}
    <div class="evolucao">
      {#if mostrarCartoes}
      {#if todos.length > 1}<div class="carros" role="group" aria-label={t("est.evo.ordem")}><span>{t("est.evo.ordem")}</span>
        {#each ["recentes", "maior", "menor"] as o (o)}<button class:ativa={ordem === o} onclick={() => ordenar(o)} data-teste="evo-{o}">{t(`est.evo.ordem.${o}`)}</button>{/each}</div>{/if}
      <div class="cartoes">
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
      <div class="topo"><div><div class="escolhido">{F.pista(evoAtual.pista)}</div><div class="muted">{evoAtual.carro}</div></div>
        <div class="numeros">
          <div><span>{t("est.evo.primeira")}</span><b>{F.tempo(evoAtual.sessoes[0].melhor)}</b></div>
          <div><span>{t("est.evo.recorde")}</span><b class="rec">{F.tempo(evoAtual.recorde)}</b></div>
          <div><span>{t("est.evo.melhorou")}</span><b class:bom={evoAtual.caiu >= 0.05}>{evoAtual.caiu >= 0.05 ? `−${segundos(evoAtual.caiu)} s` : "—"}</b></div>
          <div><span>{t("est.evo.batido")}</span><b>{t(batidas.length === 2 ? "est.evo.vez" : "est.evo.vezes", { n: batidas.length - 1 })}</b></div>
        </div></div>
      {#if outrosCarros.length > 1}

        <div class="carros" role="group" aria-label={t("est.evo.carros")}><span>{t("est.evo.carros")}</span>
          {#each outrosCarros as c (chaveEvo(c))}
            <button class:ativa={chaveEvo(c) === chaveEvo(evoAtual)} onclick={() => (escolhido = chaveEvo(c))}>{c.carro}</button>
          {/each}
        </div>
      {/if}
      <div class="legenda" data-teste="evo-legenda"><span><i class="traco" style:background={C.series[0]}></i>{t("est.evo.recorde")}</span>
        {#each tipos as k (k)}<span><i class="bola" style:background={TIPOS[k]}>{letra(k)}</i>{F.tipo(k)}</span>{/each}
        {#if batidas.length > 1}<span><i class="bola aro"></i>{t("est.evo.leg_bateu")}</span>{/if}</div>
      <Chart option={opEvolucao} height={320} />
      {#if teto}<div class="muted fora">{t("est.evo.fora")}</div>{/if}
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
  .topo { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px 28px; flex-wrap: wrap; margin: 18px 0 8px; }
  .escolhido { font-size: 17px; font-weight: 700; } .topo .muted { font-size: 13px; }
  .numeros { display: flex; gap: 26px; flex-wrap: wrap; } .numeros span { display: block; font-size: 12px; color: var(--text-muted); }
  .numeros b { font-size: 19px; font-variant-numeric: tabular-nums; } .numeros .bom { color: var(--good-text); }
  .legenda { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 10px 0 2px; font-size: 12.5px; color: var(--text-secondary); }
  .legenda span { display: inline-flex; align-items: center; gap: 7px; }
  .bola { width: 20px; height: 20px; border-radius: 50%; display: grid; place-items: center; color: #fff; font: 700 10.5px var(--num, inherit); box-sizing: border-box; }
  .aro { border: 2px solid var(--text-primary); } .traco { width: 18px; height: 3px; border-radius: 2px; }
  .fora { font-size: 12.5px; margin-top: 4px; }
  .carros { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 4px 0 10px; font-size: 12px; color: var(--text-muted); }
  .carros span { margin-right: 4px; }
  .carros button { padding: 4px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface-2);
    color: var(--text-secondary); font: inherit; font-size: 12.5px; cursor: pointer; }
  .carros button.ativa { background: var(--surface-3); color: var(--text-primary); box-shadow: inset 0 -2px 0 var(--brand); }
</style>
