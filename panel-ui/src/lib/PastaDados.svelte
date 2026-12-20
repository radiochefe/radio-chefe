<script>

  import { onDestroy } from "svelte";
  import { api } from "./api.svelte.js";
  import { t } from "./i18n.svelte.js";

  let { mb } = $props();
  let info = $state(null);
  let est = $state({ fase: "parado" });
  let escolhendo = $state(false);
  let relogio = null;

  const ERROS = ["mesma", "dentro", "ocupada", "espaco", "nuvem", "vazio", "radio", "falhou"];
  const ocupado = $derived(escolhendo || est.fase === "mudando");
  const pct = $derived(est.total ? Math.floor((100 * est.feito) / est.total) : 0);
  const carregar = () => api("pasta_info").then((r) => (info = r)).catch(() => {});

  async function acompanhar() {
    est = await api("pasta_estado").catch(() => est);
    if (est.fase === "mudando") relogio = setTimeout(acompanhar, 400);
    else carregar();
  }
  async function mudar() {
    est = { fase: "parado" };
    escolhendo = true;
    try {
      est = await api("pasta_mudar");
    } catch {
      est = { fase: "erro", erro: "falhou" };
    }
    escolhendo = false;
    if (est.fase === "mudando") acompanhar();
    else carregar();
  }
  async function desistir() {
    info = await api("pasta_cancelar").catch(() => info);
    est = { fase: "parado" };
  }
  carregar();
  acompanhar();
  onDestroy(() => clearTimeout(relogio));
</script>

{#if info?.disponivel}
  <div class="card pasta" data-teste="pasta-dados">
    <h2>{t("pas.titulo")}</h2>
    <p class="muted">{t("pas.dica")}</p>
    <div class="linha">
      <div class="onde">
        <div><span class="muted">{t("pas.agora")}</span> <b>{info.pasta}</b></div>
        <div class="muted">{t("pas.tamanho", { tam: mb(info.bytes) })}{#if info.livre != null}{" · "}{t("pas.livre", { tam: mb(info.livre) })}{/if}</div>
      </div>
      <span class="acoes">
        {#if info.pendente && !ocupado}<button class="btn" onclick={desistir}>{t("pas.desistir")}</button>{/if}
        <button class="btn primario" disabled={ocupado || !!info.pendente} onclick={mudar}>{t("pas.mudar")}</button>
      </span>
    </div>
    <div class="situacao" role="status">
      {#if escolhendo}
        <span class="muted">{t("pas.escolhendo")}</span>
      {:else if ocupado}
        <span>{t("pas.copiando", { pct })}</span>
        <div class="barra"><div style="width: {pct}%"></div></div>
      {:else if est.fase === "erro"}
        <span class="ruim">{t(`pas.e_${ERROS.includes(est.erro) ? est.erro : "falhou"}`)}</span>
      {:else if info.pendente}
        <span class="bom">{t("pas.pendente", { pasta: info.pendente })}</span>
      {:else if !info.padrao}
        <span class="muted">{t("pas.voltar")}</span>
      {/if}
    </div>
  </div>
{/if}

<style>
  .pasta { margin-bottom: 14px; }
  .linha { display: flex; flex-wrap: wrap; gap: 12px 16px; align-items: center; margin-top: 8px; }
  .onde { font-size: 13px; overflow-wrap: anywhere; display: grid; gap: 3px; }
  .acoes { display: flex; flex-wrap: wrap; gap: 8px; margin-left: auto; }
  .situacao { margin-top: 10px; font-size: 13px; overflow-wrap: anywhere; }
  .bom { color: var(--good-text); }
  .ruim { color: var(--critical); }
  .barra { height: 6px; margin-top: 6px; border-radius: 3px; background: var(--surface-2); overflow: hidden; }
  .barra > div { height: 100%; background: var(--accent); transition: width 0.3s; }
</style>
