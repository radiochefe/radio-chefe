<script>

  import * as F from "./fmt.js";
  import { api } from "./api.svelte.js";
  import { agendaDe } from "./camp.js";
  import Icon from "./Icon.svelte";
  import Tracado from "./Tracado.svelte";
  import { t } from "./i18n.svelte.js";
  let { regras, mudar, contornos = {} } = $props();
  let duvidas = $state({});
  let achados = $state({});
  const desenho = (e) => contornos[e.pista_id] || achados[e.nome];
  $effect(() => { for (const e of agenda) if (e.nome && !contornos[e.pista_id] && !(e.nome in achados)) procurar(e.nome); });
  const procurar = (nome) => api("pista_certa", nome).then((r) => { achados[r.nome] = achados[nome] = r.contorno; duvidas[r.nome] = duvidas[nome] = r.duvida || []; return r; }).catch(() => null);

  async function pista(i, nome) {
    por(i, { nome, pista_id: undefined });
    const r = nome.trim() && await procurar(nome);
    if (r && r.nome !== nome && agenda[i]?.nome === nome) por(i, { nome: r.nome });
  }
  const agenda = $derived(agendaDe(regras));
  const por = (i, m) => mudar(agenda.map((e, j) => (j === i ? { ...e, ...m, ...(e.auto && { auto: e.auto.filter((k) => !(k in m)) }) } : e)));
  const vezes = (x) => { const v = Number(String(x).replace(/[^\d.,]/g, "").replace(",", ".")); return v > 0 ? Math.min(10, v) : 1; };
</script>

<div class="rola"><table data-teste="camp-calendario">
  <thead><tr><th class="num">{t("camp.col.etapa")}</th><th>{t("tab.pista")}</th><th>{t("camp.cal_data")}</th><th class="num">{t("camp.cal_corridas")}</th><th class="num">{t("camp.cal_pontos")}</th><th class="num">{t("camp.cal_bonus")}</th>{#if regras.tabelas?.length}<th>{t("camp.cal_tabela")}</th>{/if}<th class="num">{t("camp.cal_descarta")}</th></tr></thead>
  <tbody>{#each agenda as e, i (i)}
    <tr class:especial={e.pontos !== 1 || e.bonus !== 1 || e.tabela || !e.descarta}><td class="num">{i + 1}</td>
      <td><div class="pista"><span class="des">{#if desenho(e)}<Tracado pontos={desenho(e)} tamanho={30} grosso={6} carro={false} />{:else if e.nome}<Icon nome="bandeira" tamanho={18} />{/if}</span><input type="text" value={e.nome} maxlength="60" title={e.data?.length > 7 ? F.dia(e.data) : undefined} aria-label={t("camp.mon_pista")} onchange={(ev) => pista(i, ev.target.value)} data-teste="cal-pista" /></div>
        {#if duvidas[e.nome]?.length}<div class="qual" data-teste="cal-duvida">{t("camp.cal_qual")} {#each duvidas[e.nome] as n (n)}<button type="button" class="btn mini" onclick={() => pista(i, n)}>{n}</button>{/each}</div>{/if}</td>
      <td><input type={e.data?.length === 7 ? "month" : "date"} value={e.data} aria-label={t("camp.cal_data")} onchange={(ev) => por(i, { data: ev.target.value })} data-teste="cal-data" /></td>
      <td class="num"><select value={e.corridas} aria-label={t("camp.cal_corridas")} onchange={(ev) => por(i, { corridas: Number(ev.target.value) })}><option value={0}>{regras.corridas_por_etapa}</option>{#each [1, 2, 3, 4, 5].filter((n) => n !== regras.corridas_por_etapa) as n}<option value={n}>{n}</option>{/each}</select></td>
      {#each ["pontos", "bonus"] as k}<td class="num"><input type="text" class="curto" inputmode="decimal" value="{F.numero(e[k])}×" aria-label={t(`camp.cal_${k}`)} onchange={(ev) => { por(i, { [k]: vezes(ev.target.value) }); ev.target.value = `${F.numero(vezes(ev.target.value))}×`; }} data-teste="cal-{k}" /></td>{/each}
      {#if regras.tabelas?.length}<td><select class="tab" value={e.tabela || 0} aria-label={t("camp.cal_tabela")} onchange={(ev) => por(i, { tabela: Number(ev.target.value) })} data-teste="cal-tabela"><option value={0}>{t("camp.tabela_normal")}</option>{#each regras.tabelas as x, n (n)}<option value={n + 1}>{x.nome || t("camp.tabela_n", { n: n + 2 })}</option>{/each}</select></td>{/if}
      <td class="num"><input type="checkbox" checked={e.descarta} aria-label={t("camp.cal_descarta")} onchange={(ev) => por(i, { descarta: ev.target.checked })} /></td></tr>
  {/each}</tbody></table></div>

<style>
  .pista { display: flex; align-items: center; gap: 8px; } .des { display: grid; place-items: center; width: 30px; height: 30px; flex: none; color: var(--text-muted); } .qual { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 6px 0 4px 38px; color: var(--text-secondary); font-size: 13px; } .pista input { flex: 1; min-width: 0; }
  .rola { overflow-x: auto; } td, th { padding: 5px 6px; }
  input[type="text"] { width: 100%; min-width: 110px; box-sizing: border-box; padding: 7px 9px; } input:is([type="date"], [type="month"]) { padding: 6px 8px; width: 138px; box-sizing: border-box; font: inherit; border-radius: 10px; border: 1px solid var(--border-strong); background: var(--surface-2); color: var(--text-primary); } input.curto { width: 52px; min-width: 0; text-align: center; }
  select { padding: 6px 8px; width: 64px; min-width: 0; } select.tab { width: 132px; } input[type="checkbox"] { accent-color: var(--cor); }
  .especial td:first-child { box-shadow: inset 3px 0 0 var(--cor); font-weight: 700; }
</style>
