<script>

  import { onMount, tick } from "svelte";
  import { api } from "../lib/api.svelte.js";
  import { radio, ligar } from "../lib/radio.svelte.js";
  import * as F from "../lib/fmt.js";
  import Icon from "../lib/Icon.svelte";
  import Logo from "../lib/Logo.svelte";
  import { t } from "../lib/i18n.svelte.js";

  let linhas = $state([]);
  let fim = -1;
  let lista = $state();
  let colado = true;
  let detalhes = $state(false);

  let buscando = false;
  async function buscar() {
    if (buscando) return;
    buscando = true;
    try {
      const r = await api("ao_vivo", fim);
      fim = r.fim;
      if (r.linhas.length) {
        linhas = [...linhas, ...r.linhas].slice(-1500);
        if (colado) {
          await tick();
          lista?.scrollTo({ top: lista.scrollHeight });
        }
      }
    } catch {

    } finally {
      buscando = false;
    }
  }

  onMount(() => {
    buscar();
    const timer = setInterval(buscar, 700);
    return () => clearInterval(timer);
  });

  function rolou() {
    colado = lista.scrollHeight - lista.scrollTop - lista.clientHeight < 60;
  }

  const hora = F.hora;

  function semChamada(tx) {
    const s = (tx || "").replace(/^\s*(r[aá]dio\s+)?chefe?(?=[\s,]|$)[\s,]*/i, "").trim() || tx;
    return s.charAt(0).toUpperCase() + s.slice(1);
  }
  function avisoSimples(l) {
    const tx = l.texto || "";
    if (l.tipo === "estado" && /encontrado|AMS2 found/i.test(tx)) return t("av.jogo_aberto");
    if (l.tipo === "estado" && /esperando|waiting for/i.test(tx)) return t("av.esperando_jogo");
    if ((l.tipo === "sistema" || l.tipo === "estado") && /fechado|AMS2 closed/i.test(tx)) return t("av.jogo_fechado");
    return null;
  }

  function categoria(l, prio) {
    const k = l.chave || "", tx = l.texto || "";
    if (prio === "emergencia") return { cat: "urgente", tag: t("av.tag.urgente") };
    if (k.startsWith("resposta.")) return { cat: "resposta", tag: t("av.tag.resposta") };
    if (k.startsWith("azul.") || k.startsWith("bandeiras.azul")) return { cat: "azul", tag: t("av.tag.azul") };
    if (k.startsWith("bandeiras.")) return /verde|livre|green|clear/i.test(tx) ? { cat: "verde", tag: t("av.tag.verde") } : { cat: "bandeira", tag: t("av.tag.bandeira") };
    if (k.startsWith("dano.")) return { cat: "dano", tag: t("av.tag.dano") };
    if (k.startsWith("pit.") || k.startsWith("estrategia.") || k.startsWith("combustivel.")) return { cat: "box", tag: t("av.tag.box") };
    if (k.startsWith("tempos.") || k.startsWith("treino.volta")) return { cat: "tempo", tag: t("av.tag.tempo") };
    if (k.startsWith("perigo.") || k.startsWith("retorno.")) return { cat: "perigo", tag: t("av.tag.perigo") };
    if (k.startsWith("guia.")) return { cat: "guia", tag: t("av.tag.guia") };
    return { cat: "normal", tag: "" };
  }
  const SISTEMA = new Set(["regras", "pista", "gravador", "sistema", "estado", "call"]);

  const itens = $derived(linhas.map((l) => {
    if (l.tipo === "falou") {
      const p = (l.chave || "").startsWith("guia.") ? "guia" : (l.prioridade || "").toLowerCase();
      return { tipo: "radio", texto: l.texto, hora: hora(l.hora), prio: p, resposta: (l.chave || "").startsWith("resposta."),
               ...categoria(l, p) };
    }
    if (l.tipo === "ouviu") {
      if (l.comando) return { tipo: "voce", texto: semChamada(l.texto), hora: hora(l.hora) };
      return detalhes ? { tipo: "ruido", texto: l.texto, hora: hora(l.hora) } : null;
    }
    if (l.tipo === "radio") return { tipo: "divisor", texto: l.texto === "ligado" ? t("av.radio_ligado") : t("av.radio_desligado"), hora: hora(l.hora) };

    if (!detalhes) {
      const simples = avisoSimples(l);
      return simples ? { tipo: "sistema", texto: simples, hora: hora(l.hora) } : null;
    }
    if (l.tipo === "interrompido") return { tipo: "nota", texto: l.motivo ? t("av.cortada_motivo", { motivo: l.motivo }) : t("av.cortada"), hora: hora(l.hora) };
    if (l.tipo === "descartou") return detalhes ? { tipo: "nota", texto: t("av.nao_falou", { motivo: l.motivo, texto: l.texto }), hora: hora(l.hora) } : null;
    if (SISTEMA.has(l.tipo)) return { tipo: "sistema", texto: l.tipo === "call" ? `Call ${l.texto}` : l.texto, hora: hora(l.hora) };
    return null;
  }).filter(Boolean));

  const st = $derived(radio.ligado ? radio.status : null);
  const naPista = $derived(st && st.pista);
  const multi = $derived(st && st.posicao_classe);
  const restante = $derived.by(() => {
    if (!st) return "";
    if (st.voltas_total) return t("av.de_total", { n: st.voltas_total });
    if (st.tempo_restante != null) {
      const s = Math.max(0, Math.round(st.tempo_restante));
      return t("av.restantes", { tempo: `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}` });
    }
    return "";
  });
  const combPct = $derived(st && st.combustivel != null && st.tanque ? Math.min(100, (100 * st.combustivel) / st.tanque) : null);
  const combAlerta = $derived(st && st.voltas_combustivel != null && st.voltas_restantes != null && st.voltas_combustivel < st.voltas_restantes);
  const gap = (s) => (s == null ? "—" : `${s.toFixed(1)}s`);
</script>

<div class="tela">
  <div class="cabeca">
    <div>
      <h1>{t("menu.aovivo")}</h1>
      <div class="sub">
        {#if naPista}{F.pista(st.pista)} · {F.carroCurto(st.carro)} · {F.tipo(st.sessao)}
        {:else if radio.ligado}{t("av.sub_ligado")}
        {:else}{t("av.sub_desligado")}{/if}
      </div>
    </div>
    <div class="acoes">
      {#if st?.safety_car}<span class="badge warning"><Icon nome="alerta" tamanho={12} />Safety car</span>{/if}
      {#if st?.assistindo}<span class="badge">{t("av.assistindo", { nome: st.assistindo })}</span>{/if}
      {#if st && st.pit && st.pit !== "fora_do_pit"}<span class="badge">{t("av.no_box")}</span>{/if}
      <label class="chk"><input type="checkbox" bind:checked={detalhes} /> {t("av.detalhes")}</label>
    </div>
  </div>

  {#if naPista}
    <div class="faixa">
      {#if !F.soTempo(st.sessao)}<div class="bloco pos">
        <div class="rot"><Icon nome="trofeu" tamanho={13} />{multi ? t("av.na_classe") : t("av.posicao")}</div>
        <div class="numero digitos">P{multi ? st.posicao_classe : st.posicao ?? "—"}<small>/{multi ? st.carros_classe : st.carros}</small></div>
        {#if multi}<div class="pe">{t("av.no_geral", { pos: st.posicao, n: st.carros })}</div>{/if}
      </div>{/if}
      <div class="bloco">
        <div class="rot"><Icon nome="volta" tamanho={13} />{t("av.volta")}</div>
        <div class="numero digitos">{st.volta}</div>
        <div class="pe">{restante}</div>
      </div>
      <div class="bloco">
        <div class="rot"><Icon nome="relogio" tamanho={13} />{t("av.tempos")}</div>
        <div class="par"><span class="muted">{t("av.ultima")}</span><span class="digitos medio">{F.tempo(st.ultima_volta)}</span></div>
        <div class="par"><span class="muted">{t("av.melhor")}</span><span class="digitos medio roxo">{F.tempo(st.melhor_volta)}</span></div>
      </div>
      <div class="bloco">
        <div class="rot"><Icon nome="distancia" tamanho={13} />{t("av.distancia")}</div>
        <div class="par"><span class="muted"><Icon nome="seta_cima" tamanho={12} /> {t("av.frente")}</span><span class="digitos medio">{gap(st.gap_frente)}</span></div>
        <div class="par"><span class="muted"><Icon nome="seta_baixo" tamanho={12} /> {t("av.tras")}</span><span class="digitos medio">{gap(st.gap_tras)}</span></div>
      </div>
      <div class="bloco">
        <div class="rot"><Icon nome="combustivel" tamanho={13} />{t("av.combustivel")}</div>
        <div class="numero digitos" class:alerta={combAlerta}>{st.combustivel != null ? st.combustivel.toFixed(1) : "—"}<small>L</small></div>
        {#if combPct != null}<div class="barra"><span style="width:{combPct}%" class:alerta={combAlerta}></span></div>{/if}
        <div class="pe">{st.voltas_combustivel != null ? t("av.da_voltas", { n: st.voltas_combustivel.toFixed(1) }) : t("av.medindo")}</div>
      </div>
      <div class="bloco">
        <div class="rot"><Icon nome="pneu" tamanho={13} />{t("av.pneu")}</div>
        <div class="numero digitos">{st.pneu_desgaste != null ? Math.round(st.pneu_desgaste * 100) : "—"}<small>%</small></div>
        {#if st.pneu_desgaste != null}<div class="barra pneu"><span style="width:{Math.min(100, st.pneu_desgaste * 100)}%"></span></div>{/if}
      </div>
    </div>
  {:else if radio.ligado}
    <div class="esperando card"><span class="pontos"><i></i><i></i><i></i></span> {t("av.esperando_ams2")}</div>
  {/if}

  {#if !radio.ligado && !itens.length}
    <div class="hero card">
      <Logo tamanho={68} />
      <h2>{t("av.hero.titulo")}</h2>
      <p class="muted">{t("av.hero.texto")}</p>
      <button class="btn primario grande" disabled={radio.ocupado} onclick={ligar}><Icon nome="ligar" />{radio.ocupado ? t("app.ligando") : t("app.ligar")}</button>
      {#if radio.erro}<div class="erro">{radio.erro}</div>{/if}
      {#if radio.ligando}<p class="muted">{t("app.ligando_dica")}</p>{/if}
      <ol class="passos">
        <li><Icon nome="jogo" tamanho={16} /><span>{@html t("av.hero.passo1_html")}</span></li>
        <li><Icon nome="info" tamanho={16} /><span>{@html t("av.hero.passo2_html")}</span></li>
        <li><Icon nome="microfone" tamanho={16} /><span>{@html t("av.hero.passo3_html")}</span></li>
      </ol>
    </div>
  {:else}
    <div class="conversa card" class:baixa={naPista} bind:this={lista} onscroll={rolou}>
      {#if !radio.ligado}<div class="aviso-velho muted">{t("av.conversa_velha")}</div>{/if}
      {#if !itens.length}
        <div class="vazio">{t("av.vazio")}</div>
      {/if}
      {#each itens as it}
        {#if it.tipo === "radio"}
          <div class="linha esq">
            <span class="avatar"><Logo tamanho={26} /></span>
            <div class="balao radio {it.prio} cat-{it.cat}">
              <div class="quem">{t("app.nome")}{#if it.tag}<span class="tag">{it.tag}</span>{/if}<span class="hora">{it.hora}</span></div>
              {it.texto}
            </div>
          </div>
        {:else if it.tipo === "voce"}
          <div class="linha dir">
            <div class="balao voce"><div class="quem">{t("av.voce")}<span class="hora">{it.hora}</span></div>{it.texto}</div>
          </div>
        {:else if it.tipo === "ruido"}
          <div class="linha dir"><div class="ruido">{t("av.ruido", { texto: it.texto, hora: it.hora })}</div></div>
        {:else if it.tipo === "divisor"}
          <div class="divisor"><span>{it.texto} · {it.hora}</span></div>
        {:else}
          <div class="sistema {it.tipo}"><span class="hora">{it.hora}</span>{it.texto}</div>
        {/if}
      {/each}
    </div>
  {/if}
</div>

<style>
  .chk { display: flex; gap: 6px; align-items: center; cursor: pointer; font-size: 13px; color: var(--text-muted); }
  .badge :global(.icone) { display: inline; }

  .faixa { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); background: var(--surface-1); border: 1px solid var(--border);
           border-radius: var(--radius); margin-bottom: 14px; overflow: hidden; }
  .bloco { padding: 14px 16px 15px; border-left: 1px solid var(--border); min-width: 0; }
  .bloco:first-child { border-left: 0; }
  .bloco.pos { background: linear-gradient(135deg, var(--glow), transparent 70%); }
  .rot { display: flex; align-items: center; gap: 6px; font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.1em;
         color: var(--text-muted); font-weight: 600; margin-bottom: 6px; }
  .numero { font-size: 32px; font-weight: 600; line-height: 1.05; }
  .numero small { font-size: 15px; color: var(--text-muted); margin-left: 2px; font-weight: 500; }
  .numero.alerta { color: var(--warning); }
  .pe { font-size: 12px; color: var(--text-secondary); margin-top: 5px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .par { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; font-size: 12px; }
  .par .muted { display: inline-flex; align-items: center; gap: 3px; }
  .medio { font-size: 19px; font-weight: 600; color: var(--text-primary); }
  .roxo { color: var(--best); }
  .barra { height: 4px; border-radius: 99px; background: var(--surface-3); margin-top: 8px; overflow: hidden; }
  .barra span { display: block; height: 100%; background: var(--series-1); border-radius: 99px; }
  .barra span.alerta { background: var(--warning); }
  .barra.pneu span { background: var(--series-3); }

  .esperando { display: flex; align-items: center; gap: 12px; color: var(--text-secondary); margin-bottom: 14px; padding: 14px 18px; }
  .pontos { display: inline-flex; gap: 4px; }
  .pontos i { width: 6px; height: 6px; border-radius: 50%; background: var(--good-text); opacity: 0.35; animation: piscar 1.2s infinite; }
  .pontos i:nth-child(2) { animation-delay: 0.2s; }
  .pontos i:nth-child(3) { animation-delay: 0.4s; }
  @keyframes piscar { 50% { opacity: 1; } }

  .hero { display: flex; flex-direction: column; align-items: center; text-align: center; padding: 46px 30px 34px; gap: 6px;
          background: radial-gradient(500px 220px at 50% 0%, var(--glow), transparent 70%), var(--surface-1); }
  .hero h2 { all: unset; font-size: 24px; font-weight: 650; margin-top: 14px; }
  .hero p { max-width: 520px; margin: 4px 0 18px; }
  .erro { color: var(--critical); margin-top: 10px; }
  .passos { list-style: none; padding: 0; margin: 28px 0 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px;
            text-align: left; max-width: 860px; width: 100%; }
  .passos li { display: flex; gap: 10px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 11px; padding: 12px 14px;
               color: var(--text-secondary); font-size: 13px; }
  .passos li :global(.icone) { color: var(--brand-2); margin-top: 1px; }
  .passos b { color: var(--text-primary); font-weight: 600; }

  .conversa { height: calc(100vh - 160px); overflow-y: auto; display: flex; flex-direction: column; gap: 10px; padding: 20px 22px; }
  .conversa.baixa { height: calc(100vh - 290px); }
  .aviso-velho { text-align: center; font-size: 12px; }
  .linha { display: flex; align-items: flex-end; gap: 9px; }
  .linha.dir { justify-content: flex-end; }
  .avatar { margin-bottom: 2px; opacity: 0.95; }
  .balao { max-width: min(660px, 76%); padding: 9px 14px 10px; border-radius: 16px; line-height: 1.45; }
  .balao .quem { display: flex; gap: 10px; align-items: baseline; font-size: 11px; color: var(--text-muted); margin-bottom: 2px; font-weight: 600; }
  .balao .hora { font-weight: 400; margin-left: auto; }
  .balao.radio { background: var(--surface-2); border: 1px solid var(--border); border-bottom-left-radius: 5px; box-shadow: inset 3px 0 0 var(--series-1); }

  .balao.radio { --cor: var(--series-1); box-shadow: inset 4px 0 0 var(--cor); }
  .balao.radio.cat-resposta { --cor: var(--series-1); }
  .balao.radio.cat-bandeira { --cor: #f5c400; }
  .balao.radio.cat-verde { --cor: var(--good-text); }
  .balao.radio.cat-azul { --cor: #2f8cff; }
  .balao.radio.cat-dano { --cor: var(--critical); }
  .balao.radio.cat-box { --cor: #f08a24; }
  .balao.radio.cat-tempo { --cor: var(--best); }
  .balao.radio.cat-perigo { --cor: #f5c400; }
  .balao.radio.cat-guia { --cor: var(--series-3); }
  .balao.radio.cat-normal { --cor: var(--text-muted); }
  .tag { font-size: 10px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.06em; padding: 1px 7px; border-radius: 5px;
         color: var(--cor); background: color-mix(in srgb, var(--cor) 14%, transparent); border: 1px solid color-mix(in srgb, var(--cor) 40%, transparent); }

  .balao.radio.cat-urgente { --cor: #f2c230; background: color-mix(in srgb, #f2c230 16%, var(--surface-2)); color: var(--text-primary);
                            border-color: color-mix(in srgb, #f2c230 55%, transparent); box-shadow: inset 4px 0 0 #f2c230; font-weight: 700; }
  .balao.radio.cat-urgente .tag { color: #1a1400; background: #f2c230; border-color: #f2c230; }
  .balao.voce { background: var(--bubble-me); border-bottom-right-radius: 5px; color: #fff; }
  .balao.voce .quem { color: rgba(255, 255, 255, 0.78); }
  .ruido { font-size: 12px; color: var(--text-muted); font-style: italic; }
  .sistema { align-self: center; display: flex; gap: 8px; font-size: 12px; color: var(--text-secondary); background: var(--page);
             border: 1px solid var(--border); border-radius: 999px; padding: 4px 13px; max-width: 86%; }
  .sistema .hora { color: var(--text-muted); }
  .sistema.nota { color: var(--text-muted); border-style: dashed; }
  .divisor { display: flex; align-items: center; gap: 12px; color: var(--text-muted); font-size: 11.5px; margin: 10px 0; text-transform: uppercase;
             letter-spacing: 0.08em; }
  .divisor::before, .divisor::after { content: ""; flex: 1; height: 1px; background: var(--axis); }
</style>
