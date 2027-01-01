<script>

  import { onDestroy } from "svelte";
  import { api } from "../lib/api.svelte.js";
  import { vigiarAparelhos } from "../lib/aparelhos.js";
  import Icon from "../lib/Icon.svelte";
  import TesteMicrofone from "../lib/TesteMicrofone.svelte";
  import Logo from "../lib/Logo.svelte";
  import { t } from "../lib/i18n.svelte.js";
  import * as F from "../lib/fmt.js";

  let { fim } = $props();
  let passo = $state(window.__passoBV ?? 0);
  let nome = $state("");
  let voz = $state("pt_BR-cadu-medium");
  let vozes = $state([]);
  let microfones = $state([]);
  let microfone = $state("");
  let saidas = $state([]);
  let procurou = $state(false);
  let saida = $state("");
  let botao = $state(null);
  let nomeBotao = $state("");
  let detectando = $state(false);
  let gravar = $state(true);
  let chamada = $state("voz");
  let depois = $state(false);
  let abrirJogo = $state(false);
  let fecharComJogo = $state(false);
  let memoriaOk = $state(false);
  let comVoz = $state(true);
  let salvando = $state(false);

  api("aquecer_voz");

  onDestroy(vigiarAparelhos((r) => { microfones = r.microfones; saidas = r.alto_falantes; procurou = true; }));
  api("configuracoes", false).then((d) => {
    vozes = d.vozes;
    const v = (k) => d.campos.find((c) => c.chave === k)?.valor;
    nome = v("nome") || "";
    voz = v("voz") || voz;
    microfone = v("microfone") || "";
    saida = v("alto_falante") || "";
    botao = v("botao_volante");
    nomeBotao = d.campos.find((c) => c.chave === "botao_volante")?.nome || "";
    if (botao) chamada = "botao";
    gravar = v("gravar") ?? true;
    abrirJogo = v("abrir_jogo") ?? false;
    fecharComJogo = v("fechar_com_o_jogo") ?? false;
  });

  api("perfil").then((p) => (memoriaOk = !!p.memoria_ok)).catch(() => {});

  const PASSOS = $derived(["ola", "nome", "voz", "chamar", "microfone", "jogo", "pronto"].map((k) => t(`bv.passos.${k}`)));
  const nomeFala = $derived(nome.trim() || t("bv.piloto"));

  async function falar(texto, v = voz) {
    if (!comVoz) return;
    await api("falar", texto, v, saida);
  }

  function avancar() {
    passo += 1;
    const fala = [null, "nome", "voz", "chamar", "microfone", "jogo", "pronto"][passo];
    if (fala) falar(t(`bv.fala.${fala}`, { nome: nomeFala }));
  }

  async function detectar() {
    detectando = true;
    const r = await api("detectar_botao");
    detectando = false;
    if (r.botao) { botao = r.botao; nomeBotao = r.nome; }
  }

  async function concluir(tutorial = false) {
    salvando = true;
    const r = await api("concluir_boas_vindas", {
      nome: nome.trim() || t("bv.piloto_padrao"), voz, microfone: microfone || null, alto_falante: saida || null, botao_volante: chamada === "botao" && !depois ? botao : null, gravar,
      abrir_jogo: abrirJogo, fechar_com_o_jogo: fecharComJogo, memoria_ok: memoriaOk,
    });
    salvando = false;
    fim(r.perfil, tutorial);
  }

  const nomeVoz = F.nomeVoz;
  const descVoz = (v) => { const k = `bv.voz.${nomeVoz(v)}`, d = t(k); return d === k ? "" : d; };
</script>

<div class="fundo">
  <div class="caixa">
    <div class="topo">
      <div class="marca"><Logo tamanho={30} /><b>{t("app.nome")}</b></div>
      <div class="progresso">
        {#each PASSOS as p, i}<span class:feito={i < passo} class:atual={i === passo} title={p}></span>{/each}
      </div>
      <label class="som"><input type="checkbox" bind:checked={comVoz} /> <Icon nome="volume" tamanho={15} /> {t("bv.voz")}</label>
    </div>

    {#key passo}
      <div class="conteudo">
        {#if passo === 0}
          <div class="centro">
            <Logo tamanho={84} />
            <h1>{t("bv.ola.titulo")}</h1>
            <p>{t("bv.ola.texto")}</p>
            <button class="btn primario grande" onclick={() => { falar(t("bv.fala.ola")); avancar(); }}>
              {t("bv.ola.bora")} <Icon nome="raio" tamanho={16} /></button>
          </div>
        {:else if passo === 1}
          <h2><Icon nome="usuario" />{t("bv.nome.titulo")}</h2>
          <p class="muted">{t("bv.nome.exemplo", { nome: nomeFala })}</p>
          <div class="linha">
            <input type="text" class="campo" placeholder={t("bv.nome.placeholder")} bind:value={nome} maxlength="30"
              onkeydown={(e) => e.key === "Enter" && nome.trim() && avancar()} />
            <button class="btn" disabled={!nome.trim() || !comVoz} onclick={() => falar(t("bv.fala.ouvir_nome", { nome: nomeFala }))}>
              <Icon nome="volume" tamanho={15} />{t("bv.ouvir")}</button>
          </div>
        {:else if passo === 2}
          <h2><Icon nome="radio" />{t("bv.voz.titulo")}</h2>
          <p class="muted">{t("bv.voz.texto")}</p>
          {#if t("bv.voz.aviso_idioma")}<div class="aviso destaque"><Icon nome="info" tamanho={14} />{t("bv.voz.aviso_idioma")}</div>{/if}
          <div class="vozes" class:duas={vozes.length === 4}>
            {#each vozes as v}
              <button class="voz" class:escolhida={voz === v} onclick={() => { voz = v; falar(t("bv.fala.ouvir_voz", { nome: nomeFala }), v); }}>
                <span class="nomevoz">{nomeVoz(v)}{#if F.sotaque(v)}<small class="muted">{" "}({t(F.sotaque(v))})</small>{/if}</span>
                <span class="muted">{descVoz(v)}</span>
                {#if voz === v}<span class="marcado"><Icon nome="check" tamanho={15} /></span>{/if}
              </button>
            {/each}
          </div>
        {:else if passo === 3}
          <h2><Icon nome="radio" />{t("bv.chamar.titulo")}</h2>
          <p class="muted">{t("bv.chamar.texto")}</p>
          <div class="formas">
            <button class="forma" class:escolhida={chamada === "voz"} onclick={() => (chamada = "voz")}>
              <div class="forma-tit"><Icon nome="microfone" tamanho={17} />{t("bv.chamar.voz")}</div>
              {#if chamada === "voz"}<span class="marcado"><Icon nome="check" tamanho={15} /></span>{/if}
              <div class="muted pequeno">{t("bv.chamar.voz_texto")}</div>
              <div class="demo" aria-hidden="true">
                <div class="d-linha d-voce v1"><span class="d-onda"><i></i><i></i><i></i><i></i></span>{t("bv.chamar.demo_voce")}</div>
                <div class="d-linha d-radio v2">{t("bv.chamar.demo_radio")}</div>
              </div>
            </button>
            <button class="forma" class:escolhida={chamada === "botao"} onclick={() => (chamada = "botao")}>
              <div class="forma-tit"><Icon nome="volante" tamanho={17} />{t("bv.chamar.botao")}</div>
              {#if chamada === "botao"}<span class="marcado"><Icon nome="check" tamanho={15} /></span>{/if}
              <div class="muted pequeno">{t("bv.chamar.botao_texto")}</div>
              <div class="demo" aria-hidden="true">
                <div class="d-linha d-botao b1"><span class="d-tecla">24</span><span class="d-bip">{t("bv.chamar.demo_bip")}</span></div>
                <div class="d-linha d-voce b2">{t("bv.chamar.demo_comando")}</div>
                <div class="d-linha d-radio b3">{t("bv.chamar.demo_radio")}</div>
              </div>
            </button>
          </div>
          <div class="aviso"><Icon nome="info" tamanho={14} />{t("bv.chamar.aviso")}</div>
          <button class="btn fantasma ouvir" disabled={!comVoz} onclick={() => falar(t("bv.fala.resposta"))}>
            <Icon nome="volume" tamanho={15} />{t("bv.chamar.ouvir")}</button>
        {:else if passo === 4}
          <h2><Icon nome="microfone" />{t("bv.mic.titulo")}</h2>
          <div class="som-dois">
            <div>
              <label class="rotulo" for="mic">{t("bv.mic.rotulo")}</label>
              <select id="mic" class="campo" bind:value={microfone}>
                <option value="">{t("bv.mic.padrao_windows")}</option>
                {#each microfones as m}<option value={m.id}>{m.nome}{m.padrao ? t("bv.mic.padrao") : ""}</option>{/each}
                {#if microfone && !microfones.some((m) => m.id === microfone)}<option value={microfone}>{microfone}</option>{/if}
              </select>
            </div>
            <div>
              <label class="rotulo" for="saida">{t("mic.saida")}</label>
              <select id="saida" class="campo" bind:value={saida} onchange={() => falar(t("bv.fala.resposta"))}>
                <option value="">{t("bv.mic.padrao_windows")}</option>
                {#each saidas as m}<option value={m.id}>{m.nome}{m.padrao ? t("bv.mic.padrao") : ""}</option>{/each}
                {#if saida && !saidas.some((m) => m.id === saida)}<option value={saida}>{saida}</option>{/if}
              </select>
            </div>
          </div>
          {#if procurou && !microfones.length}<div class="aviso destaque"><Icon nome="info" tamanho={14} />{t("mic.nenhum_achado")}</div>{/if}
          <TesteMicrofone {microfone} {saida} />
          <div class="aviso"><Icon nome="info" tamanho={14} />{t("mic.saida_dica")}</div>
          {#if chamada === "botao"}
            <label class="rotulo">{t("bv.mic.botao_rotulo")}</label>
            {#if depois}
              <div class="aviso destaque"><Icon nome="info" tamanho={14} /><span>{@html t("bv.mic.depois_html")}</span></div>
              <button class="btn fantasma" onclick={() => (depois = false)}>{t("bv.mic.definir_agora")}</button>
            {:else}
              <div class="linha">
                <span class="valor">{detectando ? t("bv.mic.aperte") : botao ? nomeBotao : t("bv.mic.nenhum")}</span>
                <button class="btn" disabled={detectando} onclick={detectar}><Icon nome="volante" tamanho={15} />{t("bv.mic.detectar")}</button>
                {#if botao}<button class="btn fantasma" onclick={() => (botao = null)}>{t("bv.mic.tirar")}</button>{/if}
                <button class="btn fantasma" onclick={() => { depois = true; botao = null; }}>{t("bv.mic.definir_depois")}</button>
              </div>
              <div class="aviso"><Icon nome="info" tamanho={14} />{t("bv.mic.aviso_detectar")}</div>
            {/if}
          {:else}
            <p class="muted">{@html t("bv.mic.como_falar_html")}</p>
          {/if}
        {:else if passo === 5}
          <h2><Icon nome="jogo" />{t("bv.jogo.titulo")}</h2>
          <ol class="instr">
            <li>{@html t("bv.jogo.passo1_html")}</li>
            <li>{@html t("bv.jogo.passo2_html")}</li>
            <li>{t("bv.jogo.passo3")}</li>
          </ol>
          <label class="check"><input type="checkbox" bind:checked={memoriaOk} onchange={() => api("configuracao_salvar", "memoria_ok", memoriaOk)} /> {t("bv.jogo.ja_esta")}</label>
          <label class="check"><input type="checkbox" bind:checked={gravar} /> {t("bv.jogo.gravar")}
            <span class="muted">{t("bv.jogo.gravar_nota")}</span></label>
          <div class="juntos">
            <label class="check"><input type="checkbox" bind:checked={abrirJogo} /> {t("bv.jogo.abrir")}</label>
            <label class="check"><input type="checkbox" bind:checked={fecharComJogo} /> {t("bv.jogo.fechar")}</label>
            <div class="aviso"><Icon nome="info" tamanho={14} /><span>{@html t("bv.jogo.aviso_html")}</span></div>
          </div>
        {:else}
          <div class="centro">
            <div class="ok"><Icon nome="check" tamanho={34} traco={2.4} /></div>
            <h1>{t("bv.pronto.titulo", { nome: nomeFala })}</h1>
            <p>{@html t("bv.pronto.texto_html")}</p>
            <p class="muted">{t("bv.pronto.tutorial_texto")}</p>
            <div class="fim-botoes">
              <button class="btn primario grande" disabled={salvando} onclick={() => concluir(true)}>
                <Icon nome="tutorial" tamanho={17} />{salvando ? t("bv.pronto.salvando") : t("bv.pronto.assistir")}</button>
              <button class="btn fantasma" disabled={salvando} onclick={() => concluir(false)}>{t("bv.pronto.pular")}</button>
            </div>
            <div class="muted pequeno">{t("bv.pronto.onde")}</div>
            <div class="muted pequeno" data-teste="bv-uso">{t("bv.pronto.uso")}</div>
          </div>
        {/if}
      </div>
    {/key}

    {#if passo > 0 && passo < 6}
      <div class="rodape">
        <button class="btn fantasma" onclick={() => (passo -= 1)}><Icon nome="voltar" tamanho={15} />{t("bv.voltar")}</button>
        <button class="btn primario" disabled={passo === 1 && !nome.trim()} onclick={avancar}>{t("bv.continuar")}</button>
      </div>
    {:else if passo === 0}
      <div class="rodape so"><button class="btn fantasma" onclick={() => concluir(false)}>{t("bv.pular")}</button></div>
    {/if}
  </div>
</div>

<style>
  .fundo { height: 100%; display: grid; place-items: center; padding: 24px;
           background: radial-gradient(800px 420px at 50% 0%, var(--glow), transparent 70%); }
  .caixa { width: min(760px, 100%); min-height: 520px; background: var(--surface-1); border: 1px solid var(--border);
           border-radius: 20px; padding: 22px 30px 24px; display: flex; flex-direction: column;
           box-shadow: var(--shadow-up); }
  .topo { display: flex; align-items: center; gap: 16px; }
  .marca { display: flex; align-items: center; gap: 9px; }
  .progresso { display: flex; gap: 6px; margin: 0 auto; }
  .progresso span { width: 26px; height: 4px; border-radius: 99px; background: var(--surface-3); }
  .progresso span.feito { background: color-mix(in srgb, var(--brand) 55%, var(--surface-3)); }
  .progresso span.atual { background: var(--brand-grad); width: 40px; }
  .som { display: flex; align-items: center; gap: 5px; font-size: 12px; color: var(--text-muted); cursor: pointer; }
  .conteudo { flex: 1; padding: 30px 6px 10px; animation: surgir 0.2s ease-out; }
  .centro { display: flex; flex-direction: column; align-items: center; text-align: center; gap: 8px; padding-top: 10px; }
  h1 { font-size: 28px; margin: 16px 0 4px; letter-spacing: -0.01em; }
  h2 { display: flex; align-items: center; gap: 10px; font-size: 21px; margin: 0 0 6px; }
  h2 :global(.icone) { color: var(--brand-2); }
  p { max-width: 560px; color: var(--text-secondary); line-height: 1.55; }
  .linha { display: flex; gap: 10px; align-items: center; margin-top: 14px; flex-wrap: wrap; }
  .campo { font-size: 16px; padding: 11px 14px; min-width: 320px; }
  .som-dois { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }
  .som-dois .campo { width: 100%; min-width: 0; font-size: 14px; }
  .vozes { display: grid; grid-template-columns: repeat(3, 1fr); gap: 12px; margin-top: 16px; }
  .vozes.duas { grid-template-columns: repeat(2, 1fr); }
  .voz { position: relative; display: flex; flex-direction: column; gap: 4px; text-align: left; padding: 16px; border-radius: 13px;
         background: var(--surface-2); border: 1px solid var(--border-strong); cursor: pointer; }
  .voz:hover { border-color: var(--brand); }
  .voz.escolhida { border-color: var(--brand); box-shadow: 0 0 0 3px var(--ring); }
  .nomevoz { font-size: 17px; font-weight: 650; text-transform: capitalize; }
  .marcado { position: absolute; top: 12px; right: 12px; color: var(--brand-2); }
  .rotulo { display: block; margin: 18px 0 6px; font-weight: 600; }
  .valor { color: var(--text-secondary); min-width: 120px; }
  .instr { line-height: 2; color: var(--text-secondary); padding-left: 20px; margin: 14px 0 18px; }
  .instr b { color: var(--text-primary); }
  .check { display: flex; gap: 9px; align-items: center; margin-top: 10px; cursor: pointer; }
  .juntos { margin-top: 16px; padding-top: 6px; border-top: 1px dashed var(--border); }
  .aviso { display: flex; gap: 7px; align-items: flex-start; margin-top: 10px; font-size: 12px; color: var(--text-muted); line-height: 1.5; }
  .aviso :global(.icone) { margin-top: 2px; }
  .aviso b { color: var(--text-secondary); font-weight: 600; }
  .ok { width: 66px; height: 66px; border-radius: 50%; display: grid; place-items: center; color: #fff;
        background: linear-gradient(135deg, #28c25a, #0b8f2c); box-shadow: 0 10px 30px -12px rgba(12, 163, 12, 0.8); }
  .rodape { display: flex; justify-content: space-between; padding-top: 14px; border-top: 1px solid var(--border); }
  .rodape.so { justify-content: center; border-top: 0; }

  .formas { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; margin-top: 14px; }
  .forma { position: relative; display: flex; flex-direction: column; gap: 6px; text-align: left; padding: 16px; border-radius: 13px;
           background: var(--surface-2); border: 1px solid var(--border-strong); color: var(--text-primary); cursor: pointer; }
  .forma:hover { border-color: var(--brand); }
  .forma.escolhida { border-color: var(--brand); box-shadow: 0 0 0 3px var(--ring); }
  .forma-tit { display: flex; align-items: center; gap: 8px; font-size: 16px; font-weight: 650; }
  .forma .marcado { position: absolute; top: 14px; right: 14px; color: var(--brand-2); }
  .pequeno { font-size: 12.5px; line-height: 1.45; }
  .demo { margin-top: 8px; padding: 12px; border-radius: 10px; background: var(--page); border: 1px solid var(--border);
          height: 122px; display: flex; flex-direction: column; gap: 7px; justify-content: flex-end; overflow: hidden; }
  .d-linha { font-size: 12.5px; padding: 6px 10px; border-radius: 9px; width: fit-content; max-width: 100%; opacity: 0; }
  .d-voce { align-self: flex-end; background: var(--bubble-me); color: #fff; display: flex; align-items: center; gap: 7px; }
  .d-radio { background: var(--surface-3); box-shadow: inset 3px 0 0 var(--series-1); }
  .d-botao { padding: 0; display: flex; align-items: center; gap: 8px; align-self: flex-end; }
  .d-tecla { display: grid; place-items: center; width: 30px; height: 30px; border-radius: 50%; font: 700 11px var(--num);
             background: var(--brand-grad); color: #fff; box-shadow: 0 3px 0 color-mix(in srgb, var(--brand) 55%, #000); }
  .d-bip { font-size: 11px; color: var(--text-muted); font-style: italic; }
  .d-onda { display: inline-flex; gap: 2px; align-items: center; height: 12px; }
  .d-onda i { width: 2px; height: 4px; background: #fff; border-radius: 1px; animation: onda 0.6s ease-in-out infinite alternate; }
  .d-onda i:nth-child(2) { animation-delay: 0.15s; } .d-onda i:nth-child(3) { animation-delay: 0.3s; } .d-onda i:nth-child(4) { animation-delay: 0.45s; }
  @keyframes onda { to { height: 12px; } }

  .v1 { animation: aparece 6s infinite 0.4s; } .v2 { animation: aparece 6s infinite 1.9s; }
  .b1 { animation: aparece 6s infinite 0.3s; } .b2 { animation: aparece 6s infinite 1.3s; } .b3 { animation: aparece 6s infinite 2.6s; }
  .b1 .d-tecla { animation: aperta 6s infinite 0.3s; }
  @keyframes aparece { 0% { opacity: 0; transform: translateY(6px); } 6%, 62% { opacity: 1; transform: none; } 72%, 100% { opacity: 0; } }
  @keyframes aperta { 0%, 5% { transform: translateY(0); } 7%, 11% { transform: translateY(3px); box-shadow: none; } 14%, 100% { transform: translateY(0); } }
  @media (prefers-reduced-motion: reduce) {
    .d-linha { animation: none !important; opacity: 1; } .d-onda i, .b1 .d-tecla { animation: none; }
  }
  .ouvir { margin-top: 10px; }
  .aviso.destaque { padding: 10px 12px; border-radius: 9px; background: var(--surface-2); border: 1px solid var(--border); margin: 0 0 10px; }
  .fim-botoes { display: flex; gap: 12px; align-items: center; justify-content: center; margin-top: 6px; flex-wrap: wrap; }
</style>
