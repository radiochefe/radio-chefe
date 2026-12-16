<script>
  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Icon from "../lib/Icon.svelte";
  import Tracado from "../lib/Tracado.svelte";
  import CampoBusca from "../lib/CampoBusca.svelte";
  import { t } from "../lib/i18n.svelte.js";
  import { ordenarPistas, procurarPistas } from "../lib/calculos.js";

  let { ir, inicial = {}, guardar = () => {} } = $props();
  let pistas = $state(null);
  api("pistas").then((p) => (pistas = p));

  let ordem = $state(inicial.ordem ?? "recentes");
  let texto = $state(inicial.texto ?? "");
  $effect(() => guardar({ ordem, texto }));
  const lista = $derived(procurarPistas(ordenarPistas(pistas || [], ordem), texto, (p) => F.pista(p.pista)));
</script>

<div class="tela">
  <div class="cabeca"><div><h1>{t("menu.pistas")}</h1><div class="sub">{t("pis.sub")}</div></div>
    {#if pistas?.length}
      <div class="total" data-teste="total-pistas"><span class="num digitos">{pistas.length}</span>
        <span class="rotulo">{t(pistas.length === 1 ? "pis.total1" : "pis.total")}</span></div>
    {/if}
  </div>

  {#if pistas === null}
    <div class="vazio">{t("comum.carregando")}</div>
  {:else if !pistas.length}
    <div class="card vazio">{t("pis.vazio")}</div>
  {:else}
    <div class="filtros">
      <select bind:value={ordem} aria-label={t("pis.ordem")}>
        {#each ["recentes", "mais", "menos"] as o}<option value={o}>{t(`pis.ordem.${o}`)}</option>{/each}
      </select>
      <CampoBusca bind:value={texto} opcoes={(pistas || []).map((p) => F.pista(p.pista))} campo="pistas" placeholder={t("pis.procurar")} largura="260px" />
      {#if texto}<button class="btn" onclick={() => (texto = "")}>{t("hist.limpar")}</button>{/if}
    </div>
    {#if !lista.length}<div class="card vazio">{t("pis.nenhuma")}</div>{/if}
    <div class="cartoes">
      {#each lista as p (p.pista_id)}
        <div class="card pista">
          <div class="desenho"><Tracado pontos={p.contorno} tamanho={112} /></div>
          <div class="info">
            <h3>{F.pista(p.pista)}</h3>
            <div class="km digitos">{p.comprimento ? `${(p.comprimento / 1000).toFixed(2)} km` : "—"}</div>
            <div class="rodados">{t("pis.rodados", { km: F.numero(p.km, { maximumFractionDigits: 0 }) })}</div>
            <div class="muted ultima">{t("pis.ultima", { dia: F.dia(p.ultima) })}</div>
            <button class="btn" onclick={() => ir("pista", { id: p.pista_id })}>{t("pis.detalhes")} <Icon nome="voltar" tamanho={14} /></button>
          </div>
        </div>
      {/each}
    </div>
  {/if}
</div>

<style>
  .total { display: flex; align-items: center; gap: 12px; padding: 8px 18px; border-radius: 14px; background: var(--brand-soft);
    border: 1px solid color-mix(in srgb, var(--brand) 25%, transparent); }
  .num { font-size: 32px; font-weight: 700; line-height: 1.1; color: var(--brand); }
  .rotulo { font-size: 13px; line-height: 1.25; color: var(--text-secondary); max-width: 80px; }
  .cartoes { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
  .pista { display: flex; gap: 18px; align-items: center; padding: 16px 18px; }
  .info { display: flex; flex-direction: column; gap: 3px; min-width: 0; align-items: flex-start; }
  h3 { margin: 0; font-size: 16px; }
  .km { font-size: 22px; font-weight: 600; margin-top: 2px; }
  .rodados { font-size: 13px; color: var(--text-secondary); }
  .ultima { font-size: 12px; margin-bottom: 10px; }
  .btn :global(.icone) { transform: rotate(180deg); }
</style>
