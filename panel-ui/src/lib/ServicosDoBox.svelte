<script>

  import * as F from "./fmt.js";
  import { t } from "./i18n.svelte.js";
  import PneuComposto from "./PneuComposto.svelte";
  let { box } = $props();
  const n1 = (v) => F.numero(v, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  const dura = (x) => (x ? t(x[2] ? "pit.cerca" : "pit.seg", { s: x[2] ? F.numero(Math.round(x[1] - x[0])) : n1(x[1] - x[0]) }) : "—");
  const passou = $derived(!box.parado), saiu = $derived(box.fase === "abandonou");
  const lista = $derived(passou ? [] : [

    { k: "combustivel", cor: "#e8872e", x: box.servicos.combustivel && [0, box.servicos.combustivel[1], box.servicos.combustivel[2]],
      feito: box.litros ? t("pit.litros", { l: F.numero(box.litros, { maximumFractionDigits: 1 }) }) : t("pit.nao_abasteceu") },
    { k: "pneus", cor: "#35c46a", x: box.servicos.pneus,
      feito: box.pneus.length ? t(box.pneus.length === 1 ? "pit.trocou1" : "pit.trocou", { n: box.pneus.length }) : t("pit.nao_trocou") },
    { k: "conserto", cor: "#4c9be8", x: box.servicos.conserto,
      feito: box.consertou.length ? box.consertou.map((p) => t(`pit.parte.${p}`)).join(", ") : t("pit.nao_consertou") },
  ]);
  const x = $derived(Object.fromEntries(lista.map((l) => [l.k, l.x])));
  const juntos = $derived(x.combustivel && x.pneus && x.pneus[0] < x.combustivel[1] - 1);
  const tempos = $derived([["pit.t_parado", passou ? null : box.parado], ["pit.na_pista", box.pista], ["pit.perdido", box.perdido]].filter(([, v]) => v));
  const nome = { combustivel: "pit.combustivel", pneus: "pit.troca", conserto: "pit.conserto" };
</script>

<div class="serv" data-teste="pit-servicos">
  {#if !saiu}<div class="tempos" data-teste="pit-tempos">{#each tempos as [k, v] (k)}<div title={k === "pit.perdido" ? t("pit.perdido_dica") : undefined}><span>{t(k)}</span><b>{t("pit.seg", { s: n1(v) })}</b></div>{/each}</div>{/if}
  {#if saiu || box.pagou}
    <div class="linha punicao" class:primeira={saiu} data-teste={saiu ? "pit-abandonou" : "pit-pagou"}>
      <span class="nome"><i style:background="#e5484d" style:border-color="#e5484d"></i>{t(saiu ? "pit.abandonou" : "pit.pagou")}</span>
      <small>{t(saiu ? "pit.abandonou_sub" : "pit.passou_sub")}</small>
    </div>
  {:else if passou}
    <div class="linha" data-teste="pit-so-passou"><span>{t("pit.passou")}</span><small class="rente">{t("pit.passou_sub")}</small></div>
  {/if}
  {#if !passou}
  <div class="trilhos" aria-hidden="true" data-teste="pit-barra">
    {#each lista.filter((l) => l.x) as l (l.k)}
      <i style:background={l.cor} style:margin-left="{(l.x[0] / box.parado) * 100}%" style:width="{Math.max(1.5, ((l.x[1] - l.x[0]) / box.parado) * 100)}%"></i>
    {/each}
  </div>
  {/if}
  {#each lista as l (l.k)}
    <div class="linha" class:nada={!l.x} data-teste="pit-servico-{l.k}">
      <span class="nome"><i style:background={l.x ? l.cor : "transparent"} style:border-color={l.cor}></i>{t(nome[l.k])}</span>
      <b>{dura(l.x)}</b>
      <small>{l.feito}</small>
      {#if l.k === "pneus" && box.pneus.length && box.composto?.[0] && box.composto[1]}
        <div class="troca" data-teste="pit-composto">
          <span><PneuComposto nome={box.composto[0]} />{box.composto[0]}</span>
          <svg viewBox="0 0 30 14" width="30" height="14" aria-hidden="true"><path d="M2 7 H26 M20 1.5 L27 7 L20 12.5" /></svg>
          <span><PneuComposto nome={box.composto[1]} />{box.composto[1]}</span>
        </div>
      {/if}
      {#if l.k === "conserto" && l.x}<small>{t("pit.conserto_dica")}</small>{/if}
    </div>
  {/each}
  {#if juntos}<div class="linha nota" data-teste="pit-juntos"><small class="rente">{t("pit.juntos")}</small></div>{/if}
</div>

<style>
  .serv { border: 1px solid var(--border); border-radius: var(--radius-sm); overflow: hidden; margin-bottom: 10px; font-size: 12.5px; }
  .tempos { padding: 6px 10px; background: var(--stripe); display: grid; gap: 3px; }
  .tempos div { display: flex; justify-content: space-between; align-items: baseline; }
  .tempos b { font-family: var(--num); font-size: 15px; } .tempos div:first-child { font-weight: 600; } .tempos div:first-child b { font-size: 17px; }
  .linha { display: grid; grid-template-columns: 1fr auto; padding: 5px 10px; border-top: 1px solid var(--border); }
  .linha small { grid-column: 1 / -1; padding-left: 15px; color: var(--text-secondary); font-size: 11.5px; }
  .nome { display: flex; align-items: center; gap: 7px; }
  .nome i { width: 8px; height: 8px; border-radius: 2px; border: 1px solid; box-sizing: border-box; }
  .punicao { background: color-mix(in srgb, #e5484d 12%, transparent); font-weight: 600; }
  .punicao small { font-weight: 400; }
  .primeira { border-top: 0; }
  .linha small.rente { padding-left: 0; }
  .troca { grid-column: 1 / -1; display: flex; justify-content: center; align-items: flex-start; gap: 10px; padding: 7px 0 4px; }
  .troca span { display: grid; justify-items: center; gap: 3px; width: 92px; text-align: center; font-size: 11.5px; line-height: 1.2; }
  .troca > svg { margin-top: 13px; fill: none; stroke: var(--text-secondary); stroke-width: 2.4; stroke-linecap: round; stroke-linejoin: round; }
  .nada { color: var(--text-muted); }
  .linha b { font-weight: 600; font-variant-numeric: tabular-nums; }
  .trilhos { padding: 8px 10px; border-top: 1px solid var(--border); display: grid; gap: 3px; align-content: center; min-height: 46px; box-sizing: border-box; }
  .trilhos i { display: block; height: 8px; border-radius: 3px; }
</style>
