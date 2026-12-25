<script>

  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import Icon from "../lib/Icon.svelte";
  import { t } from "../lib/i18n.svelte.js";

  let { ir } = $props();
  let lista = $state(null), nome = $state(""), modelo = $state("f1"), erro = $state(false);
  api("campeonatos").then((l) => (lista = l)).catch(() => (lista = []));
  async function criar(e) {
    e.preventDefault();
    if (!nome.trim()) return;
    const r = await api("campeonato_novo", nome, modelo);
    if (r.ok) ir("campeonato", { id: r.id });
    else erro = true;
  }
  const MODELOS = ["f1", "sprint", "quinze", "vinte"];
</script>

<div class="tela">
  <div class="cabeca"><div><h1>{t("camp.titulo")}</h1><div class="sub">{t("camp.sub")}</div></div></div>
  {#if lista === null}<Esqueleto tipo="tabela" />
  {:else}
    {#if lista.length}
      <div class="lista">
        {#each lista as c (c.id)}
          <button class="card camp" data-teste="campeonato" onclick={() => ir("campeonato", { id: c.id })}>
            <span class="taca"><Icon nome="trofeu" tamanho={22} /></span>
            <span class="meio"><b>{c.nome}</b>
              <span class="muted">{t(c.etapas === 1 ? "camp.etapa1" : "camp.etapas", { n: c.etapas })}{c.previstas ? ` ${t("camp.de", { n: c.previstas })}` : ""}{c.lider ? ` · ${t("camp.lider", { nome: c.lider })}` : ""}</span></span>
            {#if c.pos}<span class="fim"><b class="pos">{F.pos(c.pos)}</b><span class="muted">{t("camp.pts", { n: F.numero(c.pontos) })}</span></span>{/if}
          </button>
        {/each}
      </div>
    {:else}<div class="card vazio">{t("camp.vazio")}</div>{/if}
    <form class="card novo" onsubmit={criar}><h2>{t("camp.novo")}</h2>
      <div class="linha"><input type="text" bind:value={nome} maxlength="60" placeholder={t("camp.nome_novo")} aria-label={t("camp.nome_novo")} data-teste="camp-nome" />
        <select bind:value={modelo} aria-label={t("camp.pontos")}>{#each MODELOS as m}<option value={m}>{t(`camp.modelo.${m}`)}</option>{/each}</select>
        <button class="btn primario" disabled={!nome.trim()} data-teste="camp-criar">{t("camp.criar")}</button></div>
      <div class="muted dica">{t("camp.novo_dica")}</div>
      {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}
    </form>
  {/if}
</div>

<style>
  .lista { display: grid; gap: 10px; margin-bottom: 16px; }
  .camp { display: flex; align-items: center; gap: 16px; text-align: left; cursor: pointer; }
  .camp:hover { border-color: var(--brand); }
  .taca { color: var(--brand); display: grid; }
  .meio { flex: 1; display: grid; gap: 2px; }
  .meio b { font-size: 16px; }
  .fim { text-align: right; display: grid; }
  .pos { font-family: var(--num); font-size: 26px; line-height: 1.1; }
  .linha { display: flex; gap: 10px; flex-wrap: wrap; }
  .linha input { flex: 1; min-width: 220px; }
  .dica { font-size: 12.5px; margin-top: 10px; }
  .erro { color: var(--critical-text); margin-top: 8px; }
</style>
