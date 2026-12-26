<script>

  import { api } from "./api.svelte.js";
  import { t } from "./i18n.svelte.js";
  import EscolheFoto from "./EscolheFoto.svelte";
  import EscolheCor from "./EscolheCor.svelte";
  let { liga = null, apagando = false, fechar } = $props();

  let nome = $state(liga?.nome || ""), cor = $state(liga?.cor || "azul"), foto = $state.raw(liga?.foto || null), erro = $state(false), certeza = $state(apagando), campo, salvar;
  const n = $derived(liga?.camps?.length || 0);
  $effect(() => campo?.focus());
  async function feito(r) { if ((await r).ok) fechar(true); else erro = true; }
  function enviar(e) { e.preventDefault(); if (nome.trim()) feito(api("liga_salvar", liga?.id || null, nome, cor, foto)); }
</script>

<svelte:window onkeydown={(e) => e.key === "Escape" && fechar(false)} />
<div class="fundo" role="presentation" onclick={(e) => e.target === e.currentTarget && fechar(false)}>
  <form class="card dialogo" role="dialog" aria-modal="true" aria-labelledby="liga-t" onsubmit={enviar} data-teste="form-liga">
    <h2 id="liga-t">{apagando ? `${t("camp.liga_apagar")}: ${liga.nome}` : t(liga ? "camp.liga_mudar" : "camp.criar_liga")}</h2>
    {#if !apagando}
    <p class="muted">{t("camp.liga_dica")}</p>
    <input type="text" bind:this={campo} bind:value={nome} maxlength="60" placeholder={t("camp.liga_nome")} aria-label={t("camp.liga_nome")} data-teste="liga-nome"
      onkeydown={(e) => { if (e.key === "Enter") { e.preventDefault(); salvar?.focus(); } }} />
    <EscolheCor bind:cor /><EscolheFoto bind:foto sortear={!liga} />
    {/if}
    {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}
    {#if certeza}<div class="apagar"><b>{t(n ? "camp.liga_apagar_oque" : "camp.liga_apagar_vazia")}</b>
        <div class="linha">{#if n}<button type="button" class="btn" onclick={() => feito(api("liga_apagar", liga.id, false))} data-teste="liga-apagar-sim">{t("camp.liga_apagar_so")}</button>
          <button type="button" class="btn perigo" onclick={() => feito(api("liga_apagar", liga.id, true))} data-teste="liga-apagar-tudo">{t(n === 1 ? "camp.liga_apagar_tudo1" : "camp.liga_apagar_tudo", { n })}</button>
        {:else}<button type="button" class="btn perigo" onclick={() => feito(api("liga_apagar", liga.id, false))} data-teste="liga-apagar-sim">{t("camp.liga_apagar")}</button>{/if}</div>
        <span class="muted">{t(n ? "camp.liga_apagar_dica" : "camp.corridas_ficam")}</span></div>{/if}
    <div class="linha fim">{#if liga && !certeza}<button type="button" class="btn" style="margin-right:auto" onclick={() => (certeza = true)} data-teste="liga-apagar">{t("camp.liga_apagar")}</button>{/if}
      <button type="button" class="btn" onclick={() => fechar(false)}>{t("cmd.cancelar")}</button>
      {#if !apagando}<button class="btn primario" bind:this={salvar} disabled={!nome.trim()} data-teste="liga-salvar">{t(liga ? "camp.guardar" : "camp.criar_liga")}</button>{/if}</div>
  </form>
</div>

<style>
  .fundo { position: fixed; inset: 0; background: var(--overlay); display: grid; place-items: center; z-index: 60; padding: 20px; }
  .dialogo { width: min(480px, 100%); display: grid; gap: 14px; max-height: calc(100vh - 40px); overflow-y: auto; box-sizing: border-box; }
  h2, p { margin: 0; }
  h2 { font-size: 20px; text-transform: none; letter-spacing: 0; color: var(--text-primary); }
  .linha { display: flex; gap: 10px; align-items: center; }
  .fim { justify-content: flex-end; }
  .apagar { display: grid; gap: 10px; border: 1px solid var(--border-strong); border-radius: 12px; padding: 14px; } .apagar .linha { flex-wrap: wrap; } .apagar .muted { font-size: 13px; }
  .erro { color: var(--critical-text); }
</style>
