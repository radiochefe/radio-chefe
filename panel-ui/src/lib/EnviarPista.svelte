<script>

  import Icon from "./Icon.svelte";
  import Tracado from "./Tracado.svelte";
  import * as F from "./fmt.js";
  import { api } from "./api.svelte.js";
  import { t } from "./i18n.svelte.js";

  let { pista, fechar, enviou = () => {} } = $props();
  let nomes = $state("");
  let acabou = $state(false);
  let enviando = $state(false);
  let erro = $state("");

  function portal(node) {
    document.body.appendChild(node);
    node.querySelector(".dialogo").focus();
    return { destroy() { node.remove(); } };
  }

  async function enviar() {
    enviando = true;
    erro = "";
    let r = null;
    try { r = await api("pista_enviar", pista.pista_id, nomes); } catch {  }
    if (r?.situacao) enviou(r.situacao);
    if (r?.situacao === "enviada") acabou = true;
    else erro = r?.erro || t("env.falhou");
    enviando = false;
  }
  const sair = () => { if (!enviando) fechar(); };
</script>

<svelte:window onkeydown={(e) => e.key === "Escape" && sair()} />

<div class="fundo" role="presentation" use:portal>
  <div class="dialogo card" role="dialog" aria-modal="true" aria-labelledby="env-titulo" tabindex="-1">
    {#if acabou}
      <div class="fim">
        <span class="feito"><Icon nome="check" tamanho={22} /></span>
        <h2 id="env-titulo">{t("env.obrigado")}</h2>
        <p>{t("env.obrigado_texto")}</p>
        <button class="btn primario" onclick={sair}>{t("env.fechar")}</button>
      </div>
    {:else}
      <h2 id="env-titulo">{t("env.titulo")}</h2>
      <p>{t("env.para")}</p>

      <div class="pista">
        <div class="linha">
          <Tracado pontos={pista.contorno} tamanho={46} grosso={4} />
          <span class="nome"><b>{F.pista(pista.pista)}</b>
            <span class="muted">{pista.comprimento ? `${(pista.comprimento / 1000).toFixed(2)} km · ` : ""}{t("env.curvas", { n: pista.curvas })}</span></span>
        </div>
        <input type="text" maxlength="1500" bind:value={nomes} disabled={enviando} placeholder={t("env.nomes")} aria-label={t("env.nomes")} />
      </div>

      <div class="colunas">
        <div><h3>{t("env.vai")}</h3>
          <ul>{#each [1, 2, 3, 4] as n}<li><span class="ok"><Icon nome="check" tamanho={13} /></span>{t(`env.vai${n}`)}</li>{/each}</ul></div>
        <div><h3>{t("env.nao")}</h3>
          <ul>{#each [1, 2, 3] as n}<li class="muted"><Icon nome="fechar" tamanho={13} />{t(`env.nao${n}`)}</li>{/each}</ul></div>
      </div>

      {#if erro}<p class="erro" role="alert">{erro}</p>{/if}
      <div class="botoes">
        <button class="btn" disabled={enviando} onclick={sair}>{t("env.cancelar")}</button>
        <button class="btn primario chama" disabled={enviando} onclick={enviar}>
          <Icon nome="enviar" tamanho={14} />{enviando ? t("env.enviando") : t("env.enviar")}</button>
      </div>
    {/if}
  </div>
</div>

<style>
  .fundo { position: fixed; inset: 0; background: var(--overlay); display: grid; place-items: center; z-index: 60; padding: 20px; }
  .dialogo { width: min(540px, 100%); max-height: calc(100vh - 40px); overflow-y: auto; padding: 22px 26px; outline: none; }
  :global(:root) .dialogo.card h2#env-titulo { color: var(--text-primary); font-size: 17px; text-transform: none; letter-spacing: 0; margin: 0 0 6px; }
  p { line-height: 1.5; margin: 0 0 14px; color: var(--text-secondary); }
  .pista { border: 1px solid var(--border); border-radius: 11px; padding: 10px 12px; display: flex; flex-direction: column; gap: 9px; }
  .linha { display: flex; align-items: center; gap: 12px; }
  .nome { flex: 1; min-width: 0; display: flex; flex-direction: column; gap: 2px; }
  .nome .muted { font-size: 12.5px; }
  .pista input[type="text"] { width: 100%; box-sizing: border-box; }
  .colunas { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; margin: 16px 0 18px; }
  h3 { margin: 0 0 7px; font-size: 13px; color: var(--text-primary); }
  ul { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; font-size: 13px; line-height: 1.35; }
  li { display: flex; gap: 7px; align-items: flex-start; }
  li :global(svg) { flex: none; margin-top: 2px; }
  .ok { color: var(--good-text); display: inline-flex; }
  .erro { color: var(--critical-text); font-size: 13px; }
  .botoes { display: flex; justify-content: flex-end; gap: 14px; padding: 5px; }
  .fim { text-align: center; padding: 10px 0 4px; }
  .fim h2 { justify-content: center; }
  .feito { display: inline-grid; place-items: center; width: 46px; height: 46px; border-radius: 50%; margin-bottom: 10px;
           color: var(--good-text); background: color-mix(in srgb, var(--good) 15%, transparent); }
</style>
