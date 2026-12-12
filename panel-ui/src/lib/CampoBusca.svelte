<script>

  import { sugerir, recentes, lembrar, resolver } from "./sugestoes.js";

  let { value = $bindable(""), opcoes = [], campo = "", placeholder = "", rotulo = placeholder, classe = "", largura = "",
        aoEscolher = null, limparAoEscolher = false } = $props();

  const id = `sug-${Math.random().toString(36).slice(2, 9)}`;
  let aberto = $state(false);
  let marcada = $state(-1);
  let lembradas = $state([]);
  $effect(() => { lembradas = recentes(campo); });
  const lista = $derived(aberto ? sugerir(value, opcoes, lembradas) : []);

  function escolher(o) {
    const certa = aoEscolher ? resolver(o, opcoes) : o;
    if (aoEscolher && !certa) { aberto = false; return; }
    lembrar(campo, certa.texto);
    lembradas = recentes(campo);
    if (aoEscolher) aoEscolher(certa);
    value = limparAoEscolher ? "" : certa.texto;
    aberto = false;
    marcada = -1;
  }

  function tecla(e) {
    if (e.key === "ArrowDown" && lista.length) {
      e.preventDefault();
      aberto = true;
      marcada = (marcada + 1) % lista.length;
    } else if (e.key === "ArrowUp" && lista.length) {
      e.preventDefault();
      marcada = marcada <= 0 ? lista.length - 1 : marcada - 1;
    } else if (e.key === "Enter") {
      if (marcada >= 0 && lista[marcada]) escolher(lista[marcada]);
      else if (aoEscolher && value.trim()) escolher({ texto: value });
      else { lembrar(campo, value); lembradas = recentes(campo); aberto = false; }
    } else if (e.key === "Escape") {
      aberto = false;
    }
  }

  function sair() {
    if (!limparAoEscolher) { lembrar(campo, value); lembradas = recentes(campo); }
    aberto = false;
    marcada = -1;
  }
</script>

<div class="campo-busca {classe}" style:min-width={largura || null}>
  <input type="text" {placeholder} aria-label={rotulo} bind:value autocomplete="off" role="combobox"
         aria-expanded={lista.length > 0} aria-autocomplete="list" aria-controls={id}
         oninput={() => { aberto = true; marcada = -1; }} onfocus={() => (aberto = true)} onblur={sair} onkeydown={tecla} />
  {#if lista.length}
    <ul class="sugestoes" role="listbox" {id}>
      {#each lista as o, i (o.texto)}
        <li role="option" aria-selected={i === marcada} class:marcada={i === marcada} class:recente={o.recente}
            onmousedown={(e) => { e.preventDefault(); escolher(o); }} onmouseenter={() => (marcada = i)}>
          {#if o.recente}<span class="relogio" aria-hidden="true">↺</span>{/if}{o.texto}
        </li>
      {/each}
    </ul>
  {/if}
</div>

<style>
  .campo-busca { position: relative; display: inline-block; }
  .campo-busca input { width: 100%; }
  .sugestoes { position: absolute; z-index: 30; top: calc(100% + 4px); left: 0; right: 0; min-width: 220px; margin: 0; padding: 4px;
               list-style: none; background: var(--surface-1); border: 1px solid var(--border-strong); border-radius: 9px;
               box-shadow: 0 8px 24px rgba(0, 0, 0, .35); max-height: 280px; overflow: auto; }
  li { padding: 7px 10px; border-radius: 6px; cursor: pointer; color: var(--text-primary); font-size: 13.5px;
       white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  li.marcada { background: var(--surface-2); }
  li.recente { color: var(--text-secondary); }
  .relogio { display: inline-block; width: 18px; color: var(--text-secondary); }
</style>
