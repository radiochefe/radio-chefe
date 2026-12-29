<script>

  import { api } from "../lib/api.svelte.js";
  import { t } from "../lib/i18n.svelte.js";
  import Icon from "../lib/Icon.svelte";
  import FormCampeonato from "../lib/FormCampeonato.svelte";
  import MontarCampeonato from "../lib/MontarCampeonato.svelte";
  import Esqueleto from "../lib/Esqueleto.svelte";
  let { ir, liga = null, inicial = {}, guardar = () => {} } = $props();
  let ligas = $state(null), erro = $state(false), modo = $state(inicial.modo || null), lido = $state.raw(inicial.lido || null), eu = $state("");

  let rascunho = $state.raw(inicial.rascunho || null);
  let montar = $state.raw(inicial.montar || null), feito = false;
  $effect(() => { const e = { modo, lido, rascunho, montar }; if (!feito) guardar(e); });
  api("ligas").then((l) => (ligas = l.filter((x) => !x.finalizada))).catch(() => (ligas = []));
  api("perfil").then((p) => (eu = p?.nome || "")).catch(() => {});
  async function criar(d) {
    erro = false;
    const r = await api("campeonato_novo", { ...d, corridas: lido?.corridas || [], por_classe: lido?.por_classe || false, eu: lido?.eu || "" });
    if (r.ok) { feito = true; guardar({}); ir("campeonato", { id: r.id }); }
    else erro = true;
  }
  const volta = () => { erro = false; rascunho = null; if (lido) lido = null; else if (modo) modo = null; else ir("campeonatos", { finalizados: false }); };
  const sub = $derived(!modo ? "camp.novo_como" : modo === "auto" && !lido ? "camp.mon_sub" : lido?.corridas.length ? "camp.mon_quase" : "camp.novo_sub");
</script>

<div class="tela" data-teste="novo-campeonato">
  <button class="btn" onclick={volta} data-teste="novo-voltar">← {t("bv.voltar")}</button>
  <div class="cabeca" style="margin-top:14px"><div><h1>{t("camp.novo")}</h1><div class="sub">{t(sub, { n: lido?.corridas.length })}</div></div></div>
  {#if erro}<div class="erro" role="alert">{t("camp.erro")}</div>{/if}
  {#if ligas === null}<Esqueleto tipo="tabela" />
  {:else if !modo}<div class="modos">
      {#each [["auto", "imagem"], ["mao", "lapis"]] as [m, icone] (m)}<button onclick={() => (modo = m)} data-teste="modo-{m}"><Icon nome={icone} tamanho={30} /><b>{t(`camp.modo_${m}`)}</b><span>{t(`camp.modo_${m}_sub`)}</span></button>{/each}</div>
  {:else}
    {#if modo === "auto"}<MontarCampeonato {eu} escondido={!!lido} rascunho={montar} mexeu={(x) => (montar = x)} pronto={(r) => (lido = r)} />{/if}
    {#if lido?.achou}<div class="achou" data-teste="regras-achadas"><Icon nome="info" tamanho={16} />{t("camp.mon_achou")}</div>{/if}
    {#if modo === "mao" || lido}<FormCampeonato dados={{ liga, regras: lido?.regras }} {rascunho} mexeu={(x) => (rascunho = x)} regulamento={!lido} {ligas} botao={t("camp.criar_camp")} salvar={criar} />{/if}
  {/if}
</div>

<style>
  .erro { color: var(--critical-text); margin-bottom: 10px; }
  .achou { display: flex; align-items: center; gap: 10px; max-width: 980px; margin-bottom: 14px; padding: 12px 14px; border: 1px solid var(--border); border-radius: 12px; background: var(--surface-2); color: var(--text-secondary); font-size: 14px; }
  .modos { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; max-width: 860px; }
  .modos button { display: grid; justify-items: start; gap: 8px; text-align: left; padding: 26px; border: 1.5px solid var(--border-strong); border-radius: 16px; background: var(--surface-1); color: var(--text-primary); font: inherit; cursor: pointer; }
  .modos button:hover { border-color: var(--brand); }
  .modos b { font-size: 18px; margin-top: 6px; } .modos span { color: var(--text-secondary); font-size: 14px; line-height: 1.5; }
</style>
