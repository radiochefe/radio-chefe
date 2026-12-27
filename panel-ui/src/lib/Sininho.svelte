<script>

  import Icon from "./Icon.svelte";
  import Tracado from "./Tracado.svelte";
  import * as F from "./fmt.js";
  import { api } from "./api.svelte.js";
  import { t, lingua } from "./i18n.svelte.js";

  let { ir } = $props();
  let dados = $state(window.__sino || { itens: [], nao_lidas: 0 });
  let aberto = $state(false);
  let naoLidasAoAbrir = $state(new Set());
  let instalando = $state(false);
  let caixa;
  let listaEl = $state(null);

  function portal(node) {
    document.body.appendChild(node);
    return { destroy() { node.remove(); } };
  }

  async function carregar() {
    if (window.__sino) return;
    try { dados = await api("notificacoes"); } catch {  }
  }
  carregar();
  const relogio = setInterval(carregar, 60_000);
  $effect(() => () => clearInterval(relogio));

  async function alternar() {
    aberto = !aberto;
    if (!aberto) return;
    await carregar();
    naoLidasAoAbrir = new Set(dados.itens.filter((i) => !i.lida).map((i) => i.id));
    if (naoLidasAoAbrir.size) {
      if (window.__sino) dados = { ...dados, nao_lidas: 0, itens: dados.itens.map((i) => ({ ...i, lida: true })) };
      else try { dados = await api("notificacoes_lidas", [...naoLidasAoAbrir]); } catch {  }
    }
  }

  async function instalar() {
    instalando = true;
    try { const r = await api("atualizacao_instalar"); if (!r?.ok) instalando = false; } catch { instalando = false; }
  }

  let verificando = $state(false);
  let resultado = $state("");
  async function verificar() {
    verificando = true;
    resultado = "";
    try {
      const r = await api("atualizacao_verificar");
      if (!r?.ok) { resultado = t(r?.motivo === "sessao" ? "sino.ver_sessao" : "sino.ver_loja"); return; }
      const ate = Date.now() + 30 * 60_000;
      do {
        await new Promise((ok) => setTimeout(ok, 1500));
        dados = await api("notificacoes");
      } while (["procurando", "baixando"].includes(dados.situacao) && Date.now() < ate);
      resultado = dados.situacao === "erro" ? t("sino.ver_erro")
        : dados.pendente ? t("sino.ver_baixada", { v: dados.pendente })
        : dados.encontrada ? t("sino.ver_disponivel", { v: dados.encontrada })
        : t("sino.ver_em_dia");
    } catch {
      resultado = t("sino.ver_erro");
    } finally {
      verificando = false;
    }
  }

  async function semPistas() {
    try { dados = await api("notificacoes_lidas", ["pistas:nao"]); } catch {  }
  }

  let ocupado = $state(false), falhou = $state("");
  async function noCampeonato(i, c) {
    ocupado = true; falhou = "";
    try {
      const r = await api("campeonato_corrida", c.id, i.sessao, true);
      if (!r?.ok) { falhou = i.id; return; }
      aberto = false;
      ir("campeonato", { id: c.id, vez: Date.now() });
      carregar();
    } catch { falhou = i.id; } finally { ocupado = false; }
  }
  async function naoEh(i) {
    ocupado = true;
    try { for (const c of i.campeonatos) await api("campeonato_salvar", c.id, { nao_e: i.sessao }); await carregar(); }
    catch { falhou = i.id; } finally { ocupado = false; }
  }

  function fora(e) {
    if (aberto && caixa && !caixa.contains(e.target) && !listaEl?.contains(e.target)) aberto = false;
  }
  const tecla = (e) => { if (e.key === "Escape") aberto = false; };

  const local = () => (lingua.atual === "en" ? "en-US" : "pt-BR");
  const dataCurta = (iso) => {
    if (!iso) return "";
    const d = new Date(iso.length <= 10 ? iso + "T12:00:00" : iso);
    return isNaN(d) ? "" : d.toLocaleDateString(local(), { day: "numeric", month: "short" });
  };
  const quando = (s) => (s ? new Date(s * 1000).toLocaleDateString(local(), { day: "numeric", month: "short" }) : "");
</script>

<svelte:window onclick={fora} onkeydown={tecla} />

<div class="sino" bind:this={caixa}>
  <button class="botao" class:ativo={aberto} onclick={alternar} title={t("sino.abrir")} aria-label={t("sino.abrir")}
    aria-expanded={aberto}>
    <Icon nome="sino" tamanho={16} />
    {#if dados.nao_lidas}<span class="bolinha">{dados.nao_lidas > 9 ? "9+" : dados.nao_lidas}</span>{/if}
  </button>

  {#if aberto}
    <div class="lista" use:portal bind:this={listaEl} role="dialog" aria-label={t("sino.titulo")}>
      <div class="topo">
        <b>{t("sino.titulo")}</b>
        <button class="fechar" onclick={() => (aberto = false)} aria-label="Fechar"><Icon nome="fechar" tamanho={14} /></button>
      </div>

      {#if dados.pode_instalar && dados.pendente}
        <div class="instalar">
          <b>{t(dados.pendente_teste ? "sino.nova_teste" : "sino.nova", { v: dados.pendente })}</b>
          <button class="btn primario" disabled={instalando} onclick={instalar} title={t("sino.instalar_dica", { v: dados.pendente })}>{t("sino.instalar")}</button>
        </div>
      {/if}

      <div class="itens">
        {#each dados.itens as i (i.id)}
          <div class="item" class:nova={naoLidasAoAbrir.has(i.id)}>
            <div class="cab">
              {#if i.tipo === "versao"}
                <span class="tag">{t(i.teste ? "sino.versao_teste" : "sino.versao", { v: i.versao })}</span><span class="muted">{dataCurta(i.data)}</span>
                {#if i.instalada}<span class="muted instalada">· {t("sino.instalada", { quando: quando(i.instalada) })}</span>{/if}
              {:else if i.tipo === "pistas"}
                <span class="tag"><Icon nome="pistas" tamanho={12} />{t("sino.pistas_tag")}</span>
              {:else if i.tipo === "campeonato"}
                <span class="tag"><Icon nome="trofeu" tamanho={12} />{t("sino.camp_tag")}</span><span class="muted">{dataCurta(i.inicio)}</span>
              {:else}
                <span class="tag aviso"><Icon nome="info" tamanho={12} />{t("sino.aviso")}</span><span class="muted">{quando(i.quando)}</span>
              {/if}
              {#if naoLidasAoAbrir.has(i.id)}<span class="ponto"></span>{/if}
            </div>
            {#if i.tipo === "pistas"}
              <p>{t(i.pistas.length === 1 ? "sino.pistas1" : "sino.pistas", { n: i.pistas.length })}</p>

              {#each i.pistas as p (p.pista_id)}
                <div class="nova-pista">
                  <Tracado pontos={p.contorno} tamanho={34} grosso={5} />
                  <b>{F.pista(p.pista)}</b>
                  <button class="btn mini primario chama" onclick={() => { aberto = false; ir("pista", { id: p.pista_id }); }}>{t("sino.pistas_ver")}</button>
                </div>
              {/each}
              <button class="btn mini fantasma" onclick={(e) => { e.stopPropagation(); semPistas(); }}>{t("sino.pistas_nao")}</button>
            {:else if i.tipo === "campeonato"}
              <p>{i.campeonatos.length === 1 ? t("sino.camp_um", { pista: F.pista(i.pista), nome: i.campeonatos[0].nome }) : t("sino.camp_varios", { pista: F.pista(i.pista) })}</p>
              <div class="do-camp" data-teste="sino-campeonato">
                {#each i.campeonatos as c (c.id)}
                  <button class="btn mini primario" disabled={ocupado} onclick={(e) => { e.stopPropagation(); noCampeonato(i, c); }} data-teste="sino-adicionar">{i.campeonatos.length === 1 ? t("sino.camp_adicionar") : c.nome}</button>
                {/each}
                <button class="btn mini fantasma" disabled={ocupado} onclick={(e) => { e.stopPropagation(); naoEh(i); }} data-teste="sino-nao-e">{t(i.campeonatos.length === 1 ? "sino.camp_nao" : "sino.camp_nenhum")}</button>
              </div>
              {#if falhou === i.id}<p class="muted" role="alert">{t("sino.camp_erro")}</p>{/if}
            {:else if i.textos.length > 1}
              <ul>{#each i.textos as tx}<li>{tx}</li>{/each}</ul>
            {:else}
              <p>{i.textos[0] ?? ""}</p>
            {/if}
          </div>
        {:else}
          <p class="muted vazio">{t("sino.vazio")}</p>
        {/each}
      </div>

      <div class="rodape muted">
        {dados.versao ? t(dados.teste ? "sino.rodape_teste" : "sino.rodape", { v: dados.versao }) + " " : ""}{t("sino.auto")}
        {#if !dados.loja}
          <div class="procurar">
            <button class="btn mini" disabled={verificando} onclick={(e) => { e.stopPropagation(); verificar(); }}>
              {verificando ? t(dados.situacao === "baixando" ? "sino.baixando" : "sino.verificando") : t("sino.verificar")}
            </button>
            {#if resultado}<span class="resultado" role="status">{resultado}</span>{/if}
          </div>
        {/if}
      </div>
    </div>
  {/if}
</div>

<style>
  .do-camp { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 9px; }
  .nova-pista { display: flex; align-items: center; gap: 10px; margin: 10px 6px 12px 0; font-size: 13px; }
  .nova-pista b { flex: 1; min-width: 0; }
  .nova-pista .btn { flex: none; }
  .sino { position: relative; flex: none; }
  .botao { position: relative; width: 30px; height: 30px; display: grid; place-items: center; border-radius: 9px;
           cursor: pointer; background: var(--surface-2); border: 1px solid var(--border); color: var(--text-secondary); }
  .botao:hover, .botao.ativo { color: var(--brand); border-color: var(--border-strong); }
  .bolinha { position: absolute; top: -6px; right: -6px; min-width: 17px; height: 17px; padding: 0 4px; border-radius: 9px;
             background: var(--bad, #e5383b); color: #fff; font-size: 10.5px; font-weight: 700; line-height: 17px;
             text-align: center; box-shadow: 0 0 0 2px var(--nav-bg); }
  .lista { position: fixed; top: 64px; left: 18px; z-index: 50; width: 340px; max-height: min(560px, calc(100vh - 90px));
           display: flex; flex-direction: column; background: var(--surface-1); border: 1px solid var(--border-strong);
           border-radius: 14px; box-shadow: 0 18px 50px rgba(0, 0, 0, 0.35); overflow: hidden;
           animation: entra 0.16s ease-out; }
  @keyframes entra { from { opacity: 0; transform: translateY(-6px); } }
  @media (prefers-reduced-motion: reduce) { .lista { animation: none; } }
  .topo { display: flex; align-items: center; justify-content: space-between; padding: 13px 14px 10px; font-size: 14px; }
  .fechar { background: none; border: 0; color: var(--text-muted); cursor: pointer; padding: 4px; border-radius: 6px; display: grid; }
  .fechar:hover { color: var(--text-primary); }
  .instalar { margin: 0 12px 10px; padding: 10px 12px; border-radius: 10px; display: flex; flex-direction: column; gap: 8px;
              font-size: 12.5px; background: color-mix(in srgb, var(--good) 10%, transparent);
              border: 1px solid color-mix(in srgb, var(--good) 35%, transparent); }
  .itens { overflow-y: auto; padding: 0 6px 6px; }
  .item { padding: 10px 8px; border-top: 1px solid var(--border); }
  .item:first-child { border-top: 0; }
  .cab { display: flex; align-items: center; gap: 8px; font-size: 11.5px; margin-bottom: 5px; }
  .tag { font-weight: 700; color: var(--brand); display: inline-flex; align-items: center; gap: 4px; }
  .tag.aviso { color: var(--text-secondary); }
  .ponto { width: 7px; height: 7px; border-radius: 50%; background: var(--brand); margin-left: auto; }
  .item p, .item ul { margin: 0; font-size: 13px; line-height: 1.45; color: var(--text-primary); }
  .item ul { padding-left: 17px; display: flex; flex-direction: column; gap: 4px; }
  .vazio { padding: 14px 10px; font-size: 13px; }
  .procurar { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
  .resultado { color: var(--text-primary); }
  .rodape { padding: 9px 14px 11px; font-size: 11.5px; border-top: 1px solid var(--border); background: var(--surface-2); }
</style>
