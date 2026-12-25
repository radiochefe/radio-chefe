<script>

  import Chart from "./Chart.svelte";
  import MapaMarcado from "./MapaMarcado.svelte";
  import { resumoTransito, voltasDoPiloto } from "./analise.js";
  import { C, eixoX, eixoY, tooltip, grade } from "./theme.js";
  import * as F from "./fmt.js";
  import { t } from "./i18n.svelte.js";

  let { dados, multiclasse = false } = $props();
  const UMA = { minimumFractionDigits: 1, maximumFractionDigits: 1 };
  const seg = (x) => `${F.numero(x, UMA)} s`;
  const LARANJA = "#e8833a";
  const r = $derived(resumoTransito(dados));
  const sem = $derived(new Set(dados.sem || []));
  const voltas = $derived([...Object.keys(dados.por).map(Number), ...sem].sort((a, b) => a - b));
  const nomeVolta = (n) => (n === 1 ? t("tra.largada") : `${n}`);
  const op = $derived.by(() => {
    const serie = (nome, k, cor) => ({ type: "bar", stack: "s", name: nome, barMaxWidth: 34, itemStyle: { color: cor, borderColor: C.surface, borderWidth: 1 },
      data: voltas.map((n) => dados.por[n]?.[k] ?? null) });
    return {
      grid: grade(),
      tooltip: tooltip({ trigger: "axis", axisPointer: { type: "shadow" }, formatter: (l) => {
        const n = voltas[l[0].dataIndex];
        const quem = dados.carros.filter((c) => c.v[n]).sort((a, b) => b.v[n] - a.v[n]).slice(0, 4);
        return `<b>${n === 1 ? t("tra.volta_largada") : t("cor.volta_n", { n })}</b><br>${quem.length
          ? quem.map((c) => `${String(c.nome).replace(/[&<>"]/g, (x) => `&#${x.charCodeAt(0)};`)}: <b>${seg(c.v[n])}</b>`).join("<br>") : t(sem.has(n) ? "tra.sem_medida" : "tra.livre")}`;
      } }),
      xAxis: eixoX({ type: "category", data: voltas.map(nomeVolta), name: t("cor.eixo_volta"), nameLocation: "middle", nameGap: 26 }),
      yAxis: eixoY({ type: "value", axisLabel: { color: C.muted, formatter: (v) => `${F.numero(v)} s` } }),
      series: [serie(t("tra.trafego"), 1, LARANJA), serie(t("tra.disputa"), 0, C.series[0])],
    };
  });
  const maior = $derived(Math.max(...dados.carros.map((c) => c.s), 0.1));
  const LISTA = 8;
  let todos = $state(false);
  const lista = $derived(todos ? dados.carros : dados.carros.slice(0, LISTA));
  const emQuais = (c) => {
    const vs = voltasDoPiloto(c);
    const partes = vs.slice(0, 2).map(([n, s]) => (n === 1 ? t("tra.na_largada", { s: seg(s) }) : t("tra.na_volta", { s: seg(s), n })));
    return partes.join(", ") + (vs.length > 2 ? ` ${t(vs.length === 3 ? "tra.mais1" : "tra.mais", { n: vs.length - 2 })}` : "");
  };
  const picoOnde = $derived(Math.max(...dados.onde, 0.01));
  const forca = (m) => Math.min(1, (dados.onde[Math.floor(m / dados.seg)] || 0) / picoOnde);
  const curvas = $derived((dados.curvas || []).map((c) => ({ m: (c.inicio + c.fim) / 2, texto: c.n, r: 8 })));
</script>

<div data-teste="transito">
  <div class="blocos">
    <div class="bloco"><div class="label">{t("tra.total")}</div><div class="value">{seg(r.total)}</div><div class="sub">{t("tra.total_sub")}</div></div>
    {#if multiclasse || r.trafego}<div class="bloco"><div class="label">{t(multiclasse ? "tra.trafego" : "tra.retardatarios")}</div><div class="value">{seg(r.trafego)}</div>
      <div class="sub">{multiclasse ? r.classes.slice(0, 3).map(([c, s]) => `${c} ${seg(s)}`).join(" · ") : ""}</div></div>{/if}
    <div class="bloco"><div class="label">{t("tra.disputa")}</div><div class="value">{seg(r.disputa)}</div><div class="sub">{t("tra.disputa_sub")}</div></div>
    {#if r.pior}<div class="bloco"><div class="label">{t("tra.mais_transito")}</div>
      <div class="value">{r.pior[0] === 1 ? t("tra.volta_largada") : t("cor.volta_n", { n: r.pior[0] })}</div><div class="sub">{t("tra.perdidos", { s: seg(r.pior[1]) })}</div></div>{/if}
  </div>
  <h3>{t("tra.por_volta")}</h3>
  <Chart option={op} height={240} />
  <div class="legenda">{#if multiclasse || r.trafego}<span><i style:background={LARANJA}></i>{t(multiclasse ? "tra.leg.trafego" : "tra.leg.retardatarios")}</span>{/if}
    <span><i style:background={C.series[0]}></i>{t("tra.leg.disputa")}</span></div>
  <div class="dupla">
    <div>
      <h3>{t("tra.quem")}</h3>
      <div class="rola"><table>
        <thead><tr><th>{t("cor.piloto")}</th>{#if multiclasse}<th>{t("tra.classe")}</th>{/if}<th class="barra"></th><th class="num">{t("tra.perdeu")}</th><th>{t("tra.em_quais")}</th></tr></thead>
        <tbody>
          {#each lista as c, i (i)}
            <tr><td class="nome">{c.nome}</td>{#if multiclasse}<td class="secondary">{c.classe}</td>{/if}
              <td class="barra"><div style:width="{(100 * c.s) / maior}%" style:background={c.disputa ? C.series[0] : LARANJA}></div></td>
              <td class="num">{seg(c.s)}</td><td class="secondary quais">{emQuais(c)}</td></tr>
          {/each}
        </tbody>
      </table></div>
      {#if dados.carros.length > LISTA}<button class="btn mini" onclick={() => (todos = !todos)}>{todos ? `${t("comum.menos")} ▲` : `${t("comum.mais", { n: dados.carros.length - LISTA })} ▼`}</button>{/if}
    </div>
    {#if dados.mapa}
      <div><h3>{t("tra.onde")}</h3>
        <MapaMarcado pontos={dados.mapa} marcas={curvas} {forca} largura={430} altura={300} titulo={t("tra.onde")} />
        <div class="legenda"><span><i style:background="#ef4b4b"></i>{t("tra.onde_mais")}</span><span><i class="cinza"></i>{t("tra.onde_nada")}</span></div></div>
    {/if}
  </div>
  <div class="muted dica">{t("tra.ajuda")}{#if sem.size}&nbsp;{t(sem.size === 1 ? "tra.sem1" : "tra.sem", { n: sem.size })}{/if}</div>
</div>

<style>
  h3 { font-size: 13px; margin: 14px 0 6px; }
  .blocos { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; margin: 6px 0 4px; }
  .bloco { background: var(--surface-2); border-radius: 10px; padding: 10px 13px; }
  .bloco .label { font-size: 12px; color: var(--text-secondary); }
  .bloco .value { font-size: 20px; font-weight: 600; font-variant-numeric: tabular-nums; margin-top: 2px; }
  .bloco .sub { font-size: 12px; color: var(--text-muted); min-height: 17px; }
  .dupla { display: grid; grid-template-columns: minmax(0, 1.9fr) minmax(0, 1fr); gap: 26px; }
  @media (max-width: 1050px) { .dupla { grid-template-columns: 1fr; } }
  .rola { overflow-x: auto; }
  td { padding: 8px 8px; }
  .nome { white-space: nowrap; }
  .barra { width: 90px; min-width: 50px; }
  .barra div { height: 9px; border-radius: 3px; min-width: 3px; }
  .quais { font-size: 12.5px; }
  .legenda { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 12.5px; color: var(--text-secondary); }
  .legenda i { display: inline-block; width: 11px; height: 11px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
  .cinza { background: var(--text-muted); opacity: 0.5; }
  .dica { font-size: 12px; margin-top: 12px; }
</style>
