<script>

  import { api } from "../lib/api.svelte.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import SessaoLinha from "../lib/SessaoLinha.svelte";
  import Icon from "../lib/Icon.svelte";
  import * as F from "../lib/fmt.js";
  import { t } from "../lib/i18n.svelte.js";

  let { ir } = $props();
  let dados = $state(null);
  let nome = $state("");
  api("inicio").then((d) => (dados = d));
  api("perfil").then((p) => (nome = p.nome)).catch(() => {});

</script>

{#snippet porcento(n, total, texto)}
  {#if total}<span class="pct" title={t(texto, { pct: F.pct(n, total) })}>{F.pct(n, total)}</span>{/if}
{/snippet}

<div class="tela">
  <div class="cabeca">
    <div>
      <h1>{nome ? t("ini.ola", { nome }) : t("menu.inicio")}</h1>
      <div class="sub">{t("ini.sub")}</div>
    </div>
    <div class="acoes"><button class="btn" onclick={() => ir("corridas")}><Icon nome="historico" tamanho={15} />{t("ini.historico")}</button></div>
  </div>

  {#if !dados}
    <Esqueleto tipo="perfil" />
  {:else if !dados.tem_dados || !dados.ultimas.length}
    <div class="card vazio">
      {t("ini.vazio")}
    </div>
  {:else}
    {@const e = dados.estatisticas}
    {@const sinal = (v) => (v == null ? "—" : (Math.round(v) > 0 ? "+" : "") + Math.round(v))}
    {@const media = (v) => (v == null ? "—" : "P" + Math.round(v))}

    <div class="tiles perfil quatro">
      <div class="tile"><div class="label"><Icon nome="trofeu" tamanho={13} />{t("ini.vitorias")}</div><div class="value">{e.vitorias}{@render porcento(e.vitorias, e.corridas, "est.das_corridas")}</div>
        <div class="sub">{t("ini.vitorias_sub")}</div></div>
      <div class="tile"><div class="label"><Icon nome="podio" tamanho={13} />{t("ini.podios")}</div><div class="value">{e.podios}{@render porcento(e.podios, e.corridas, "est.das_corridas")}</div>
        <div class="sub">{t("ini.podios_sub")}</div></div>
      <div class="tile"><div class="label"><Icon nome="podio" tamanho={13} />Top 5</div><div class="value">{e.top5}{@render porcento(e.top5, e.corridas, "est.das_corridas")}</div>
        <div class="sub">{t("ini.top5_sub")}</div></div>
      <div class="tile"><div class="label"><Icon nome="corridas" tamanho={13} />{t("ini.resultado")}</div><div class="value">{media(e.media_chegada)}</div>
        <div class="sub">{t("ini.resultado_sub")}</div></div>
    </div>
    <div class="tiles perfil quatro">
      <div class="tile"><div class="label"><Icon nome="relogio" tamanho={13} />Poles</div><div class="value">{e.poles}{@render porcento(e.poles, e.qualis, "est.das_qualis")}</div>
        <div class="sub">{t("ini.poles_sub")}</div></div>
      <div class="tile"><div class="label"><Icon nome="raio" tamanho={13} />{t("ini.vmr")}</div><div class="value">{e.voltas_rapidas}{@render porcento(e.voltas_rapidas, e.corridas, "est.das_corridas")}</div>
        <div class="sub">{t("ini.vmr_sub")}</div></div>
      <div class="tile"><div class="label"><Icon nome="seta_cima" tamanho={13} />{t("ini.ganhas")}</div><div class="value">{sinal(e.ganho_medio)}</div>
        <div class="sub">{t("ini.ganhas_sub")}</div></div>
      <div class="tile"><div class="label"><Icon nome="volante" tamanho={13} />{t("ini.quali")}</div><div class="value">{media(e.media_quali)}</div>
        <div class="sub">{t(e.qualis === 1 ? "ini.quali_sub1" : "ini.quali_sub", { n: e.qualis })}</div></div>
    </div>

    <div class="card" style="margin-top: 16px">
      <h2><Icon nome="corridas" tamanho={14} />{t("ini.ultimas")}</h2>
      <div class="rola-x"><table>
        <thead><tr><th>{t("tab.quando")}</th><th>{t("tab.pista")}</th><th>{t("tab.carro")}</th><th style="text-align:center">{t("tab.sessoes")}</th><th class="centro">{t("tab.ganho")}</th><th class="num">{t("tab.melhor_volta")}</th><th aria-label={t("sl.favorita")}></th></tr></thead>
        <tbody>
          {#each dados.ultimas as s (s.id)}
            <SessaoLinha {s} onclick={() => ir("corrida", { id: s.id })} />
          {/each}
        </tbody>
      </table></div>
    </div>
  {/if}
</div>

<style>

  .pct { position: absolute; top: 12px; right: 14px; font-size: 13px; line-height: 1.2; font-weight: 600; letter-spacing: 0; color: var(--text-secondary); }
  .tiles.quatro { grid-template-columns: repeat(4, minmax(0, 1fr)); }
  .tiles.quatro + .tiles.quatro { margin-top: 12px; }
  .tiles.quatro + .tiles.quatro .value { color: var(--text-primary); }

  th.centro { text-align: center; padding-left: clamp(10px, 3vw - 8px, 40px); padding-right: clamp(10px, 3vw - 8px, 40px); }
  .rola-x { overflow-x: auto; }
</style>
