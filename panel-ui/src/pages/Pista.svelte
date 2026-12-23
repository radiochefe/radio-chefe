<script>

  import { api } from "../lib/api.svelte.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import * as F from "../lib/fmt.js";
  import Icon from "../lib/Icon.svelte";
  import Tracado from "../lib/Tracado.svelte";
  import EnviarPista from "../lib/EnviarPista.svelte";
  import MapaCurvas from "../lib/MapaCurvas.svelte";
  import EvolucaoPista from "../lib/EvolucaoPista.svelte";
  import { limitesSetores, tempoAcumulado } from "../lib/calculos.js";
  import { t } from "../lib/i18n.svelte.js";

  let { id, ir, voltar } = $props();
  let p = $state(null);
  let enviar = $state(false);
  let setores = $state(null);
  api("pista", id).then((r) => {
    p = r;
    const m = r?.melhor_tracado;
    if (m) api("tracado", m.sessao, m.n).then((x) => (setores = x ? limitesSetores(tempoAcumulado(x), m.setores) : null));
  });
</script>

<div class="tela">
  <button class="btn" onclick={voltar}><Icon nome="voltar" tamanho={15} />{t("bv.voltar")}</button>

  {#if !p}
    <Esqueleto tipo="pista" />
  {:else}
    <div class="topo">
      <div class="desenho"><Tracado pontos={p.contorno} tamanho={230} grosso={2.6} /></div>
      <div class="dados">
        <div class="rot">{t("tab.pista")}</div>
        <h1>{F.pista(p.pista)}</h1>
        <div class="linha-dados">
          <span><span class="muted">{t("pis.extensao")}</span> <b class="digitos">{p.comprimento ? `${(p.comprimento / 1000).toFixed(2)} km` : "—"}</b></span>
          <span><span class="muted">{t("pis.total_voltas")}</span> <b class="digitos">{p.voltas}</b></span>
          {#if p.km}<span><span class="muted">{t("pis.km")}</span> <b class="digitos">{F.numero(p.km)} km</b></span>{/if}
          <span><span class="muted">{t("ini.resultado")}</span> <b class="digitos">{p.media_chegada == null ? "—" : "P" + Math.round(p.media_chegada)}</b></span>
        </div>
        <div class="botoes">
          <button class="btn primario" onclick={() => ir("corridas", { filtro: { pista_id: p.pista_id } })}>
            <Icon nome="historico" tamanho={15} />{t(p.salas === 1 ? "pis.historico1" : "pis.historico", { n: p.salas })}</button>

          {#if p.envio === "enviada"}
            <span class="muted enviada"><Icon nome="check" tamanho={14} />{t("env.enviada")}</span>
          {:else if p.envio}
            <button class="btn primario chama" title={t("env.dica")} onclick={() => (enviar = true)}>
              <Icon nome="enviar" tamanho={15} />{t(p.envio === "guardada" ? "env.guardada" : "env.botao")}</button>
          {/if}
        </div>
      </div>
    </div>

    <div class="card">
      <h2><Icon nome="relogio" tamanho={14} />{t("pis.melhores")}</h2>
      <table>
        <thead><tr><th>{t("tab.carro")}</th><th>{t("cl.classe")}</th><th class="num">{t("tab.melhor_volta")}</th><th class="num">{t("pis.sessoes")}</th><th class="num">{t("pis.ultima_vez")}</th></tr></thead>
        <tbody>
          {#each p.carros as c, i}
            <tr>
              <td><span class="carro">{c.carro}{#if i === 0 && c.melhor}<span class="badge marca"><Icon nome="trofeu" tamanho={11} />{t("pis.mais_rapido")}</span>{/if}</span></td>
              <td class="muted">{c.classe}</td>
              <td class="digitos tempo num">{F.tempo(c.melhor)}</td>
              <td class="muted num">{c.sessoes}</td>
              <td class="muted num">{F.dia(c.ultima)}</td>
            </tr>
          {/each}
        </tbody>
      </table>
    </div>

    {#if p.evolucao?.length}

      <div class="card" style="margin-top: 14px" data-teste="evolucao-pista">
        <h2><Icon nome="seta_cima" tamanho={14} />{t("est.evo.titulo_pista")}</h2>
        <EvolucaoPista cartoes={p.evolucao} />
      </div>
    {/if}

    {#if p.mapa}
      <div class="card" style="margin-top: 14px">
        <h2><Icon nome="volta" tamanho={14} />{t("mc.titulo")}</h2>
        <MapaCurvas mapa={p.mapa} {setores} tempos={p.melhor_tracado?.valida ? p.melhor_tracado.setores : null} />
      </div>
    {/if}
  {/if}
</div>

{#if enviar}
  <EnviarPista pista={{ pista_id: p.pista_id, pista: p.pista, comprimento: p.comprimento, curvas: p.mapa.curvas.length, contorno: p.contorno }}
    enviou={(situacao) => (p.envio = situacao)} fechar={() => (enviar = false)} />
{/if}

<style>
  .botoes { display: flex; flex-wrap: wrap; align-items: center; gap: 18px; }
  .enviada { display: inline-flex; gap: 5px; align-items: center; font-size: 13px; }
  .topo { display: flex; gap: 30px; align-items: center; margin: 14px 0 14px; padding: 22px 28px; border-radius: var(--radius);
          border: 1px solid var(--border);
          background: var(--surface-1); }
  .rot { font-size: 11px; text-transform: uppercase; letter-spacing: 0.1em; color: var(--text-muted); font-weight: 600; }
  h1 { margin: 4px 0 12px; font-size: 30px; letter-spacing: -0.01em; }
  .linha-dados { display: flex; gap: 24px; flex-wrap: wrap; margin-bottom: 18px; }
  .linha-dados b { font-size: 19px; margin-left: 4px; }
  .linha-dados .muted { text-transform: uppercase; letter-spacing: 0.04em; font-size: 12px; }
  .tempo { font-size: 17px; }
  .carro { display: inline-flex; gap: 10px; align-items: center; }
  .badge :global(.icone) { display: inline; }
</style>
