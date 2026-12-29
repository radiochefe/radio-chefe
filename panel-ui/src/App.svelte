<script>
  import Inicio from "./pages/Inicio.svelte";
  import Corridas from "./pages/Corridas.svelte";
  import Corrida from "./pages/Corrida.svelte";
  import Comparar from "./pages/Comparar.svelte";
  import Campeonatos from "./pages/Campeonatos.svelte";
  import NovoCampeonato from "./pages/NovoCampeonato.svelte";
  import Campeonato from "./pages/Campeonato.svelte";
  import CompararCorridas from "./pages/CompararCorridas.svelte";
  import Pistas from "./pages/Pistas.svelte";
  import Pista from "./pages/Pista.svelte";
  import Estatisticas from "./pages/Estatisticas.svelte";
  import AoVivo from "./pages/AoVivo.svelte";
  import Comandos from "./pages/Comandos.svelte";
  import Configuracoes from "./pages/Configuracoes.svelte";
  import Feedback from "./pages/Feedback.svelte";
  import BoasVindas from "./pages/BoasVindas.svelte";
  import Tutorial from "./pages/Tutorial.svelte";
  import EscolhaIdioma from "./pages/EscolhaIdioma.svelte";
  import { definirIdioma, t } from "./lib/i18n.svelte.js";
  import Icon from "./lib/Icon.svelte";
  import Logo from "./lib/Logo.svelte";
  import Sininho from "./lib/Sininho.svelte";
  import { api, comparacao } from "./lib/api.svelte.js";
  import { radio, vigiar, ligar, desligar } from "./lib/radio.svelte.js";
  import { aplicarTema } from "./lib/theme.js";

  vigiar();

  api("atualizacao_confirmar").catch(() => {});

  let rota = $state(window.__rotaInicial || { pagina: "aovivo", params: {} });
  let historico = [];
  let futuro = [];
  let boasVindas = $state(window.__boasVindas ?? false);

  let escolherIdioma = $state(window.__escolherIdioma ?? false);
  let perfil = $state({ nome: "" });

  let tema = $state(window.__tema || "escuro");
  aplicarTema(tema);

  function trocarTema() {
    tema = tema === "claro" ? "escuro" : "claro";
    aplicarTema(tema);
    api("tema_salvar", tema).catch(() => {});
  }

  api("perfil").then((p) => {
    perfil = p;
    if (p.tema && p.tema !== tema && window.__tema === undefined) { tema = p.tema; aplicarTema(tema); }
    definirIdioma(window.__idioma || p.idioma);
    if (!p.boas_vindas_feita && window.__boasVindas === undefined) { boasVindas = true; escolherIdioma = true; }
  }).catch(() => {});

  const memoria = {};
  const ultimaDaSecao = {};
  const secaoDe = (p) => (p === "corrida" || p === "compararcorridas" ? "corridas" : p === "pista" ? "pistas" : p === "campeonato" || p === "novocampeonato" ? "campeonatos" : p);
  $effect(() => {
    memoria[rota.pagina] = rota;
    ultimaDaSecao[secaoDe(rota.pagina)] = rota.pagina;
  });
  const principal = () => document.querySelector("main");
  function sair() {
    if (principal()) rota.rolagem = principal().scrollTop;
  }
  let rolando = 0;
  function rolarPara(y) {
    const n = ++rolando;
    let tentativas = 0;
    const passo = () => {
      const m = principal();
      if (n !== rolando || !m) return;
      m.scrollTo(0, y || 0);
      if (Math.abs(m.scrollTop - (y || 0)) > 2 && ++tentativas < 25) setTimeout(passo, 80);
    };
    requestAnimationFrame(passo);
  }
  function mudar(nova) {
    if (nova === rota) return false;
    sair();
    rota = nova;
    rolarPara(nova.rolagem);
    return true;
  }
  function ir(pagina, params = {}) {
    const lembrada = !Object.keys(params).length && memoria[pagina];
    const anterior = rota;
    if (mudar(lembrada || { pagina, params })) { historico.push(anterior); futuro = []; }
  }
  function abrirMenu(id) {

    const destino = ativo(id) ? id : ultimaDaSecao[id] || id;

    if (destino === "campeonatos" && memoria.campeonatos?.params.finalizados) ir(destino, { finalizados: false });
    else ir(destino);
  }
  function voltar() {
    if (historico.length) { const anterior = rota; mudar(historico.pop()); futuro.push(anterior); }
  }
  function avancar() {
    if (futuro.length) { const anterior = rota; mudar(futuro.pop()); historico.push(anterior); }
  }

  const LISTAS = ["inicio", "corridas", "pistas", "pista", "estatisticas"];
  let recarga = $state(0), vistas = null;
  $effect(() => {
    const agora = radio.sessoes;
    if (agora === null || agora === vistas) return;
    if (vistas !== null && LISTAS.includes(rota.pagina)) { recarga++; rolarPara(principal()?.scrollTop); }
    vistas = agora;
  });

  let primeira = true;
  $effect(() => {
    rota.pagina; rota.params.id;
    if (!primeira) api("fala_parar").catch(() => {});
    primeira = false;
  });

  function botaoDoMouse(e) {
    if (e.button !== 3 && e.button !== 4) return;
    e.preventDefault();
    if (e.type === "mouseup") (e.button === 3 ? voltar : avancar)();
  }
  function teclaDeNavegar(e) {
    if (!e.altKey || (e.key !== "ArrowLeft" && e.key !== "ArrowRight")) return;
    e.preventDefault();
    (e.key === "ArrowLeft" ? voltar : avancar)();
  }

  const menu = [
    ["corrida", [["aovivo", "aovivo"]]],
    ["analise", [["inicio", "usuario"], ["corridas", "historico"], ["comparar", "comparar"], ["campeonatos", "trofeu"], ["pistas", "pistas"],
      ["estatisticas", "estatisticas"]]],
    ["ajustes", [["comandos", "comandos"], ["configuracoes", "configuracoes"], ["feedback", "feedback"], ["tutorial", "tutorial"]]],
  ];
  const ativo = (id) => rota.pagina === id || (id === "corridas" && (rota.pagina === "corrida" || rota.pagina === "compararcorridas")) || (id === "pistas" && rota.pagina === "pista") || (id === "campeonatos" && (rota.pagina === "campeonato" || rota.pagina === "novocampeonato"));
</script>

<svelte:window onmousedown={botaoDoMouse} onmouseup={botaoDoMouse} onauxclick={botaoDoMouse} onkeydown={teclaDeNavegar} />

{#if boasVindas && escolherIdioma}
  <EscolhaIdioma fim={() => (escolherIdioma = false)} />
{:else if boasVindas}
  <BoasVindas fim={(p, tutorial) => { boasVindas = false; if (p) perfil = p; if (tutorial) ir("tutorial"); }} />
{:else}
  <div class="app">
    <nav>
      <div class="marca">
        <Logo tamanho={34} noAr={radio.ligado} />
        <div class="nome">{t("app.nome")}</div>
        <Sininho {ir} />
        <button class="tema" onclick={trocarTema} title={tema === "claro" ? t("app.tema_escuro") : t("app.tema_claro")}
          aria-label={tema === "claro" ? t("app.tema_escuro") : t("app.tema_claro")}>
          <Icon nome={tema === "claro" ? "lua" : "sol"} tamanho={16} /></button>
      </div>

      <div class="radio-caixa" class:ligado={radio.ligado}>
        <div class="radio-estado">
          <span class="luz"></span>
          <span>{radio.ligado ? t("app.no_ar") : t("app.desligado")}</span>
          {#if radio.ligado && radio.status?.pista}<span class="muted pista">{radio.status.pista}</span>{/if}
        </div>
        {#if radio.ligado}
          <button class="btn largo" disabled={radio.ocupado} onclick={desligar}>
            <Icon nome="ligar" tamanho={15} />{radio.ocupado ? t("app.desligando") : t("app.desligar")}</button>
        {:else}
          <button class="btn primario largo" disabled={radio.ocupado} onclick={ligar}>
            <Icon nome="ligar" tamanho={15} />{radio.ocupado ? t("app.ligando") : t("app.ligar")}</button>
        {/if}
      </div>

      {#each menu as [secao, itens]}
        <div class="secao">{t(`menu.${secao}`)}</div>
        {#each itens as [id, icone]}
          <button class="item" class:ativo={ativo(id)} onclick={() => abrirMenu(id)}>
            <Icon nome={icone} tamanho={17} />
            <span>{t(`menu.${id}`)}</span>
            {#if id === "comparar" && comparacao.voltas.length}<span class="contador">{comparacao.voltas.length}</span>{/if}
            {#if id === "aovivo" && radio.ligado}<span class="ponto-vivo"></span>{/if}
          </button>
        {/each}
      {/each}

      <div class="rodape">
        <Icon nome="info" tamanho={14} />
        <span>{@html t("app.rodape_html")}</span>
      </div>
    </nav>
    <main>
      {#key `${tema}${recarga}`}
      {#if rota.pagina === "aovivo"}
        <AoVivo />
      {:else if rota.pagina === "inicio"}
        <Inicio {ir} />
      {:else if rota.pagina === "corridas"}

        <Corridas {ir} filtroInicial={rota.params.filtro} guardar={(f) => (rota.params.filtro = f)} />
      {:else if rota.pagina === "corrida"}
        {#key rota.params.id}<Corrida id={rota.params.id} {ir} {voltar} trocar={(id) => (rota = { pagina: "corrida", params: { id } })}
          inicial={rota.params.estado || {}} guardar={(e) => (rota.params.estado = e)} />{/key}
      {:else if rota.pagina === "compararcorridas"}
        {#key rota.params.a}<CompararCorridas a={rota.params.a} {ir} {voltar} inicial={rota.params.estado || {}}
          guardar={(e) => (rota.params.estado = e)} />{/key}
      {:else if rota.pagina === "campeonatos"}
        <Campeonatos {ir} finalizados={!!rota.params.finalizados} />
      {:else if rota.pagina === "novocampeonato"}
        <NovoCampeonato {ir} {voltar} liga={rota.params.liga} inicial={rota.params.estado || {}} guardar={(e) => (rota.params.estado = e)} />
      {:else if rota.pagina === "campeonato"}
        {#key `${rota.params.id}${rota.params.vez ?? ""}`}<Campeonato id={rota.params.id} {ir} inicial={rota.params.estado || {}} guardar={(e) => (rota.params.estado = e)} />{/key}
      {:else if rota.pagina === "comparar"}
        <Comparar {ir} inicial={rota.params.estado || {}} guardar={(e) => (rota.params.estado = e)} />
      {:else if rota.pagina === "comandos"}
        <Comandos inicial={rota.params.estado || {}} guardar={(e) => (rota.params.estado = e)} />
      {:else if rota.pagina === "configuracoes"}
        <Configuracoes rever={() => { escolherIdioma = true; boasVindas = true; }} />
      {:else if rota.pagina === "feedback"}
        <Feedback inicial={rota.params.estado || {}} guardar={(e) => (rota.params.estado = e)} />
      {:else if rota.pagina === "tutorial"}
        <Tutorial />
      {:else if rota.pagina === "pista"}
        {#key rota.params.id}<Pista id={rota.params.id} {ir} {voltar} />{/key}
      {:else if rota.pagina === "pistas"}
        <Pistas {ir} inicial={rota.params.estado || {}} guardar={(e) => (rota.params.estado = e)} />
      {:else if rota.pagina === "estatisticas"}
        <Estatisticas {ir} inicial={rota.params.estado || {}} guardar={(e) => (rota.params.estado = e)} />
      {/if}
      {/key}
    </main>
  </div>
{/if}

<style>
  .app { display: grid; grid-template-columns: 236px 1fr; height: 100%; }
  nav { background: var(--nav-bg); border-right: 1px solid var(--border); padding: 18px 12px 14px;
        display: flex; flex-direction: column; gap: 2px; overflow-y: auto; }
  .marca { display: flex; gap: 7px; align-items: center; padding: 2px 0 18px 4px; }
  .marca .nome { flex: 1; min-width: 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .tema { flex: none; width: 30px; height: 30px; display: grid; place-items: center; border-radius: 9px; cursor: pointer;
          background: var(--surface-2); border: 1px solid var(--border); color: var(--text-secondary); }
  .tema:hover { color: var(--brand); border-color: var(--border-strong); }
  .nome { font-weight: 700; font-size: 15.5px; letter-spacing: -0.01em; }
  .radio-caixa { margin: 0 2px 14px; padding: 12px; border: 1px solid var(--border); border-radius: 12px;
                 background: var(--surface-1); display: flex; flex-direction: column; gap: 10px; }
  .radio-caixa.ligado { border-color: color-mix(in srgb, var(--good) 35%, transparent);
                        background: linear-gradient(180deg, color-mix(in srgb, var(--good) 9%, transparent), transparent), var(--surface-1); }
  .radio-estado { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text-secondary); font-weight: 600; min-width: 0; }
  .radio-estado .pista { font-weight: 400; font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .luz { width: 9px; height: 9px; border-radius: 50%; background: var(--text-muted); flex: none; }
  .ligado .luz { background: var(--good-text); box-shadow: 0 0 0 3px color-mix(in srgb, var(--good) 25%, transparent); }
  .ligado .radio-estado { color: var(--text-primary); }
  .largo { width: 100%; }
  .secao { font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.12em; color: var(--text-muted);
           padding: 12px 12px 6px; font-weight: 600; }
  .item { text-align: left; background: none; border: 0; padding: 8px 12px; border-radius: 9px; cursor: pointer;
          color: var(--text-secondary); display: flex; gap: 11px; align-items: center; position: relative; }
  .item span:first-of-type { flex: 1; }
  .item:hover { background: var(--nav-hover); color: var(--text-primary); }
  .item.ativo { background: var(--nav-active); color: var(--nav-active-text); font-weight: 600; }
  .item.ativo::before { content: ""; position: absolute; left: -12px; top: 8px; bottom: 8px; width: 3px; border-radius: 0 3px 3px 0;
                        background: var(--brand-grad); }
  .item.ativo :global(.icone) { color: var(--brand-2); }
  .contador { background: var(--brand-grad); color: #fff; border-radius: 999px; font-size: 11px; padding: 0 7px; font-weight: 600; }
  .ponto-vivo { width: 7px; height: 7px; border-radius: 50%; background: var(--good-text); }
  .rodape { margin-top: auto; padding: 14px 10px 2px; display: flex; gap: 8px; color: var(--text-muted); font-size: 11px; line-height: 1.5; }
  main { overflow: auto; padding: 26px 32px 44px; }
</style>
