<script>

  import { api } from "./api.svelte.js";
  import { t } from "./i18n.svelte.js";
  import Icon from "./Icon.svelte";

  let { id, ir } = $props();
  let aberto = $state(false), lista = $state(null), nome = $state(""), erro = $state(false);
  const carregar = () => api("campeonatos_da_corrida", id).then((l) => (lista = l)).catch(() => (lista = []));
  carregar();
  const dentro = $derived((lista || []).filter((c) => c.tem));
  async function mudar(c) {
    erro = !(await api("campeonato_corrida", c.id, id, !c.tem)).ok;
    carregar();
  }
  async function criar(e) {
    e.preventDefault();
    if (!nome.trim()) return;
    const r = await api("campeonato_novo", { nome });
    if (r.ok) erro = !(await api("campeonato_corrida", r.id, id, true)).ok;
    else erro = true;
    nome = "";
    carregar();
  }
</script>

<svelte:window onclick={(e) => { if (aberto && !e.target.closest(".no-camp")) aberto = false; }} />
<div class="no-camp">
  <button class="btn" data-teste="no-campeonato" aria-expanded={aberto} onclick={() => (aberto = !aberto)}>
    <Icon nome="trofeu" tamanho={15} />{dentro.length ? dentro.map((c) => c.nome).join(", ") : t("camp.adicionar")}</button>
  {#if aberto && lista}
    <div class="menu card">
      {#each lista as c (c.id)}
        <div class="linha"><label><input type="checkbox" checked={c.tem} onchange={() => mudar(c)} />{c.nome}</label>
          {#if c.tem}<button class="btn mini" onclick={() => ir("campeonato", { id: c.id })}>{t("camp.ver")}</button>{/if}</div>
      {/each}
      <form onsubmit={criar}><input type="text" bind:value={nome} maxlength="60" placeholder={t("camp.nome_novo")} aria-label={t("camp.nome_novo")} />
        <button class="btn mini primario" disabled={!nome.trim()}>{t("camp.criar")}</button></form>
      {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}
    </div>
  {/if}
</div>

<style>
  .no-camp { position: relative; }
  .no-camp > .btn { max-width: 260px; overflow: hidden; text-overflow: ellipsis; }
  .menu { position: absolute; right: 0; top: calc(100% + 6px); z-index: 8; width: 320px; padding: 12px 14px; display: grid; gap: 8px; }
  .linha { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
  label { display: flex; gap: 8px; align-items: center; cursor: pointer; min-width: 0; }
  form { display: flex; gap: 8px; align-items: center; }
  form input { flex: 1; min-width: 0; }
  .erro { color: var(--critical-text); font-size: 12.5px; }
</style>
