<script>

  import { onDestroy } from "svelte";
  import { api } from "../lib/api.svelte.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import { vigiarAparelhos } from "../lib/aparelhos.js";
  import { radio } from "../lib/radio.svelte.js";
  import { t, lingua, definirIdioma } from "../lib/i18n.svelte.js";
  import CopiaSeguranca from "../lib/CopiaSeguranca.svelte";
  import PastaDados from "../lib/PastaDados.svelte";
  import TesteMicrofone from "../lib/TesteMicrofone.svelte";
  import * as F from "../lib/fmt.js";
  import { bytesParaApagar } from "../lib/armazenamento.js";

  let { rever = () => {} } = $props();

  let dados = $state(null);
  let estado = $state({});
  let guiaCable = $state(window.__guiaCable ?? false);
  let reiniciando = $state(false);
  let ouvindo = $state(false);
  let saidas = $state([]);
  let microfones = $state([]);

  api("configuracoes", false).then((d) => {
    dados = d;
  });
  onDestroy(vigiarAparelhos((r) => { microfones = r.microfones; saidas = r.alto_falantes; }));

  let arm = $state(null);
  let marcados = $state([]);
  let limpaGrav = $state(true);
  let limpaDet = $state(true);
  let confirmar = $state(null);
  let limpando = $state(false);
  let limpeza = $state("");
  const carregarArm = () => api("armazenamento").then((r) => (arm = r)).catch(() => {});
  carregarArm();
  const mb = (b) => {
    if (!b) return "0 MB";
    const txt = b >= 1e9 ? `${(b / 1e9).toFixed(1)} GB` : `${Math.max(b / 1e6, 0.1).toFixed(1)} MB`;
    return lingua.atual === "pt-BR" ? txt.replace(".", ",") : txt;
  };
  const anos = $derived.by(() => {
    const g = {};
    for (const m of arm?.meses || []) (g[m.mes.slice(0, 4)] ||= []).push(m);
    return Object.entries(g).sort((x, y) => y[0].localeCompare(x[0]));
  });
  const nomeMes = (m) => new Date(`${m}-15T12:00`).toLocaleDateString(lingua.atual === "pt-BR" ? "pt-BR" : "en-US", { month: "long" });
  const marcado = (m) => marcados.includes(m);
  const alternar = (m) => (marcados = marcado(m) ? marcados.filter((x) => x !== m) : [...marcados, m]);
  const anoTodo = (lista) => lista.every((m) => marcado(m.mes));
  const alternarAno = (lista) => {
    const todos = anoTodo(lista);
    const meses = lista.map((m) => m.mes);
    marcados = todos ? marcados.filter((x) => !meses.includes(x)) : [...new Set([...marcados, ...meses])];
  };

  const aApagar = $derived(bytesParaApagar(arm?.meses, marcados, limpaGrav, limpaDet));
  const oQue = () => [limpaGrav && "gravacoes", limpaDet && "detalhes"].filter(Boolean);
  async function prever() {
    limpeza = "";
    const r = await api("armazenamento_previa", [...marcados], oQue());
    if (!r?.ok) return;
    if (!r.gravacoes && !r.sessoes) limpeza = t("arm.nada");
    else confirmar = r;
  }
  async function apagar() {
    limpando = true;
    const r = await api("armazenamento_apagar", [...marcados], oQue());
    limpando = false;
    confirmar = null;
    limpeza = r?.ok ? t("arm.feito", { tam: mb(r.bytes) }) : t("arm.erro");
    marcados = [];
    carregarArm();
  }

  const campo = (k) => dados?.campos.find((c) => c.chave === k);

  async function salvar(c, valor) {
    estado = { ...estado, [c.chave]: "salvando" };
    const r = await api("configuracao_salvar", c.chave, valor);
    if (r.ok) {
      c.valor = r.valor;
      if (c.tipo === "botao") c.nome = r.nome;
      estado = { ...estado, [c.chave]: "salvo" };
      if (radio.ligado) radio.pendente = true;
      setTimeout(() => { if (estado[c.chave] === "salvo") estado = { ...estado, [c.chave]: "" }; }, 2500);
    } else {
      estado = { ...estado, [c.chave]: `erro: ${r.erro}` };
    }
  }

  async function detectar(c) {
    estado = { ...estado, [c.chave]: "esperando" };
    const r = await api("detectar_botao");
    if (r.botao) await salvar(c, r.botao);
    else estado = { ...estado, [c.chave]: `erro: ${r.erro}` };
  }

  async function ouvir() {
    ouvindo = true;
    await api("ouvir_voz", campo("voz").valor, campo("velocidade_voz").valor, campo("volume").valor, campo("efeito_radio").valor);
    ouvindo = false;
  }

  async function reiniciar() {
    reiniciando = true;
    const r = await api("radio_reiniciar");
    radio.erro = r?.erro || "";
    reiniciando = false;
    radio.pendente = false;
  }

  async function trocarIdioma(l) {
    definirIdioma(l);
    try {
      await api("idioma_salvar", l);
      if (radio.ligado) radio.pendente = true;
      dados = await api("configuracoes");
    } catch {  }
  }
  const fmt = (c, v) => (c.chave === "volume" ? `${Math.round(v * 100)}%` : c.chave === "velocidade_voz" ? `${Number(v).toFixed(2)}×` : v);
</script>
<div class="tela">

<div class="cabeca"><div><h1>{t("cfg.titulo")}</h1><div class="sub">{@html t("cfg.sub_html")}</div></div>
  <div class="acoes"><button class="btn" onclick={rever}>{t("cfg.rever")}</button></div></div>

<div class="card idioma">
  <div><b>{t("cfg.idioma")}</b><div class="sub">{t("cfg.idioma_nota")}</div></div>
  <div class="idiomas" role="group" aria-label={t("cfg.idioma")}>
    <button class="btn" class:primario={lingua.atual === "pt-BR"} aria-pressed={lingua.atual === "pt-BR"} onclick={() => trocarIdioma("pt-BR")}>{t("idioma.pt")}</button>
    <button class="btn" class:primario={lingua.atual === "en"} aria-pressed={lingua.atual === "en"} onclick={() => trocarIdioma("en")}>{t("idioma.en")}</button>
  </div>
</div>

{#if radio.pendente}
  <div class="faixa">
    {t("cfg.faixa")}
    <button class="btn primario" disabled={reiniciando} onclick={reiniciar}>{reiniciando ? t("cfg.reiniciando") : t("cfg.reiniciar")}</button>
  </div>
{/if}

{#if !dados}
  <Esqueleto tipo="configuracoes" />
{:else}
  {#each dados.grupos as g}
    <div class="card grupo">
      <h2>{g}</h2>
      {#if dados.notas?.[g]}<div class="muted nota-grupo">{dados.notas[g]}</div>{/if}
      {#each dados.campos.filter((c) => c.grupo === g) as c (c.chave)}
        <div class="linha">
          <div class="rotulo">
            <div class="nome">{c.rotulo}
              {#if c.dica}
                <span class="info" class:aviso={c.tipo === "botao"} tabindex="0" aria-label={c.dica}>{c.tipo === "botao" ? "!" : "?"}
                  <span class="balao-info">{c.dica}</span></span>
              {/if}
            </div>
            {#if c.ajuda}<div class="muted ajuda">{c.ajuda}</div>{/if}
          </div>
          <div class="controle">
            {#if c.tipo === "texto"}
              <input type="text" value={c.valor} onchange={(e) => salvar(c, e.currentTarget.value.trim())} />
            {:else if c.tipo === "booleano"}
              <button class="chave" class:on={c.valor} role="switch" aria-checked={c.valor} aria-label={c.rotulo}
                onclick={() => salvar(c, !c.valor)}><span class="bola"></span></button>
              <span class="estado-chave" class:on={c.valor}>{c.valor ? t("cfg.ativado") : t("cfg.desativado")}</span>
              {#if c.chave === "ponte_call"}<button class="link-guia" onclick={() => (guiaCable = true)}>{t("cfg.como_configurar")}</button>{/if}
            {:else if c.tipo === "slider"}
              <input type="range" class="regua" min={c.min} max={c.max} step={c.passo} value={c.valor}
                style="--p: {((c.valor - c.min) / (c.max - c.min)) * 100}%"
                oninput={(e) => (c.valor = Number(e.currentTarget.value))} onchange={(e) => salvar(c, Number(e.currentTarget.value))} />
              <span class="valor pilula num">{fmt(c, c.valor)}</span>
            {:else if c.tipo === "escolha"}
              <select value={c.valor} onchange={(e) => salvar(c, isNaN(Number(e.currentTarget.value)) ? e.currentTarget.value : Number(e.currentTarget.value))}>
                {#each c.opcoes as [v, texto]}<option value={v}>{texto}</option>{/each}
              </select>
            {:else if c.tipo === "voz"}
              <select value={c.valor} onchange={(e) => salvar(c, e.currentTarget.value)}>
                {#each dados.vozes as v}<option value={v}>{F.nomeVoz(v)}{F.sotaque(v) ? ` (${t(F.sotaque(v))})` : ""}</option>{/each}
              </select>
              <button class="btn" disabled={ouvindo} onclick={ouvir}>{ouvindo ? t("cfg.falando") : t("bv.ouvir")}</button>
            {:else if c.tipo === "microfone"}
              <select value={c.valor ?? ""} onchange={(e) => salvar(c, e.currentTarget.value || null)}>
                <option value="">{t("bv.mic.padrao_windows")}</option>
                {#each microfones as m}<option value={m.id}>{m.nome}{m.padrao ? t("bv.mic.padrao") : ""}</option>{/each}
                {#if c.valor && !microfones.some((m) => m.id === c.valor)}<option value={c.valor}>{c.valor}</option>{/if}
              </select>
              <TesteMicrofone microfone={c.valor ?? ""} saida={campo("alto_falante")?.valor ?? ""} />
            {:else if c.tipo === "alto_falante"}
              <select value={c.valor ?? ""} onchange={(e) => salvar(c, e.currentTarget.value || null)}>
                <option value="">{t("bv.mic.padrao_windows")}</option>
                {#each saidas as m}<option value={m.id}>{m.nome}{m.padrao ? t("bv.mic.padrao") : ""}</option>{/each}
                {#if c.valor && !saidas.some((m) => m.id === c.valor)}<option value={c.valor}>{c.valor}</option>{/if}
              </select>
              <button class="btn" disabled={ouvindo} onclick={ouvir}>{ouvindo ? t("cfg.falando") : t("mic.saida_ouvir")}</button>
            {:else if c.tipo === "botao"}
              <span class="valor">{estado[c.chave] === "esperando" ? t("bv.mic.aperte") : c.valor ? c.nome : t("bv.mic.nenhum")}</span>
              <button class="btn" disabled={estado[c.chave] === "esperando"} onclick={() => detectar(c)}>{t("bv.mic.detectar")}</button>
              {#if c.valor}<button class="btn" onclick={() => salvar(c, null)}>{t("bv.mic.tirar")}</button>{/if}
            {/if}
            {#if estado[c.chave] === "salvo"}<span class="ok">✓ {t("cfg.salvo")}</span>
            {:else if (estado[c.chave] || "").startsWith("erro")}<span class="erro">{estado[c.chave].slice(6)}</span>{/if}
          </div>
        </div>
      {/each}
    </div>
  {/each}
{/if}
</div>

<div class="card grupo armazenamento">
  <h2>{t("arm.titulo")}</h2>
  {#if arm}
    <div class="arm-itens">
      <div class="arm-item"><div class="muted">{t("arm.gravacoes")}</div><div class="arm-valor">{mb(arm.gravacoes.bytes)}</div>
        <div class="sub-mini muted">{t("arm.n_gravacoes", { n: arm.gravacoes.n })}</div></div>
      <div class="arm-item"><div class="muted">{t("arm.relatorios")}</div><div class="arm-valor">{mb(arm.relatorios.bytes)}</div>
        <div class="sub-mini muted">{t("arm.n_sessoes", { n: arm.relatorios.n })}</div></div>
      <div class="arm-item"><div class="muted">{t("arm.total")}</div><div class="arm-valor">{mb(arm.total_bytes)}</div></div>
    </div>
  {/if}
  <PastaDados {mb} />
  <CopiaSeguranca {mb} aoTrazer={carregarArm} />
  {#if arm}
   <section class="secao limpeza">
    <h3>{t("arm.limpeza")}</h3>
    <p class="muted dica-arm">{t("arm.dica")}</p>
    {#if anos.length}
      <table class="arm-meses">
        <thead><tr><th class="caixa"></th><th>{t("arm.mes")}</th><th class="num">{t("arm.gravacoes")}</th>
          <th class="num">{t("arm.detalhes")}</th><th class="num">{t("arm.sessoes")}</th></tr></thead>
        <tbody>
          {#each anos as [ano, lista] (ano)}
            <tr class="ano"><td class="caixa"><input type="checkbox" checked={anoTodo(lista)} onchange={() => alternarAno(lista)}
              aria-label={t("arm.ano_todo", { ano })} /></td><td colspan="4"><b>{ano}</b> <span class="muted">· {t("arm.ano_todo", { ano })}</span></td></tr>
            {#each lista as m (m.mes)}
              <tr class:marcado={marcado(m.mes)} onclick={() => alternar(m.mes)} class="clicavel">
                <td class="caixa"><input type="checkbox" checked={marcado(m.mes)} onclick={(e) => e.stopPropagation()}
                  onchange={() => alternar(m.mes)} aria-label={nomeMes(m.mes)} /></td>
                <td class="mes">{nomeMes(m.mes)}</td>
                <td class="num">{m.gravacoes ? `${mb(m.grav_bytes)} · ${m.gravacoes}` : "—"}</td>
                <td class="num">{m.det_bytes ? mb(m.det_bytes) : "—"}</td>
                <td class="num">{m.sessoes || "—"}</td>
              </tr>
            {/each}
          {/each}
        </tbody>
      </table>
    {/if}
    <div class="arm-limpar">
      <label class="check"><input type="checkbox" bind:checked={limpaGrav} /> {t("arm.o_gravacoes")}</label>
      <label class="check"><input type="checkbox" bind:checked={limpaDet} /> {t("arm.o_detalhes")}</label>
      <button class="btn" class:perigo={aApagar > 0} disabled={!aApagar} onclick={prever}>
        {t("arm.apagar_tam", { tam: mb(aApagar) })}</button>
    </div>
    <p class="muted sub-mini">{t("arm.fica")}</p>
    {#if limpeza}<div class="sub-mini feito">{limpeza}</div>{/if}
   </section>
  {/if}
</div>

{#if confirmar}
  <div class="fundo" role="presentation" onclick={() => !limpando && (confirmar = null)}>
    <div class="dialogo card" role="dialog" aria-modal="true" tabindex="-1" onclick={(e) => e.stopPropagation()}
      onkeydown={(e) => e.key === "Escape" && !limpando && (confirmar = null)}>
      <h2>{t("arm.certeza")}</h2>
      <p>{t("arm.vai", { tam: mb(confirmar.bytes) })}</p>
      <ul class="arm-lista">
        {#if confirmar.gravacoes}<li>{t("arm.vai_gravacoes", { n: confirmar.gravacoes })}</li>{/if}
        {#if confirmar.sessoes}<li>{t("arm.vai_sessoes", { n: confirmar.sessoes })}</li>{/if}
      </ul>
      <p class="muted">{t("arm.fica")}</p>
      <div class="botoes" style="gap: 8px">
        <button class="btn" disabled={limpando} onclick={() => (confirmar = null)}>{t("arm.cancelar")}</button>
        <button class="btn perigo" disabled={limpando} onclick={apagar}>{limpando ? t("arm.apagando") : t("arm.apagar")}</button>
      </div>
    </div>
  </div>
{/if}

{#if guiaCable}
  <div class="fundo" role="presentation" onclick={() => (guiaCable = false)}>
    <div class="dialogo card" role="dialog" aria-modal="true" tabindex="-1" onclick={(e) => e.stopPropagation()}
      onkeydown={(e) => e.key === "Escape" && (guiaCable = false)}>
      <h2>{t("cfg.cable.titulo")}</h2>
      <p class="muted">{@html t("cfg.cable.texto_html")}</p>
      <ol class="passos">
        <li>{@html t("cfg.cable.passo1_html")}
          <button class="link-guia" onclick={() => api("abrir_link", "vbcable")}>vb-audio.com/Cable</button>.</li>
        <li>{@html t("cfg.cable.passo2_html")}</li>
        <li>{@html t("cfg.cable.passo3_html")}</li>
        <li>{@html t("cfg.cable.passo4_html")}</li>
      </ol>
      <div class="nota-guia">{@html t("cfg.cable.nota_html")}</div>
      <div class="botoes"><button class="btn primario" onclick={() => (guiaCable = false)}>{t("cfg.entendi")}</button></div>
    </div>
  </div>
{/if}

<style>
  .card.idioma { display: flex; align-items: center; justify-content: space-between; gap: 16px; margin-bottom: 14px; }
  .idiomas { display: flex; gap: 8px; }
  .sub { margin-bottom: 14px; }
  code { background: var(--surface-2); padding: 1px 6px; border-radius: 4px; }
  .faixa { display: flex; align-items: center; gap: 14px; justify-content: space-between; background: color-mix(in srgb, var(--warning) 10%, var(--surface-1));
           border: 1px solid color-mix(in srgb, var(--warning) 40%, transparent); border-radius: var(--radius); padding: 10px 16px; margin-bottom: 14px; }
  .grupo { margin-bottom: 14px; }
  .nota-grupo { font-size: 13px; margin: 2px 0 8px; max-width: 760px; }
  .linha { display: grid; grid-template-columns: minmax(240px, 1fr) minmax(320px, 1.2fr); gap: 20px; padding: 12px 0;
           border-top: 1px solid var(--grid); align-items: center; }
  .linha:first-of-type { border-top: 0; }
  .nome { font-weight: 550; display: flex; align-items: center; gap: 8px; }

  .info { position: relative; display: inline-grid; place-items: center; width: 17px; height: 17px; border-radius: 50%;
          font-size: 10.5px; font-weight: 800; cursor: help; color: var(--text-muted);
          background: var(--surface-2); border: 1px solid var(--border-strong); transition: color 0.12s, border-color 0.12s; }
  .info:hover, .info:focus { color: var(--text-primary); border-color: var(--text-muted); outline: none; }
  .info.aviso { color: var(--warning-text); background: color-mix(in srgb, var(--warning) 16%, transparent);
                border-color: color-mix(in srgb, var(--warning) 50%, transparent); }
  .balao-info { position: absolute; left: 26px; top: 50%; transform: translateY(-50%); width: 300px; z-index: 5;
                padding: 10px 12px; border-radius: 10px; font-size: 12.5px; font-weight: 400; line-height: 1.45;
                color: var(--text-primary); background: var(--surface-3); border: 1px solid var(--border-strong);
                box-shadow: 0 10px 30px -10px rgba(0, 0, 0, 0.6); opacity: 0; pointer-events: none; transition: opacity 0.12s; }
  .info:hover .balao-info, .info:focus .balao-info { opacity: 1; }
  .ajuda { font-size: 12px; margin-top: 2px; }
  .controle { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
  .controle input[type="text"], .controle select { min-width: 240px; }

  .regua { -webkit-appearance: none; appearance: none; width: 240px; height: 22px; background: transparent; cursor: pointer; margin: 0; }
  .regua:focus { outline: none; box-shadow: none; }
  .regua::-webkit-slider-runnable-track {
    height: 8px; border-radius: 999px; border: 1px solid var(--border);
    background: linear-gradient(90deg, var(--brand-2), var(--brand)) 0 / var(--p) 100% no-repeat, var(--surface-3); }
  .regua::-webkit-slider-thumb {
    -webkit-appearance: none; width: 20px; height: 20px; margin-top: -7px; border-radius: 50%; background: #fff;
    border: 3px solid var(--brand); box-shadow: 0 2px 8px rgba(0, 0, 0, 0.35); transition: transform 0.12s; }
  .regua:hover::-webkit-slider-thumb, .regua:active::-webkit-slider-thumb { transform: scale(1.12); }
  .regua:focus-visible::-webkit-slider-thumb { box-shadow: 0 0 0 4px var(--ring); }
  .valor { color: var(--text-secondary); min-width: 50px; }
  .pilula { min-width: 58px; text-align: center; padding: 3px 10px; border-radius: 8px; background: var(--surface-2); border: 1px solid var(--border);
            color: var(--text-primary); font-weight: 600; font-size: 13px; }
  .ok { color: var(--good-text); font-size: 12px; }
  .erro { color: var(--critical); font-size: 12px; }

  .chave { width: 52px; height: 28px; border-radius: 999px; border: 1px solid var(--border-strong); background: var(--surface-3);
           position: relative; cursor: pointer; padding: 0; transition: background 0.18s, border-color 0.18s;
           box-shadow: inset 0 1px 3px rgba(0, 0, 0, 0.3); }
  .chave .bola { position: absolute; top: 3px; left: 3px; width: 20px; height: 20px; border-radius: 50%; background: #fff;
                 box-shadow: 0 2px 5px rgba(0, 0, 0, 0.35); transition: transform 0.18s cubic-bezier(.3, 1.4, .6, 1); }
  .chave.on { background: var(--brand-grad); border-color: transparent; }
  .chave.on .bola { transform: translateX(24px); }
  .chave:focus-visible { outline: none; box-shadow: 0 0 0 4px var(--ring); }
  .estado-chave { font-size: 12.5px; color: var(--text-muted); min-width: 64px; }
  .estado-chave.on { color: var(--text-primary); font-weight: 600; }
  .link-guia { background: none; border: 0; padding: 0; color: var(--series-1); cursor: pointer; font-size: 13px;
               text-decoration: underline; text-underline-offset: 3px; }
  .arm-itens { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; margin: 6px 0 10px; }
  .arm-item { background: var(--surface-2); border-radius: var(--radius-sm); padding: 10px 14px; }
  .arm-valor { font-size: 22px; font-weight: 650; font-family: var(--num); font-variant-numeric: tabular-nums; }
  .sub-mini { font-size: 12px; margin-top: 2px; }
  .dica-arm { font-size: 12.5px; margin: 4px 0 10px; }
  .armazenamento :global(.secao) { border-top: 1px solid var(--grid); margin-top: 16px; padding-top: 14px; }
  .armazenamento :global(.secao h3) { margin: 0 0 4px; font-size: 14px; font-weight: 650; color: var(--text-primary); }
  .armazenamento :global(.secao > p.muted) { font-size: 12.5px; margin: 0 0 6px; }
  .arm-limpar { display: flex; flex-wrap: wrap; gap: 16px; align-items: center; margin-top: 10px; }
  .arm-limpar .check { display: flex; gap: 6px; align-items: center; font-size: 13px; color: var(--text-secondary); }
  .arm-limpar .btn { margin-left: auto; }
  .arm-meses { margin-top: 6px; max-width: 720px; }
  .arm-meses td, .arm-meses th { padding: 6px 8px; }
  .arm-meses .caixa { width: 32px; text-align: center; }
  .arm-meses tr.ano td { background: var(--surface-2); }
  .arm-meses .mes { text-transform: capitalize; }
  .arm-meses tr.marcado td { background: color-mix(in srgb, var(--critical) 10%, transparent); }
  .arm-lista { margin: 4px 0 10px 18px; line-height: 1.6; }
  .feito { color: var(--good-text); margin-top: 6px; }
  .btn.perigo { background: var(--critical); color: #fff; border-color: var(--critical); }
  @media (max-width: 640px) { .arm-itens { grid-template-columns: 1fr; } }
  .fundo { position: fixed; inset: 0; background: var(--overlay); display: grid; place-items: center; z-index: 10; }
  .dialogo { max-width: 540px; padding: 22px 26px; }
  .dialogo h2 { color: var(--text-primary); font-size: 17px; text-transform: none; letter-spacing: 0; }
  .dialogo p { line-height: 1.5; margin: 6px 0 10px; }
  .passos { margin: 0; padding-left: 20px; display: grid; gap: 9px; line-height: 1.5; color: var(--text-secondary); }
  .passos b { color: var(--text-primary); }
  .nota-guia { margin-top: 14px; padding: 10px 12px; border-radius: 9px; font-size: 12.5px; line-height: 1.45;
               background: color-mix(in srgb, var(--warning) 10%, transparent); border: 1px solid color-mix(in srgb, var(--warning) 35%, transparent); }
  .botoes { display: flex; justify-content: flex-end; margin-top: 16px; }
  code { background: var(--surface-2); padding: 1px 6px; border-radius: 4px; font-size: 12px; }
</style>
