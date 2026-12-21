<script>
  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Icon from "../lib/Icon.svelte";
  import Tracado from "../lib/Tracado.svelte";
  import { fade } from "svelte/transition";
  import CampoBusca from "../lib/CampoBusca.svelte";
  import Bandeira from "../lib/Bandeira.svelte";
  import SeletorPais from "../lib/SeletorPais.svelte";
  import { t, lingua } from "../lib/i18n.svelte.js";
  import { nomePais, paisDaPista, paisesDasPistas, palavraDoPais } from "../lib/paises.js";
  import { ordenarPistas, procurarPistas } from "../lib/calculos.js";

  let { ir, inicial = {}, guardar = () => {} } = $props();
  let pistas = $state(null);
  api("pistas").then((p) => (pistas = p));

  let ordem = $state(inicial.ordem ?? "recentes");
  let texto = $state(inicial.texto ?? "");
  let pais = $state(inicial.pais ?? "");
  $effect(() => guardar({ ordem, texto, pais }));
  const ingles = $derived(lingua.atual !== "pt-BR");
  const paises = $derived(paisesDasPistas(pistas, ingles));

  const sorteio = $derived((pistas || []).filter((p) => p.contorno)
    .map((p) => [Math.random(), p]).sort((a, b) => a[0] - b[0]).map(([, p]) => p));
  let vez = $state(0);
  $effect(() => {
    const n = sorteio.length;
    if (n < 2) return;
    const id = setInterval(() => (vez = (vez + 1) % n), 3000);
    return () => clearInterval(id);
  });
  const girando = $derived(sorteio[vez]);
  const kmTotal = $derived((pistas || []).reduce((s, p) => s + (p.km || 0), 0));
  const favorita = $derived((pistas || []).reduce((m, p) => (!m || (p.km || 0) > (m.km || 0) ? p : m), null));
  const lista = $derived(procurarPistas(ordenarPistas(pistas || [], ordem).filter((p) => !pais || paisDaPista(p) === pais), texto,
    (p) => F.pista(p.pista), (p, w) => palavraDoPais(paisDaPista(p), w)));
</script>

<div class="tela">
  <div class="cabeca"><div><h1>{t("menu.pistas")}</h1><div class="sub">{t("pis.sub")}</div></div>
  </div>

  {#if pistas === null}
    <div class="vazio">{t("comum.carregando")}</div>
  {:else if !pistas.length}
    <div class="card vazio">{t("pis.vazio")}</div>
  {:else}

    <div class="placas">
      <div class="placa" data-teste="total-pistas">

        <span class="icone">
          {#key girando?.pista_id}<span class="giro" in:fade={{ duration: 400 }}><Tracado pontos={girando?.contorno} tamanho={36} grosso={6} carro={false} /><!-- só o traçado, sem o ponto do carro (piloto, 2026-12-19) --></span>{/key}
        </span>
        <div><div class="num digitos">{pistas.length}</div>
          <div class="rotulo">{t(pistas.length === 1 ? "pis.total1" : "pis.total")}</div></div>
      </div>
      <div class="placa">
        <span class="icone"><Icon nome="distancia" tamanho={22} /></span>
        <div><div class="num digitos">{F.numero(kmTotal, { maximumFractionDigits: 0 })} <small>km</small></div>
          <div class="rotulo">{t("pis.km_total")}</div></div>
      </div>
      {#if favorita}
        <div class="placa">
          <span class="icone"><Icon nome="estrela" tamanho={22} /></span>
          <div class="favorita"><div class="num nome">{F.pista(favorita.pista)}</div>
            <div class="rotulo">{t("pis.favorita", { km: F.numero(favorita.km, { maximumFractionDigits: 0 }) })}</div></div>
        </div>
      {/if}
    </div>
    <div class="filtros fixos">
      <select bind:value={ordem} aria-label={t("pis.ordem")}>
        {#each ["recentes", "mais", "menos"] as o}<option value={o}>{t(`pis.ordem.${o}`)}</option>{/each}
      </select>
      {#if paises.length}<SeletorPais bind:value={pais} {paises} total={pistas.length} />{/if}
      <CampoBusca bind:value={texto} opcoes={[...paises.map((p) => p.nome), ...(pistas || []).map((p) => F.pista(p.pista))]} campo="pistas" placeholder={t("pis.procurar")} largura="260px" />
      {#if texto || pais}<button class="btn" onclick={() => { texto = ""; pais = ""; }}>{t("hist.limpar")}</button>{/if}
    </div>
    {#if !lista.length}<div class="card vazio">{t("pis.nenhuma")}</div>{/if}
    <div class="cartoes">
      {#each lista as p (p.pista_id)}
        {@const c = paisDaPista(p)}
        <div class="card pista">
          <div class="desenho"><Tracado pontos={p.contorno} tamanho={112} /></div>
          <div class="info">
            <h3>{F.pista(p.pista)}</h3>
            {#if c}<div class="pais"><Bandeira pais={c} tamanho={18} />{nomePais(c, ingles)}</div>{/if}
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
  .placas { display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 14px; margin: 4px 0 16px; }
  .placa { display: flex; align-items: center; gap: 14px; padding: 14px 18px; border-radius: 14px;
    background: var(--surface-1); border: 1px solid var(--border); box-shadow: var(--shadow); min-width: 0; }
  .placa .icone { display: grid; place-items: center; width: 44px; height: 44px; border-radius: 12px; flex: none;
    color: var(--brand); background: var(--brand-soft); }
  .placa .num { font-size: 26px; font-weight: 700; line-height: 1.1; letter-spacing: -0.01em; color: var(--text-primary); }
  .placa .num small { font-size: 14px; font-weight: 600; color: var(--text-secondary); }
  .placa .num.nome { font-size: 19px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .placa .favorita { min-width: 0; }
  .placa .rotulo { font-size: 13px; color: var(--text-secondary); margin-top: 2px; }
  .placa .icone { position: relative; overflow: hidden; }
  .giro { position: absolute; inset: 0; display: grid; place-items: center; }
  .cartoes { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 14px; }
  .pista { display: flex; gap: 18px; align-items: center; padding: 16px 18px; }
  .info { display: flex; flex-direction: column; gap: 3px; min-width: 0; align-items: flex-start; }
  h3 { margin: 0; font-size: 16px; }
  .km { font-size: 22px; font-weight: 600; margin-top: 2px; }
  .pais { display: flex; align-items: center; gap: 7px; font-size: 12.5px; color: var(--text-secondary); margin-top: 2px; }
  .rodados { font-size: 13px; color: var(--text-secondary); }
  .ultima { font-size: 12px; margin-bottom: 10px; }
  .btn :global(.icone) { transform: rotate(180deg); }
</style>
