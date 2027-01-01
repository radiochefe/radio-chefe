<script>

  import { onDestroy } from "svelte";
  import { api } from "../lib/api.svelte.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import Icon from "../lib/Icon.svelte";
  import CampoBusca from "../lib/CampoBusca.svelte";
  import { radio } from "../lib/radio.svelte.js";
  import { simples } from "../lib/calculos.js";
  import { t } from "../lib/i18n.svelte.js";

  let { inicial = {}, guardar = () => {} } = $props();
  let dados = $state(null);
  let busca = $state(inicial.busca ?? "");
  let grupo = $state(inicial.grupo ?? "");
  $effect(() => guardar({ busca, grupo }));
  let novas = $state({});
  let msgs = $state({});
  let conflito = $state(null);
  let aviso = $state("");
  let teste = $state("");
  let resultado = $state(null);
  let confirmarTudo = $state(false);

  api("comandos").then((d) => (dados = d));

  const opcoesBusca = $derived(dados ? [...dados.comandos.map((c) => c.titulo), ...dados.comandos.flatMap((c) => c.frases)] : []);

  const lista = $derived.by(() => {
    if (!dados) return [];
    const b = simples(busca);
    return dados.comandos.filter((c) => (!grupo || c.grupo === grupo)
      && (!b || simples(c.titulo).includes(b) || simples(c.descricao).includes(b)
        || c.frases.some((f) => simples(f).includes(b))));
  });

  const achado = $derived((resultado?.comando && dados?.comandos.find((c) => c.nome === resultado.comando)) || null);
  const dita = (f) => !f.includes("{") && ` ${simples(teste)} `.includes(` ${simples(f)} `);

  const secoes = $derived.by(() => {
    if (!dados) return [];
    return dados.grupos.map((g) => [g, lista.filter((c) => c.grupo === g && c.nome !== achado?.nome)]).filter(([, itens]) => itens.length);
  });

  function avisar(texto) {
    aviso = texto;
    setTimeout(() => { if (aviso === texto) aviso = ""; }, 3500);
  }
  const salvoTexto = () => (radio.ligado ? t("cmd.salvo_ligado") : t("cmd.salvo"));

  async function salvar(mudancas) {
    const r = await api("comandos_salvar", mudancas);
    if (!r.ok) {
      avisar(r.erro || t("cmd.nao_salvou"));
      return false;
    }
    dados = r.lista;
    avisar(salvoTexto());
    return true;
  }

  async function adicionar(c) {

    const frase = (novas[c.nome] || "").trim().replace(/(^|\s)n[uú]mero(?=\s|$)/i, "$1{n}")
      .replace(/(^|\s)(piloto|driver)$/i, c.nome === "piloto_info" ? "$1{piloto}" : "$&");
    if (!frase) return;
    const v = await api("comando_verificar", c.nome, frase, []);
    msgs = { ...msgs, [c.nome]: { erros: v.erros, avisos: v.avisos } };
    if (v.erros.length) return;
    if (v.conflito) {
      const outro = dados.comandos.find((x) => x.nome === v.conflito.comando);
      conflito = { nome: c.nome, titulo: c.titulo, frase: v.frase, outro: v.conflito.comando, tituloOutro: v.conflito.titulo,
        fraseOutro: v.conflito.frase, frasesOutro: outro ? outro.frases : [] };
      return;
    }
    if (await salvar({ [c.nome]: [...c.frases, v.frase] })) novas = { ...novas, [c.nome]: "" };
  }

  async function trocar() {
    const k = conflito;
    conflito = null;
    const restoOutro = k.frasesOutro.filter((f) => f !== k.fraseOutro);
    if (!restoOutro.length) {
      avisar(t("cmd.ficaria_sem", { outro: k.tituloOutro }));
      return;
    }
    const meu = dados.comandos.find((x) => x.nome === k.nome);
    if (await salvar({ [k.nome]: [...meu.frases, k.frase], [k.outro]: restoOutro })) {
      novas = { ...novas, [k.nome]: "" };
      msgs = { ...msgs, [k.nome]: { erros: [], avisos: [t("cmd.movida", { outro: k.tituloOutro })] } };
    }
  }

  async function tirar(c, frase) {
    if (c.frases.length <= 1) {
      msgs = { ...msgs, [c.nome]: { erros: [t("cmd.uma_frase")], avisos: [] } };
      return;
    }
    await salvar({ [c.nome]: c.frases.filter((f) => f !== frase) });
  }

  async function restaurar(nome = null) {
    const r = await api("comando_restaurar", nome);
    dados = r.lista;
    confirmarTudo = false;
    avisar(nome ? t("cmd.voltou") : t("cmd.voltaram"));
  }

  let ouvindo = $state("");
  let fala = $state({ fase: "parado" });
  let vez = 0;
  async function ouvir(c) {
    const minha = ++vez;
    ouvindo = c.nome;
    fala = { fase: "preparando" };
    const r = await api("falar", c.exemplo).catch(() => null);
    if (minha !== vez) return;
    if (!r?.ok) {
      fala = { fase: "parado" };
      avisar(r?.erro || t("cmd.sem_voz"));
      return;
    }
    while (minha === vez) {
      const e = await api("fala_estado").catch(() => null);
      if (minha !== vez) return;
      fala = e || { fase: "parado" };
      if (fala.fase === "parado") return;
      await new Promise((ok) => setTimeout(ok, 80));
    }
  }
  const pausar = (sim) => api("fala_pausar", sim).catch(() => {});
  onDestroy(() => { vez++; api("fala_parar").catch(() => {}); });
  const dura = (i) => Math.max((fala.palavras?.[i + 1] ?? 0) - (fala.palavras?.[i] ?? 0), 0.08);

  let timerTeste;
  $effect(() => {
    const frase = teste;
    dados;
    clearTimeout(timerTeste);
    if (!frase.trim()) { resultado = null; return; }
    timerTeste = setTimeout(() => api("comando_testar", frase).then((r) => { if (frase === teste) resultado = r; }), 250);
  });

  const mostrar = (f) => f.replace("{litros}", "{n}");
  const maiusculas = (s) => s.split(" ").map((p) => p.charAt(0).toUpperCase() + p.slice(1)).join(" ");
  const editados = $derived(dados ? dados.comandos.filter((c) => c.editado).length : 0);
</script>
{#snippet cartao(c)}
  <div class="card comando" class:achado={c.nome === achado?.nome}>
    <div class="topo">
      <h3>{c.titulo}</h3>
      {#if c.editado}<span class="badge warning">{t("cmd.editado")}</span>
        <button class="link" onclick={() => restaurar(c.nome)}>{t("cmd.restaurar")}</button>{/if}
    </div>
    <div class="muted desc">{c.descricao}</div>
    {#if c.exemplo}
      <div class="exemplo">
        {#if ouvindo === c.nome && (fala.fase === "falando" || fala.fase === "pausado")}
          {@const parado = fala.fase === "pausado"}
          <button class="btn mini tocador" onclick={() => pausar(!parado)}><Icon nome={parado ? "tocar" : "pausa"} tamanho={13} />{t(parado ? "cmd.continuar" : "cmd.pausar")}</button>
          <button class="btn mini" onclick={() => ouvir(c)} title={t("cmd.do_comeco")} aria-label={t("cmd.do_comeco")}><Icon nome="volta" tamanho={13} /></button>
        {:else}
          <button class="btn mini tocador" disabled={ouvindo === c.nome && fala.fase === "preparando"} onclick={() => ouvir(c)} title={t("cmd.ouvir_dica")}><Icon nome="tocar" tamanho={13} />{t("cmd.ouvir")}</button>
        {/if}
        {#if ouvindo === c.nome}
          <span class="dito" class:tocando={fala.palavras?.length}>{#each c.exemplo.split(/\s+/) as p, i}<span class="p" class:falada={fala.palavras?.length && fala.t >= fala.palavras[i]} style:--dura="{dura(i)}s">{p}</span>{" "}{/each}</span>
        {/if}
      </div>
    {/if}
    <div class="frases">
      {#each c.frases as f}
        <span class="frase" class:acesa={c.nome === achado?.nome && dita(f)}>{#each mostrar(f).split(/\{n\}|\{piloto\}/) as parte, i}{#if i}<span class="num-ph">{t(f.includes("{piloto}") ? "cmd.piloto" : "cmd.numero")}</span>{/if}{parte}{/each}
          <button aria-label={t("cmd.tirar", { frase: mostrar(f).replace("{piloto}", t("cmd.piloto")).replace("{n}", t("cmd.numero")) })} onclick={() => tirar(c, f)}>✕</button></span>
      {/each}
    </div>
    <form class="adicionar" onsubmit={(e) => { e.preventDefault(); adicionar(c); }}>
      <input type="text" placeholder={t("cmd.nova")} bind:value={novas[c.nome]}
        oninput={() => (msgs = { ...msgs, [c.nome]: null })} />
      <button class="btn" type="submit">{t("cmd.adicionar")}</button>
    </form>
    {#if msgs[c.nome]}
      {#each msgs[c.nome].erros as e}<div class="msg erro">{e}</div>{/each}
      {#each msgs[c.nome].avisos as a}<div class="msg atencao">{a}</div>{/each}
    {/if}
  </div>
{/snippet}

<div class="tela">

<div class="cabeca">
  <div>
    <h1>{t("menu.comandos")}</h1>
    <div class="muted">{@html t("cmd.sub_html", { chamada: maiusculas(dados?.ativacao?.[0] || "rádio chefe") })}</div>
  </div>
  {#if editados}
    {#if confirmarTudo}
      <div class="confirma">{t("cmd.confirma", { n: editados })}
        <button class="btn" onclick={() => restaurar(null)}>{t("cmd.sim_voltar")}</button>
        <button class="btn" onclick={() => (confirmarTudo = false)}>{t("cmd.nao")}</button></div>
    {:else}
      <button class="btn" onclick={() => (confirmarTudo = true)}>{t("cmd.restaurar_todos", { n: editados })}</button>
    {/if}
  {/if}
</div>

<div class="card testador">
  <label for="teste">{t("cmd.teste")}</label>
  <input id="teste" type="text" placeholder={t("cmd.teste_ex")} bind:value={teste} />
  {#if resultado}
    {#if resultado.comando}
      <span class="resultado ok">→ {resultado.titulo}{resultado.numero ? ` (${resultado.numero})` : ""}</span>
    {:else}
      <span class="resultado nao">{t("cmd.nao_entende")}</span>
    {/if}
  {/if}
</div>

{#if achado}
  <section class="secao subiu">
    <h2 class="secao-titulo"><span>{t("cmd.achado")}</span><span class="muted conta">{achado.grupo}</span></h2>
    {#key achado.nome}{@render cartao(achado)}{/key}
  </section>
{/if}

<div class="filtros">
  <CampoBusca bind:value={busca} opcoes={opcoesBusca} campo="comandos" placeholder={t("cmd.procurar")} largura="100%" />
  <div class="abas">
    <button class:ativa={!grupo} onclick={() => (grupo = "")}>{t("cmd.todos")}</button>
    {#each (dados?.grupos || []).filter((g) => dados.comandos.some((c) => c.grupo === g)) as g}
      <button class:ativa={grupo === g} onclick={() => (grupo = g)}>{g}</button>
    {/each}
  </div>
</div>

{#if !dados}
  <Esqueleto tipo="comandos" />
{:else}
  {#each secoes as [g, itens] (g)}
  <section class="secao">
  <h2 class="secao-titulo"><span>{g}</span><span class="muted conta">{t(itens.length === 1 ? "cmd.n_comando" : "cmd.n_comandos", { n: itens.length })}</span></h2>
  <div class="cartoes">
    {#each itens as c (c.nome)}
      {@render cartao(c)}
    {/each}
  </div>
  </section>
  {/each}
  <div class="muted rodape-dica">{t("cmd.dica")}</div>
{/if}

{#if conflito}
  <div class="fundo" role="presentation" onclick={() => (conflito = null)}>
    <div class="dialogo card" role="dialog" aria-modal="true" tabindex="-1" onclick={(e) => e.stopPropagation()} onkeydown={(e) => e.key === "Escape" && (conflito = null)}>
      <h2>{t("cmd.em_uso")}</h2>
      <p>{@html t("cmd.ja_chama_html", { frase: conflito.frase, outro: conflito.tituloOutro })}</p>
      <p class="muted">{t("cmd.quer_mover", { outro: conflito.tituloOutro, este: conflito.titulo })}</p>
      <div class="botoes">
        <button class="btn" onclick={() => (conflito = null)}>{t("cmd.cancelar")}</button>
        <button class="btn primario" onclick={trocar}>{t("cmd.mover", { este: conflito.titulo })}</button>
      </div>
    </div>
  </div>
{/if}

{#if aviso}<div class="toast">{aviso}</div>{/if}
</div>

<style>
  .cabeca-antigo { display: flex; justify-content: space-between; align-items: flex-end; gap: 16px; margin-bottom: 14px; }
  .confirma { display: flex; gap: 8px; align-items: center; color: var(--text-secondary); }
  .testador { display: flex; gap: 12px; align-items: center; margin-bottom: 14px; padding: 12px 16px; }
  .testador label { color: var(--text-secondary); white-space: nowrap; }
  .testador input { flex: 1; max-width: 420px; }
  .resultado { padding: 4px 12px; border-radius: 999px; font-weight: 600; }
  .resultado.ok { color: var(--good-text); border: 1px solid color-mix(in srgb, var(--good) 45%, transparent); }
  .resultado.nao { color: var(--text-muted); border: 1px dashed var(--axis); font-weight: 400; }
  .abas { display: flex; gap: 6px; flex-wrap: wrap; }
  .abas button { background: var(--surface-1); border: 1px solid var(--border); border-radius: 999px; padding: 5px 12px; cursor: pointer;
                 color: var(--text-secondary); }
  .abas button.ativa { background: var(--surface-2); color: var(--text-primary); border-color: var(--text-muted); }
  .secao { margin-bottom: 26px; }
  .exemplo { display: flex; gap: 10px; align-items: flex-start; margin-bottom: 10px; font-size: 13px; line-height: 1.45; }
  .exemplo .btn { flex: none; }
  .exemplo .btn :global(.icone) { color: var(--brand); }

  .dito.tocando { color: var(--text-muted); }
  .dito.tocando .p { background: linear-gradient(90deg, var(--brand) 50%, var(--text-muted) 50%) 100% 0 / 200% 100%;
                     background-clip: text; -webkit-background-clip: text; color: transparent; }
  .dito.tocando .p.falada { background-position: 0 0; transition: background-position var(--dura) linear; }
  .comando.achado { border-color: color-mix(in srgb, var(--good) 60%, transparent); animation: sobe 0.28s ease-out;
                    box-shadow: 0 0 0 3px color-mix(in srgb, var(--good) 14%, transparent); }
  .frase.acesa { border-color: var(--good); color: var(--good-text); font-weight: 600; }
  @keyframes sobe { from { opacity: 0; transform: translateY(18px); } }
  @media (prefers-reduced-motion: reduce) { .dito.tocando .p.falada { transition: none; } .comando.achado { animation: none; } }
  .secao-titulo { display: flex; align-items: baseline; gap: 10px; margin: 6px 0 12px; font-size: 17px; font-weight: 650;
                  padding-bottom: 8px; border-bottom: 1px solid var(--border); }
  .secao-titulo .conta { font-size: 12px; font-weight: 400; }
  .cartoes { display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 14px; }
  .topo { display: flex; align-items: center; gap: 8px; }
  h3 { margin: 0; font-size: 15px; margin-right: auto; }
  .desc { font-size: 12px; margin: 4px 0 10px; }
  .link { background: none; border: 0; color: var(--series-1); cursor: pointer; font-size: 12px; padding: 0; }
  .frases { display: flex; flex-wrap: wrap; gap: 6px; }
  .frase { display: inline-flex; align-items: center; gap: 4px; background: var(--surface-2); border: 1px solid var(--border);
           border-radius: 999px; padding: 3px 4px 3px 10px; font-size: 13px; }
  .frase button { background: none; border: 0; color: var(--text-secondary); cursor: pointer; font-size: 11px; padding: 0 4px; }
  .frase button:hover { color: var(--critical); }
  .num-ph { background: var(--series-1); color: #fff; border-radius: 4px; padding: 0 5px; font-size: 11px; margin: 0 3px; }
  .adicionar { display: flex; gap: 8px; margin-top: 10px; }
  .adicionar input { flex: 1; min-width: 0; }
  .msg { font-size: 12px; margin-top: 6px; }
  .msg.erro { color: var(--critical); }
  .msg.atencao { color: var(--warning-text); }
  .rodape-dica { margin-top: 14px; font-size: 12px; }
  .fundo { position: fixed; inset: 0; background: var(--overlay); display: grid; place-items: center; z-index: 10; }
  .dialogo { max-width: 460px; padding: 22px 24px; }
  .dialogo h2 { color: var(--text-primary); font-size: 17px; }
  .botoes { display: flex; justify-content: flex-end; gap: 10px; margin-top: 16px; }
  .toast { position: fixed; bottom: 22px; right: 26px; background: var(--surface-2); border: 1px solid var(--border);
           border-left: 3px solid var(--good); border-radius: 8px; padding: 10px 16px; z-index: 20; }
</style>
