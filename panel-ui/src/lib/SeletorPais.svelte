<script>

  import { tick } from "svelte";
  import Bandeira from "./Bandeira.svelte";
  import { t } from "./i18n.svelte.js";

  let { value = $bindable(""), paises = [], total = 0 } = $props();
  let aberto = $state(false), caixa = $state(null);
  const atual = $derived(paises.find((p) => p.codigo === value));
  const opcoes = $derived([{ codigo: "", nome: t("pis.paises"), n: total }, ...paises]);

  async function abrir() {
    aberto = !aberto;
    await tick();
    if (aberto) (caixa?.querySelector('[aria-selected="true"]') || caixa?.querySelector('[role="option"]'))?.focus();
  }
  function fechar() { aberto = false; caixa?.querySelector(".botao")?.focus(); }
  function escolher(c) { value = c; fechar(); }
  function tecla(e) {
    if (!aberto) return;
    if (e.key === "Escape") { e.preventDefault(); fechar(); return; }
    const passo = { ArrowDown: 1, ArrowUp: -1 }[e.key];
    if (!passo) return;
    e.preventDefault();
    const itens = [...caixa.querySelectorAll('[role="option"]')];
    itens[(itens.indexOf(document.activeElement) + passo + itens.length) % itens.length]?.focus();
  }
</script>

<svelte:window onpointerdown={(e) => { if (aberto && !caixa?.contains(e.target)) aberto = false; }} />

<div class="seletor-pais" bind:this={caixa} onkeydown={tecla} onfocusout={(e) => { if (e.relatedTarget && !caixa.contains(e.relatedTarget)) aberto = false; }}>
  <button class="botao" aria-haspopup="listbox" aria-expanded={aberto} aria-label={`${t("pis.pais")}: ${atual?.nome ?? t("pis.paises")}`} onclick={abrir}>
    {#if atual}<Bandeira pais={atual.codigo} />{/if}<span class="nome">{atual?.nome ?? t("pis.paises")}</span>
    <svg class="seta" viewBox="0 0 10 6" width="10" height="6" aria-hidden="true"><path d="M1 1 L5 5 L9 1" fill="none" stroke="currentColor" stroke-width="1.6" /></svg>
  </button>
  {#if aberto}
    <div class="lista" role="listbox" aria-label={t("pis.pais")}>
      {#each opcoes as p (p.codigo)}
        <button role="option" aria-selected={p.codigo === value} tabindex="-1" onclick={() => escolher(p.codigo)}>
          <span class="vaga">{#if p.codigo}<Bandeira pais={p.codigo} />{/if}</span><span class="nome">{p.nome}</span><small class="digitos">{p.n}</small></button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .seletor-pais { position: relative; display: inline-block; }
  .botao { display: flex; align-items: center; gap: 9px; min-width: 190px; padding: 8px 12px; border-radius: 9px; cursor: pointer; font: inherit; font-size: 13.5px;
           background: var(--surface-1); color: var(--text-primary); border: 1px solid var(--border-strong); }
  .botao .nome, .lista .nome { flex: 1; text-align: left; }
  .seta { color: var(--text-secondary); }
  .lista { position: absolute; z-index: 30; top: calc(100% + 4px); left: 0; min-width: 100%; max-height: 340px; overflow: auto; padding: 4px;
           background: var(--surface-1); border: 1px solid var(--border-strong); border-radius: 9px; box-shadow: 0 8px 24px rgba(0, 0, 0, .35); }
  .lista button { display: flex; align-items: center; gap: 10px; width: 100%; padding: 7px 10px; border: 0; border-radius: 6px; background: none; cursor: pointer;
                  color: var(--text-primary); font: inherit; font-size: 13.5px; white-space: nowrap; }
  .lista button:hover, .lista button:focus { background: var(--surface-2); outline: none; }
  .lista button[aria-selected="true"] { font-weight: 700; }
  .vaga { width: 20px; flex: none; }
  small { color: var(--text-muted); font-size: 12px; }
</style>
