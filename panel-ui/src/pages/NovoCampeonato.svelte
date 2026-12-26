<script>
  import { api } from "../lib/api.svelte.js";
  import { t } from "../lib/i18n.svelte.js";
  import FormCampeonato from "../lib/FormCampeonato.svelte";
  import Esqueleto from "../lib/Esqueleto.svelte";
  let { ir, voltar, liga = null } = $props();
  let ligas = $state(null), erro = $state(false);
  api("ligas").then((l) => (ligas = l.filter((x) => !x.finalizada))).catch(() => (ligas = []));
  async function criar(d) {
    const r = await api("campeonato_novo", d);
    if (r.ok) ir("campeonato", { id: r.id });
    else erro = true;
  }
</script>

<div class="tela" data-teste="novo-campeonato">
  <button class="btn" onclick={voltar}>← {t("bv.voltar")}</button>
  <div class="cabeca" style="margin-top:14px"><div><h1>{t("camp.novo")}</h1><div class="sub">{t("camp.novo_sub")}</div></div></div>
  {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}
  {#if ligas === null}<Esqueleto tipo="tabela" />
  {:else}<FormCampeonato dados={{ liga }} {ligas} botao={t("camp.criar_camp")} salvar={criar} />{/if}
</div>

<style>.erro { color: var(--critical-text); margin-bottom: 10px; }</style>
