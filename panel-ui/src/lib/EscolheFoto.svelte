<script>

  import { api } from "./api.svelte.js";
  import FundoFoto from "./FundoFoto.svelte";
  import { encolher } from "./foto.js";
  import { t } from "./i18n.svelte.js";
  let { foto = $bindable(null), sortear = false } = $props();
  let tema = $state("");
  const temas = $derived([...new Set(galeria.map((g) => g.tema))]), vistas = $derived(galeria.filter((g) => !tema || g.tema === tema));
  let arquivo, erro = $state(false), galeria = $state.raw([]), marcada = $state(null), pega = null;
  async function daGaleria({ id, y }) {
    const src = await api("foto_de_corrida", id);
    if (src) { marcada = id; erro = false; foto = { src, x: 50, y, z: 1 }; }
  }
  $effect(() => {
    api("fotos_de_corrida").then((g) => {
      galeria = g || [];
      if (sortear && !foto && galeria.length) daGaleria(galeria[Math.floor(Math.random() * galeria.length)]);
    });
  });
  const lim = (v) => Math.max(0, Math.min(100, v));
  async function escolheu(e) {
    const f = e.target.files?.[0];
    e.target.value = "";
    if (!f) return;
    erro = false;
    try { foto = { src: await encolher(f), x: 50, y: 50, z: 1 }; marcada = null; } catch { erro = true; }
  }
  const desce = (e) => { pega = { x: e.clientX, y: e.clientY, fx: foto.x, fy: foto.y }; e.currentTarget.setPointerCapture(e.pointerId); };
  function anda(e) {
    if (!pega) return;
    const r = e.currentTarget.getBoundingClientRect(), k = 100 / foto.z;
    foto = { ...foto, x: lim(pega.fx - ((e.clientX - pega.x) / r.width) * k), y: lim(pega.fy - ((e.clientY - pega.y) / r.height) * k) };
  }
  const SETAS = { ArrowLeft: [-3, 0], ArrowRight: [3, 0], ArrowUp: [0, -3], ArrowDown: [0, 3] };
  function tecla(e) {
    const s = SETAS[e.key];
    if (s) { e.preventDefault(); foto = { ...foto, x: lim(foto.x + s[0]), y: lim(foto.y + s[1]) }; }
  }
</script>

<div class="escolhe-foto">
  <input type="file" accept="image/*" bind:this={arquivo} onchange={escolheu} hidden data-teste="foto-arquivo" />
  {#if foto}

    <div class="janela" role="group" tabindex="0" aria-label={t("camp.foto_arraste")} onpointerdown={desce} onpointermove={anda} onpointerup={() => (pega = null)}
      onpointercancel={() => (pega = null)} onkeydown={tecla} data-teste="foto-janela"><FundoFoto {foto} sombra={false} /><span>{t("camp.foto_arraste")}</span></div>
    <label>{t("camp.foto_zoom")}<input type="range" min="1" max="4" step="0.05" value={foto.z} oninput={(e) => (foto = { ...foto, z: Number(e.target.value) })} data-teste="foto-zoom" /></label>
    <div class="botoes"><button type="button" class="btn mini" onclick={() => arquivo.click()}>{t("camp.foto_trocar")}</button>
      <button type="button" class="btn mini" onclick={() => { foto = null; marcada = null; }} data-teste="foto-tirar">{t("camp.foto_tirar")}</button></div>
  {:else}<button type="button" class="btn mini" onclick={() => arquivo.click()} data-teste="foto-por">{t("camp.foto_por")}</button>{/if}
  {#if galeria.length}<div class="temas" role="group" aria-label={t("camp.foto_temas")}>{#each ["", ...temas] as x (x)}<button type="button" class:s={tema === x} aria-pressed={tema === x} onclick={() => (tema = x)} data-teste="foto-tema-{x || 'todas'}">{t(x ? `camp.foto_tema.${x}` : "camp.foto_todas")}</button>{/each}</div>
  <div class="galeria" role="group" aria-label={t("camp.foto_galeria")} data-teste="foto-galeria">
    {#each vistas as g, i (g.id)}<button type="button" class:s={marcada === g.id} aria-pressed={marcada === g.id} aria-label="{t(`camp.foto_tema.${g.tema}`)} {i + 1}" title={t(`camp.foto_tema.${g.tema}`)} onclick={() => daGaleria(g)}><img src={g.src} alt="" loading="lazy" draggable="false" /></button>{/each}
  </div>{/if}
  {#if erro}<div class="erro">{t("camp.foto_erro")}</div>{/if}
</div>

<style>
  .escolhe-foto { display: grid; gap: 10px; justify-items: start; }
  .janela { position: relative; width: 100%; height: 118px; border-radius: 12px; overflow: hidden; cursor: grab; touch-action: none; user-select: none; }
  .janela:active { cursor: grabbing; }
  .janela > span { position: absolute; left: 10px; bottom: 8px; padding: 3px 9px; border-radius: 999px; background: rgb(0 0 0 / 0.6); color: #fff; font-size: 12px; pointer-events: none; }
  label { display: flex; align-items: center; gap: 12px; width: 100%; font-size: 13.5px; color: var(--text-secondary); } input[type="range"] { flex: 1; accent-color: var(--brand); }
  .temas { display: flex; flex-wrap: wrap; gap: 5px; } .temas button { border: 1px solid var(--border-strong); border-radius: 999px; padding: 3px 10px; background: none; color: var(--text-secondary); font: inherit; font-size: 12.5px; cursor: pointer; }
  .temas button:hover { color: var(--text-primary); } .temas .s, .temas .s:hover { background: var(--text-primary); border-color: var(--text-primary); color: var(--surface-1); }
  .galeria { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; width: 100%; grid-auto-rows: max-content; max-height: 222px; overflow-y: auto; padding: 3px; box-sizing: border-box; }
  .galeria button { padding: 0; border: 0; border-radius: 8px; overflow: hidden; cursor: pointer; background: var(--surface-2); outline: 2px solid transparent; outline-offset: 1px; }
  .galeria button:hover { outline-color: var(--border-strong); } .galeria button:focus-visible, .galeria .s { outline-color: var(--brand); }
  .galeria img { width: 100%; aspect-ratio: 16 / 9; object-fit: cover; display: block; }
  .botoes { display: flex; gap: 8px; } .erro { color: var(--critical-text); font-size: 13px; }
</style>
