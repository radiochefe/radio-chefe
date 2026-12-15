<script>

  import { onDestroy } from "svelte";
  import { api } from "./api.svelte.js";
  import Icon from "./Icon.svelte";
  import { t } from "./i18n.svelte.js";

  let { microfone = "", saida = "" } = $props();
  const BARRAS = 36;
  let e = $state({ fase: "parado", nivel: 0 });
  let tocando = $state(false);
  let vez = 0;
  let relogioTocar;

  const ativo = $derived(e.fase === "abrindo" || e.fase === "ouvindo");
  const acesas = $derived(Math.round((e.nivel || 0) * BARRAS));
  const recado = $derived(e.fase === "abrindo" ? t("mic.abrindo") : e.fase === "ouvindo" ? t(e.ouviu ? "mic.ouvindo_voz" : "mic.fale")
    : e.fase === "pronto" ? t(`mic.${e.resultado}`) : "");
  const bom = $derived(e.resultado === "ok" || (e.fase === "ouvindo" && e.ouviu));

  async function testar() {
    const minha = ++vez;
    tocando = false;
    e = { fase: "abrindo", nivel: 0 };
    try {
      let r = await api("mic_teste_comecar", microfone || null);
      while (minha === vez) {
        e = r;
        if (r.fase !== "ouvindo") break;
        await new Promise((ok) => setTimeout(ok, 80));
        if (minha === vez) r = await api("mic_teste_estado");
      }
    } catch {
      if (minha === vez) e = { fase: "pronto", nivel: 0, resultado: "sem_microfone" };
    }
  }
  async function parar() {
    const minha = ++vez;
    const r = await api("mic_teste_parar");
    if (minha === vez) e = r;
  }
  async function ouvir() {
    const r = await api("mic_teste_ouvir", saida || null);
    if (!r?.ok) return;
    tocando = true;
    clearTimeout(relogioTocar);
    relogioTocar = setTimeout(() => (tocando = false), r.segundos * 1000);
  }
  function soltar() {
    vez++;
    clearTimeout(relogioTocar);
    api("mic_teste_soltar").catch(() => {});
  }

  let anterior;
  $effect(() => {
    if (anterior !== undefined && anterior !== microfone) {
      soltar();
      tocando = false;
      e = { fase: "parado", nivel: 0 };
    }
    anterior = microfone;
  });
  onDestroy(soltar);
</script>

<div class="teste-mic">
  <div class="linha-teste">
    <button type="button" class="btn" disabled={e.fase === "abrindo"} onclick={() => (e.fase === "ouvindo" ? parar() : testar())}>
      <Icon nome="microfone" tamanho={15} />{e.fase === "ouvindo" ? t("mic.parar") : t("mic.testar")}</button>
    <div class="barras" class:ativo aria-hidden="true">
      {#each { length: BARRAS } as _, i}<span class:acesa={i < acesas}></span>{/each}
    </div>
  </div>
  <div class="recado" class:bom class:ruim={e.fase === "pronto" && !bom} role="status">{recado || t("mic.nota")}</div>
  {#if e.usou}<div class="recado">{t("mic.usou", { nome: e.usou })}</div>{/if}
  {#if e.fase === "pronto" && e.tem_audio}
    <button type="button" class="btn fantasma" disabled={tocando} onclick={ouvir}><Icon nome="volume" tamanho={15} />{t("mic.ouvir")}</button>
  {/if}
</div>

<style>
  .teste-mic { display: flex; flex-direction: column; align-items: flex-start; gap: 8px; margin-top: 12px; width: 100%; max-width: 520px; }
  .linha-teste { display: flex; align-items: center; gap: 14px; width: 100%; }
  .linha-teste .btn { flex: none; }
  .barras { display: flex; flex: 1; gap: 4px; height: 22px; min-width: 0; }
  .barras span { flex: 1; max-width: 5px; border-radius: 99px; background: var(--surface-3); transition: background 0.08s linear; }
  .barras span.acesa { background: #28c25a; }
  .recado { font-size: 12.5px; line-height: 1.5; color: var(--text-muted); text-align: left; }
  .recado.bom { color: var(--text-primary); font-weight: 600; }
  .recado.ruim { color: var(--text-primary); }
</style>
