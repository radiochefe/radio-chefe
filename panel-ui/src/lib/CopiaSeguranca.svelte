<script>

  import { onDestroy } from "svelte";
  import { api } from "./api.svelte.js";
  import { t, lingua } from "./i18n.svelte.js";

  let { mb, aoTrazer = () => {} } = $props();
  let info = $state(null);
  let est = $state({ fase: "parado" });
  let comGravacoes = $state(true);
  let escolhendo = $state(false);
  let relogio = null;

  const ERROS = ["espaco", "dentro", "nao_e_copia", "vazio", "radio", "falhou"];
  const ocupado = $derived(escolhendo || est.fase === "guardando" || est.fase === "trazendo");
  const pct = $derived(est.total ? Math.floor((100 * est.feito) / est.total) : 0);
  const carregar = () => api("copia_info").then((r) => (info = r)).catch(() => {});
  const quando = (s) => new Date(s).toLocaleString(lingua.atual === "pt-BR" ? "pt-BR" : "en-US", { dateStyle: "short", timeStyle: "short" });

  async function acompanhar() {
    est = await api("copia_estado").catch(() => est);
    if (est.fase === "guardando" || est.fase === "trazendo") relogio = setTimeout(acompanhar, 400);
    else {
      carregar();
      if (est.fase === "pronto" && est.qual === "trazendo") aoTrazer();
    }
  }
  async function pedir(nome, ...args) {
    est = { fase: "parado" };
    escolhendo = true;
    try {
      est = await api(nome, ...args);
    } catch {
      est = { fase: "erro", erro: "falhou" };
    }
    escolhendo = false;
    if (est.fase === "guardando" || est.fase === "trazendo") acompanhar();
  }
  carregar();
  acompanhar();
  onDestroy(() => clearTimeout(relogio));
</script>

{#if info}
  <div class="card copia">
    <h2>{t("cop.titulo")}</h2>
    <p class="muted">{t("cop.dica")}</p>
    <div class="linha">
      <label class="check"><input type="checkbox" bind:checked={comGravacoes} disabled={ocupado} />
        {t("cop.com_gravacoes", { tam: mb(info.bytes_com - info.bytes_sem) })}</label>
      <span class="acoes">
        <button class="btn" disabled={ocupado} onclick={() => pedir("copia_trazer")}>{t("cop.trazer")}</button>
        <button class="btn primario" disabled={ocupado} onclick={() => pedir("copia_guardar", comGravacoes)}>
          {t("cop.guardar")} · {mb(comGravacoes ? info.bytes_com : info.bytes_sem)}</button>
      </span>
    </div>
    <div class="situacao" role="status">
      {#if escolhendo}
        <span class="muted">{t("cop.escolhendo")}</span>
      {:else if ocupado}
        <span>{t(est.fase === "guardando" ? "cop.guardando" : "cop.trazendo", { pct })}</span>
        <div class="barra"><div style="width: {pct}%"></div></div>
      {:else if est.fase === "erro"}
        <span class="ruim">{t(`cop.e_${ERROS.includes(est.erro) ? est.erro : "falhou"}`)}</span>
      {:else if est.fase === "pronto" && est.qual === "guardando"}
        <span class="bom">{t("cop.guardou", { s: est.sessoes, g: est.gravacoes, pasta: est.pasta })}</span>
        {#if est.mesmo_disco}<div class="ruim">{t("cop.mesmo_disco")}</div>{/if}
      {:else if est.fase === "pronto"}
        <span class="bom">{est.sessoes || est.gravacoes ? t("cop.trouxe", { s: est.sessoes, g: est.gravacoes }) : t("cop.trouxe_nada")}</span>
        {#if est.configuracoes}<div class="bom">{t("cop.trouxe_cfg")}</div>{/if}
      {:else}
        <span class="muted">{info.ultima ? t("cop.ultima", { quando: quando(info.ultima) }) : t("cop.nunca")}</span>
      {/if}
    </div>
  </div>
{/if}

<style>
  .copia { margin-bottom: 14px; }
  .linha { display: flex; flex-wrap: wrap; gap: 12px 16px; align-items: center; margin-top: 8px; }
  .check { display: flex; gap: 6px; align-items: center; font-size: 13px; color: var(--text-secondary); }
  .acoes { display: flex; flex-wrap: wrap; gap: 8px; margin-left: auto; }
  .situacao { margin-top: 10px; font-size: 13px; overflow-wrap: anywhere; }
  .bom { color: var(--good-text); }
  .ruim { color: var(--critical); margin-top: 4px; }
  .barra { height: 6px; margin-top: 6px; border-radius: 3px; background: var(--surface-2); overflow: hidden; }
  .barra > div { height: 100%; background: var(--accent); transition: width 0.3s; }
</style>
