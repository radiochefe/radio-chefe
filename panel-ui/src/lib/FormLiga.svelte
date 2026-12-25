<script>

  import { api } from "./api.svelte.js";
  import { t } from "./i18n.svelte.js";
  import EscolheCor from "./EscolheCor.svelte";
  let { liga = null, fechar } = $props();

  let nome = $state(liga?.nome || ""), cor = $state(liga?.cor || "azul"), erro = $state(false), certeza = $state(false), campo;
  $effect(() => campo?.focus());
  async function feito(r) { if ((await r).ok) fechar(true); else erro = true; }
  function enviar(e) { e.preventDefault(); if (nome.trim()) feito(api("liga_salvar", liga?.id || null, nome, cor)); }
</script>

<svelte:window onkeydown={(e) => e.key === "Escape" && fechar(false)} />
<div class="fundo" role="presentation" onclick={(e) => e.target === e.currentTarget && fechar(false)}>
  <form class="card dialogo" role="dialog" aria-modal="true" aria-labelledby="liga-t" onsubmit={enviar} data-teste="form-liga">
    <h2 id="liga-t">{t(liga ? "camp.liga_mudar" : "camp.criar_liga")}</h2>
    <p class="muted">{t("camp.liga_dica")}</p>
    <input type="text" bind:this={campo} bind:value={nome} maxlength="60" placeholder={t("camp.liga_nome")} aria-label={t("camp.liga_nome")} data-teste="liga-nome" />
    <EscolheCor bind:cor />
    {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}
    {#if certeza}<div class="linha"><span>{t("camp.liga_apagar_certeza")}</span><button type="button" class="btn" onclick={() => feito(api("liga_apagar", liga.id))} data-teste="liga-apagar-sim">{t("camp.apagar_sim")}</button></div>{/if}
    <div class="linha fim">{#if liga && !certeza}<button type="button" class="btn" style="margin-right:auto" onclick={() => (certeza = true)} data-teste="liga-apagar">{t("camp.liga_apagar")}</button>{/if}
      <button type="button" class="btn" onclick={() => fechar(false)}>{t("cmd.cancelar")}</button>
      <button class="btn primario" disabled={!nome.trim()} data-teste="liga-salvar">{t(liga ? "camp.guardar" : "camp.criar_liga")}</button></div>
  </form>
</div>

<style>
  .fundo { position: fixed; inset: 0; background: var(--overlay); display: grid; place-items: center; z-index: 60; padding: 20px; }
  .dialogo { width: min(480px, 100%); display: grid; gap: 14px; }
  h2, p { margin: 0; }
  h2 { font-size: 20px; text-transform: none; letter-spacing: 0; color: var(--text-primary); }
  .linha { display: flex; gap: 10px; align-items: center; }
  .fim { justify-content: flex-end; }
  .erro { color: var(--critical-text); }
</style>
