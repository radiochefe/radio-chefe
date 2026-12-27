<script>

  import * as F from "./fmt.js";
  import { t } from "./i18n.svelte.js";
  let { camp, tab, nome, mudar } = $props();
  const pts = (x) => F.numero(x, { maximumFractionDigits: 2 });
  const feitas = $derived([...new Set(camp.rodadas.map((r) => r[0]))]);
  let desde = $state({});
  const atual = (n) => camp.equipes?.[n] || camp.etapas.flatMap((e) => e.resultado).findLast((r) => r.nome === n && r.equipe)?.equipe || "";
  const times = $derived([...new Set([...tab.equipes.map((e) => e.nome), ...Object.values(camp.equipes || {})])].filter(Boolean).sort());
</script>

{#if tab.equipes.length}
  <div class="card" data-teste="tabela-equipes"><h2>{t("camp.eq_titulo")}</h2><table>
    <thead><tr><th class="num">{t("camp.col.pos")}</th><th>{t("camp.eq_equipe")}</th><th class="larga"></th><th class="num">{t("camp.col.pontos")}</th><th class="num">{t("camp.col.atras")}</th><th class="num">{t("camp.col.vitorias")}</th><th class="num">{t("camp.col.podios")}</th></tr></thead>
    <tbody>{#each tab.equipes as e (e.pos)}
      <tr class:voce={e.voce}><td class="num pp">{e.pos}</td>
        <td><b>{e.nome}</b><small>{#each e.pilotos as p, i (i)}{i ? " · " : ""}{nome(p.nome)} {pts(p.pontos)}{/each}</small></td>
        <td><div class="barra" class:fraca={!e.voce} style:width="{Math.max(1, (100 * e.pontos) / (tab.equipes[0].pontos || 1))}%"></div></td>
        <td class="num pp">{pts(e.pontos)}</td><td class="num secondary">{e.atras ? `−${pts(e.atras)}` : "—"}</td><td class="num">{e.vitorias || "—"}</td><td class="num">{e.podios || "—"}</td></tr>
    {/each}</tbody></table>
    <div class="muted dica">{t(camp.regras.equipe_carros ? "camp.eq_melhores" : "camp.eq_todos", { n: camp.regras.equipe_carros })}</div></div>
{:else}<div class="card vazio">{t("camp.eq_vazio")}</div>{/if}

<div class="card" style="margin-top:14px"><h2>{t("camp.eq_quem")}</h2><div class="muted dica" style="margin:0 0 12px">{t("camp.eq_quem_dica")}</div>
  <datalist id="eq-times">{#each times as n}<option value={n}></option>{/each}</datalist>
  <div class="quem">{#each tab.linhas as l (l.pos)}
    <div><span>{nome(l.nome)}</span>
      <input type="text" list="eq-times" maxlength="40" value={atual(l.nome)} placeholder={t("camp.eq_sem")} aria-label={t("camp.eq_de", { nome: nome(l.nome) })} data-teste="eq-piloto"
        onchange={(e) => mudar({ equipe: { nome: l.nome, equipe: e.target.value, desde: Number(desde[l.nome] || 0) } })} />
      {#if feitas.length > 1}<select value={desde[l.nome] || 0} onchange={(e) => (desde[l.nome] = e.target.value)} aria-label={t("camp.eq_desde")}><option value={0}>{t("camp.eq_sempre")}</option>{#each feitas.slice(1) as n}<option value={n}>{t("camp.eq_da_etapa", { n })}</option>{/each}</select>{/if}</div>
  {/each}</div></div>

<style>
  td, th { padding: 9px; } small { display: block; color: var(--text-muted); font-size: 12.5px; font-weight: 400; margin-top: 3px; }
  .larga { width: 26%; } .barra { height: 8px; border-radius: 4px; background: var(--cor); } .fraca { opacity: 0.45; }
  .pp { font-family: var(--num); font-size: 17px; font-weight: 700; }
  tr.voce td { background: color-mix(in srgb, var(--brand) 10%, transparent); }
  .dica { font-size: 12.5px; margin-top: 10px; }
  .quem { display: grid; grid-template-columns: repeat(auto-fill, minmax(430px, 1fr)); gap: 8px 26px; }
  .quem div { display: grid; grid-template-columns: 1fr 180px auto; gap: 8px; align-items: center; } .quem span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .quem input { min-width: 0; padding: 7px 10px; } .quem select { padding: 6px 8px; font-size: 12.5px; }
</style>
