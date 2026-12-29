<script>

  import { api } from "./api.svelte.js";
  import * as F from "./fmt.js";
  import { CORES } from "./camp.js";
  import { t } from "./i18n.svelte.js";
  import Tracado from "./Tracado.svelte";
  let { camp, fechar, manual, documento, metade = false } = $props();
  let lista = $state(null), marcadas = $state([]), busca = $state(""), quantas = $state(20), erro = $state(false), ocupado = $state(false);

  api("campeonato_candidatas", camp.id).then((l) => (lista = l)).catch(() => (lista = []));
  const limpo = (x) => (x || "").toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, "").replaceAll("_", " ");

  let todas = $state(false);
  const etapa = $derived((camp.rodadas?.at(-1)?.[0] || 0) + (metade ? 0 : 1));
  const pista = $derived(camp.regras.calendario?.[etapa - 1]?.nome || "");
  const sabe = $derived((lista || []).some((c) => c.daqui));
  const certas = $derived.by(() => { const l = (lista || []).filter((c) => !c.tem); const p = l.filter((c) => c.daqui === "proxima"); return p.length ? p : l.filter((c) => c.daqui === "depois"); });
  const base = $derived(!sabe || todas || busca.trim() ? lista || [] : certas);
  const vistas = $derived(base.filter((c) => limpo(`${c.pista} ${c.carro} ${c.classe}`).includes(limpo(busca.trim()))));
  const faltam = $derived(camp.regras.etapas_previstas - (camp.rodadas?.at(-1)?.[0] || 0));
  const trocar = (id) => (marcadas = marcadas.includes(id) ? marcadas.filter((x) => x !== id) : [...marcadas, id]);
  async function adicionar() {
    ocupado = true; erro = false;
    for (const id of [...marcadas]) {
      if ((await api("campeonato_corrida", camp.id, id, true)).ok) marcadas = marcadas.filter((x) => x !== id);
      else erro = true;
    }
    ocupado = false;
    if (!erro) fechar();
  }
</script>

<svelte:window onkeydown={(e) => e.key === "Escape" && !ocupado && fechar()} />
<div class="fundo" role="presentation" onclick={(e) => e.target === e.currentTarget && !ocupado && fechar()}>
  <div class="dialogo card" role="dialog" aria-modal="true" aria-labelledby="add-t" style:--cor={CORES[camp.cor]} data-teste="adicionar-corridas">
    <h2 id="add-t">{t("camp.add_titulo", { nome: camp.nome })}</h2>
    <div class="muted">{t("camp.add_sub")}{faltam > 0 ? ` ${t(faltam === 1 ? "camp.faltam1" : "camp.faltam", { n: faltam })}` : ""}</div>
    {#if sabe && lista !== null}<div class="so" data-teste="add-filtro"><span>{todas ? t("camp.add_todas") : pista ? t("camp.add_so", { n: etapa, pista }) : t("camp.add_so_carro")}</span>
      <button class="btn mini" onclick={() => (todas = !todas)} data-teste="add-todas">{t(todas ? "camp.add_ver_so" : "camp.add_ver_todas")}</button></div>{/if}
    <input type="text" bind:value={busca} placeholder={t("camp.add_busca")} aria-label={t("camp.add_busca")} />
    <div class="rolar">
      {#if lista === null}<div class="vazio">{t("comum.carregando")}</div>
      {:else}
        {#each vistas.slice(0, quantas) as c (c.id)}
          <label class:ja={c.tem}><input type="checkbox" checked={c.tem || marcadas.includes(c.id)} disabled={c.tem || ocupado} onchange={() => trocar(c.id)} />
            <span class="d">{#if c.contorno}<Tracado pontos={c.contorno} tamanho={44} grosso={5} carro={false} />{/if}</span>
            <span class="meio"><b>{F.pista(c.pista)}</b><small>{F.data(c.inicio)} · {F.carroCurto(c.carro)} · {t(c.carros === 1 ? "camp.carro1" : "camp.carros", { n: c.carros })}{c.tem ? ` · ${t("camp.add_ja")}` : ""}</small></span>
            <span class="pp">{F.pos(c.pos)}</span></label>
        {:else}<div class="vazio">{t(sabe && !todas && !busca.trim() ? "camp.add_nada_aqui" : "camp.add_nada")}</div>{/each}
        {#if vistas.length > quantas}<button class="btn mini" onclick={() => (quantas += 40)}>{t("comum.mais", { n: vistas.length - quantas })} ▼</button>{/if}
      {/if}
    </div>
    {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}
    <div class="fim"><button class="btn a-mao" disabled={ocupado} onclick={manual} data-teste="etapa-a-mao">{t("camp.man_abrir")}</button><button class="btn a-doc" disabled={ocupado} onclick={documento} data-teste="etapa-documento">{t("camp.doc_abrir")}</button><button class="btn" disabled={ocupado} onclick={fechar}>{t("cmd.cancelar")}</button>
      <button class="btn primario" disabled={!marcadas.length || ocupado} onclick={adicionar} data-teste="adicionar-sim">{marcadas.length > 1 ? t("camp.add_n", { n: marcadas.length }) : t("camp.add_1")}</button></div>
  </div>
</div>

<style>
  .fundo { position: fixed; inset: 0; background: var(--overlay); display: grid; place-items: center; z-index: 60; padding: 20px; }
  .dialogo { width: min(760px, 100%); max-height: calc(100vh - 40px); display: flex; flex-direction: column; gap: 12px; box-sizing: border-box; }
  .so { display: flex; align-items: center; justify-content: space-between; gap: 12px; font-size: 14px; }
  h2 { margin: 0; font-size: 20px; text-transform: none; letter-spacing: 0; color: var(--text-primary); }
  input[type="checkbox"] { accent-color: var(--cor); width: 17px; height: 17px; }
  .rolar { overflow-y: auto; min-height: 120px; }
  label { display: grid; grid-template-columns: 22px 50px 1fr auto; gap: 14px; align-items: center; padding: 9px 4px; border-top: 1px solid var(--border); cursor: pointer; }
  label:hover:not(.ja) { background: var(--surface-2); }
  .ja { opacity: 0.55; cursor: default; }
  .d { display: grid; height: 44px; }
  .meio { min-width: 0; } b { display: block; }
  small { color: var(--text-muted); font-size: 13px; }
  .pp { font-family: var(--num); font-size: 18px; font-weight: 700; }
  .fim { display: flex; justify-content: flex-end; gap: 10px; }
  .a-doc { margin-right: auto; }
  .erro { color: var(--critical-text); }
</style>
