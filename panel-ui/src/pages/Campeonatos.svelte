<script>

  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import { CORES, iniciais } from "../lib/camp.js";
  import Icon from "../lib/Icon.svelte";
  import FundoFoto from "../lib/FundoFoto.svelte";
  import { colunasDa } from "../lib/foto.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import FormLiga from "../lib/FormLiga.svelte";
  import { t } from "../lib/i18n.svelte.js";

  let { ir, finalizados = false } = $props();

  let todos = $state(null), todasLigas = $state([]);
  const ligaFim = $derived(new Set(todasLigas.filter((l) => l.finalizada).map((l) => l.id)));
  const acabou = (c) => c.finalizado || ligaFim.has(c.liga);
  const camps = $derived(todos && todos.filter((c) => acabou(c) === vendo));
  const ligas = $derived(todasLigas.filter((l) => (vendo ? l.finalizada || camps?.some((c) => c.liga === l.id) : !l.finalizada)));
  const guardados = $derived((todos || []).filter(acabou).length + todasLigas.filter((l) => l.finalizada && !todos?.some((c) => c.liga === l.id)).length);

  const vendo = $derived(finalizados && guardados > 0);
  const ver = (sim) => ir("campeonatos", { finalizados: sim });
  let editando = $state(undefined), apagandoLiga = $state(false);
  const carregar = () => Promise.all([api("campeonatos"), api("ligas")]).then(([c, l]) => { todasLigas = l; todos = c; if (finalizados && !guardados) ver(false); }).catch(() => (todos = []));
  carregar();
  const grupos = $derived([...ligas.map((l) => ({ ...l, camps: camps.filter((c) => c.liga === l.id) })),
    { id: "", nome: "", camps: (camps || []).filter((c) => !ligas.some((l) => l.id === c.liga)) }].filter((g) => g.id || g.camps.length));

  let arrasta = $state(null), sobre = $state(null), some = $state(null), erro = $state(false);
  const mostra = $derived(arrasta && ligas.length && !grupos.some((g) => !g.id) ? [...grupos, { id: "", nome: "", camps: [] }] : grupos);
  async function solta(liga) {
    const c = arrasta;
    arrasta = sobre = null;
    if (!c || (c.liga || "") === liga) return;
    todos = todos.map((x) => (x.id === c.id ? { ...x, liga: liga || null } : x));
    erro = !(await api("campeonato_salvar", c.id, { liga: liga || null })).ok;
    carregar();
  }
  const cai = (g) => arrasta && (arrasta.liga || "") !== g.id;
  async function apagar(id) { some = null; erro = !(await api("campeonato_apagar", id)).ok; carregar(); }
  async function finalizar(qual, id, sim) { erro = !(await api(`${qual}_finalizar`, id, sim)).ok; carregar(); }

  const mudarLiga = (g, apaga) => { apagandoLiga = apaga; editando = { ...g, camps: todos.filter((c) => c.liga === g.id) }; };
  const novo = (liga) => ir("novocampeonato", { liga });

  const COLUNA = 296, VAO = 16;
  let largura = $state(980);
  const cabem = $derived(Math.max(1, Math.floor((largura + VAO) / (COLUNA + VAO))));
  const n = (k, x) => t(x === 1 ? `${k}1` : `${k}s`, { n: x });
</script>

<div class="tela">
  {#if camps === null}<Esqueleto tipo="tabela" />
  {:else if !todos.length && !todasLigas.length}
    <div class="cabeca"><div><h1>{t("camp.titulo")}</h1><div class="sub">{t("camp.sub")}</div></div></div>
    <div class="escolha">
      <div class="card"><svg viewBox="0 0 260 150" aria-hidden="true"><rect x="20" y="12" width="220" height="126" rx="12" fill="none" stroke="var(--border-strong)" stroke-width="2" />
          {#each ["#c99410", "#8b97a5", "#bd7a45", "var(--surface-3)"] as c, i}<rect x="36" y={28 + i * 27} width="18" height="14" rx="4" fill={c} /><rect x="64" y={31 + i * 27} width={78 - i * 10} height="8" rx="4" fill="var(--surface-3)" /><rect x={146 + i * 15} y={31 + i * 27} width={76 - i * 15} height="8" rx="4" fill={CORES.vermelho} />{/each}</svg>
        <h3>{t("camp.criar_camp")}</h3><p>{t("camp.o_que_camp")}</p><button class="btn primario" onclick={() => novo()} data-teste="camp-criar">{t("camp.criar_camp")}</button></div>
      <div class="card"><svg viewBox="0 0 260 150" aria-hidden="true">
          {#each [["azul", 12], ["verde", 92], ["vermelho", 172]] as [c, x]}<path d="M130 40V60M130 60H{x + 38}V76" fill="none" stroke="var(--border-strong)" stroke-width="2" /><rect {x} y="76" width="76" height="60" rx="10" fill={CORES[c]} /><rect x={x + 12} y="92" width="40" height="7" rx="3.5" fill="#fff" opacity=".85" /><rect x={x + 12} y="108" width="52" height="6" rx="3" fill="#fff" opacity=".45" />{/each}
          <path d="M112 6h36v24l-18 12-18-12z" fill="var(--text-primary)" /></svg>
        <h3>{t("camp.criar_liga")}</h3><p>{t("camp.o_que_liga")}</p><button class="btn primario" onclick={() => (editando = null)} data-teste="liga-criar">{t("camp.criar_liga")}</button></div>
    </div>
  {:else}
    <div class="cabeca"><div><h1>{t(vendo ? "camp.finalizados" : "camp.titulo")}</h1><div class="sub">{ligas.length ? `${n("camp.n_liga", ligas.length)} · ` : ""}{n("camp.n_camp", camps.length)}</div></div>
      <div class="acoes">{#if vendo}<button class="btn" onclick={() => ver(false)} data-teste="ver-ativos">← {t("camp.titulo")}</button>
        {:else}{#if guardados}<button class="btn" onclick={() => ver(true)} data-teste="ver-finalizados">{t("camp.finalizados")} ({guardados})</button>{/if}<button class="btn" onclick={() => (editando = null)} data-teste="liga-criar">{t("camp.criar_liga")}</button><button class="btn primario" onclick={() => novo()} data-teste="camp-criar">{t("camp.criar_camp")}</button>{/if}</div></div>
    {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}
    {#if vendo || (ligas.length && camps.length)}<div class="muted arraste">{t(vendo ? "camp.finalizados_dica" : "camp.arraste")}</div>{/if}
    {#if !camps.length && !ligas.length}<div class="card vazio-t">{t("camp.todos_finalizados")}</div>{/if}
    <div class="grupos" bind:clientWidth={largura} style:--colunas={cabem} style:--topo={ligas.some((l) => l.foto) ? "80px" : "48px"}>
    {#each mostra as g (g.id)}
      {@const cols = g.id ? colunasDa(g.camps.length, cabem) : cabem}
      <section class:liga={g.id} style:grid-column="span {cols}" style:--dentro={cols} class:cai={cai(g)} class:sobre={cai(g) && sobre === g.id} aria-label={g.nome || t("camp.soltos")} data-teste="grupo-liga"
        ondragover={(e) => { if (cai(g)) { e.preventDefault(); sobre = g.id; } }} ondragleave={(e) => { if (!e.currentTarget.contains(e.relatedTarget)) sobre = null; }}
        ondrop={(e) => { e.preventDefault(); solta(g.id); }}>
        {#if g.id}<div class="liga-t" class:com-foto={g.foto} data-teste="liga"><FundoFoto foto={g.foto} /><span class="escudo" style:background={CORES[g.cor]}>{iniciais(g.nome)}</span>
            <div class="meio"><h2 title={g.nome}>{g.nome}</h2><div class="muted">{n("camp.n_camp", g.camps.length)} · {n("camp.n_corrida", g.camps.reduce((s, c) => s + c.etapas, 0))}</div></div>
            {#if !vendo || g.finalizada}<div class="icones">{@render icone("lapis", t("camp.editar"), "", () => mudarLiga(g, false), "liga-mudar")}
              {@render fim(() => finalizar("liga", g.id, !vendo), "camp.finalizar_liga_dica", "liga-finalizar")}
              {@render icone("lixeira", t("camp.excluir"), "", () => mudarLiga(g, true), "liga-excluir")}</div>{/if}</div>
        {:else if ligas.length}<div class="liga-t"><h2>{t("camp.soltos")}</h2></div>{/if}
        {#if cai(g)}<div class="aqui"><b>{t(g.id ? "camp.soltar" : "camp.soltar_fora", { liga: g.nome })}</b></div>{/if}
        <div class="cs" class:vazio={!g.id && !g.camps.length}>
          {#each g.camps as c (c.id)}
            <div class="cx" class:indo={arrasta?.id === c.id} style:--cor={CORES[c.cor]} role="group" aria-label={c.nome} draggable={!vendo && ligas.length > 0} data-teste="cartao-camp"
              ondragstart={(e) => { e.dataTransfer.effectAllowed = "move"; e.dataTransfer.setData("text/plain", c.nome); setTimeout(() => (arrasta = c)); }} ondragend={() => (arrasta = sobre = null)}>
            <button class="cc" data-teste="campeonato" onclick={() => ir("campeonato", { id: c.id })}>
              <span class="faixa"><FundoFoto foto={c.foto} />{#if c.contorno && !c.foto}<svg viewBox="-6 -6 112 112" aria-hidden="true"><polyline points={c.contorno} /></svg>{/if}
                <b title={c.nome}>{c.nome}</b><span>{c.previstas ? t(c.previstas === 1 ? "camp.x_de_1" : "camp.x_de_y", { n: c.etapas, total: c.previstas }) : n("camp.etapa", c.etapas)}{c.ultima ? ` · ${t("camp.ultima", { nome: c.ultima })}` : ""}</span></span>
              {#if c.topo.length}<span class="corpo"><span><span class="posg">{F.pos(c.pos)}</span><span class="muted">{t("camp.sua_pos")}</span></span>
                <span class="mini">{#each c.topo as x (x.pos)}<span class:eu={x.voce}><i>{x.pos}</i><span class="nm">{x.nome || t("camp.voce")}</span><span>{F.numero(x.pontos, { maximumFractionDigits: 2 })}</span></span>{/each}</span></span>
              {:else}<span class="corpo so"><span class="muted">{t("camp.sem_corridas")}</span></span>{/if}
              {#if c.previstas}<span class="segs">{#each { length: c.previstas } as _, i}<i class:ok={i < c.etapas}></i>{/each}</span>{/if}
            </button>
            {#if some === c.id}<div class="pe"><span class="muted">{t("camp.excluir_este")}</span><button class="btn mini perigo" onclick={() => apagar(c.id)} data-teste="cartao-excluir-sim">{t("camp.excluir")}</button><button class="btn mini" onclick={() => (some = null)}>{t("cmd.cancelar")}</button></div>
            {:else}<div class="icones">{@render icone("lapis", t("camp.editar"), "", () => ir("campeonato", { id: c.id, estado: { aba: "regras" } }), "cartao-editar")}
              {#if !ligaFim.has(c.liga)}{@render fim(() => finalizar("campeonato", c.id, !vendo), "camp.finalizar_dica", "cartao-finalizar")}{/if}
              {@render icone("lixeira", t("camp.excluir"), "", () => (some = c.id), "cartao-excluir")}</div>{/if}</div>
          {/each}
          {#if g.id && !g.camps.length && !vendo}<button class="mais" onclick={() => novo(g.id)} data-teste="liga-novo"><b>+</b>{t("camp.criar_camp")}</button>{/if}
        </div>
        {#if g.id && g.camps.length && !vendo}<div class="pe-liga"><button class="btn mini" onclick={() => novo(g.id)} title={t("camp.criar_nesta")} data-teste="liga-novo">+ {t("camp.campeonato")}</button></div>{/if}
      </section>
    {/each}
    </div>
  {/if}
</div>
{#if editando !== undefined}<FormLiga liga={editando} apagando={apagandoLiga} fechar={(mudou) => { editando = undefined; apagandoLiga = false; if (mudou) carregar(); }} />{/if}

{#snippet icone(desenho, nome, dica, clique, teste)}<button class={desenho} title={dica ? `${nome}: ${dica}` : nome} aria-label={nome} onclick={clique} data-teste={teste}><Icon nome={desenho} tamanho={16} /></button>{/snippet}
{#snippet fim(clique, dica, teste)}{@render icone(vendo ? "volta" : "bandeira", t(vendo ? "camp.reabrir" : "camp.finalizar"), vendo ? "" : t(dica), clique, teste)}{/snippet}

<style>

  .icones { display: flex; gap: 6px; opacity: 0; transition: opacity 0.15s; }
  .cx > .icones, .liga-t > .icones:not(.fundo-foto) { position: absolute; top: 9px; right: 9px; }
  .cx:hover > .icones, .liga:hover > .liga-t > .icones, .icones:focus-within { opacity: 1; }
  @media (hover: none) { .icones { opacity: 1; } }
  .icones button { display: grid; place-items: center; width: 32px; height: 32px; padding: 0; border: 1px solid rgb(255 255 255 / 0.22); border-radius: 9px; background: rgb(16 18 22 / 0.82); color: #fff; cursor: pointer; }
  .icones button:hover { background: rgb(16 18 22); border-color: #fff; } .icones .lixeira:hover { background: #b3261e; border-color: #b3261e; }
  .escolha { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  .escolha .card { padding: 26px; display: grid; gap: 12px; justify-items: start; align-content: start; }
  .escolha svg { width: 260px; height: 150px; justify-self: center; }
  .escolha h3 { margin: 0; font-size: 21px; } .escolha p { margin: 0; color: var(--text-secondary); line-height: 1.5; }
  .acoes { display: flex; gap: 10px; flex-wrap: wrap; } .vazio-t { padding: 26px; color: var(--text-secondary); }
  .grupos { display: grid; grid-template-columns: repeat(var(--colunas), minmax(0, 1fr)); gap: 24px 16px; align-items: stretch; }
  section { position: relative; min-width: 0; display: flex; flex-direction: column; } .vazio { min-height: 90px; }
  .liga { border: 1px solid var(--border); border-radius: 18px; padding: 12px; background: color-mix(in srgb, var(--surface-2) 45%, transparent); }
  .liga-t { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; position: relative; min-height: var(--topo); box-sizing: border-box; border-radius: 12px; }
  .liga-t > :global(:not(.fundo-foto)) { position: relative; }
  .com-foto { padding: 10px 14px; } .liga-t.com-foto h2, .com-foto .muted { color: #fff; }
  .pe-liga { display: flex; margin-top: auto; padding-top: 12px; }
  .liga-t h2 { overflow-wrap: anywhere; margin: 0; font-size: 17px; text-transform: none; letter-spacing: 0; color: var(--text-primary); }
  .liga-t .meio { flex: 1; min-width: 0; } .liga-t .muted { font-size: 13px; }
  .escudo { width: 36px; height: 40px; display: grid; place-items: center; color: #fff; font-weight: 800; font-size: 13px; clip-path: polygon(0 0, 100% 0, 100% 68%, 50% 100%, 0 68%); padding-bottom: 5px; box-sizing: border-box; }
  .cs { display: grid; grid-template-columns: repeat(var(--dentro), minmax(0, 1fr)); gap: 14px; }
  .cx { position: relative; display: flex; flex-direction: column; overflow: hidden; border: 1px solid var(--border); border-radius: 16px; background: var(--surface-1); transition: border-color 0.15s, transform 0.15s; }
  .cx:hover { border-color: var(--cor); transform: translateY(-2px); } .indo { opacity: 0.45; }
  .cc { display: flex; flex-direction: column; flex: 1; border: 0; background: none; padding: 0; color: inherit; font: inherit; text-align: left; cursor: pointer; }
  .pe { display: flex; justify-content: flex-end; align-items: center; gap: 8px; padding: 8px 12px; border-top: 1px solid var(--border); font-size: 13px; } .pe .muted { margin-right: auto; }
  .arraste { font-size: 13px; margin: -6px 0 16px; } .erro { color: var(--critical-text); margin-bottom: 12px; }
  .cai { outline: 2px dashed var(--border-strong); outline-offset: 3px; border-radius: 18px; } .sobre { outline-color: var(--brand); background: color-mix(in srgb, var(--brand) 7%, transparent); }
  .aqui { position: absolute; inset: 0; z-index: 2; display: grid; place-items: center; border-radius: 14px; pointer-events: none; background: color-mix(in srgb, var(--surface-1) 55%, transparent); }
  .aqui b { padding: 12px 22px; border-radius: 999px; background: var(--surface-3); font-size: 15px; } .sobre .aqui b { background: var(--brand); color: #fff; }
  .faixa { position: relative; min-height: 92px; background: var(--cor); color: #fff; padding: 12px 16px; overflow: hidden; box-sizing: border-box; }
  .faixa svg { position: absolute; right: 8px; top: -4px; width: 104px; height: 100px; opacity: 0.32; }
  .faixa polyline { fill: none; stroke: #fff; stroke-width: 3; stroke-linejoin: round; }
  .faixa b { font-size: 17px; line-height: 1.25; min-height: 2.5em; display: block; position: relative; overflow-wrap: anywhere; } .faixa > span:last-child { position: relative; font-size: 12.5px; }
  .corpo { padding: 12px 16px; display: grid; grid-template-columns: 76px minmax(0, 1fr); gap: 12px; align-items: center; flex: 1; }
  .so { grid-template-columns: 1fr; min-height: 66px; }
  .posg { display: block; font-family: var(--num); font-size: 38px; font-weight: 700; line-height: 1; }
  .corpo .muted { font-size: 12px; }
  .corpo .mini { display: grid; gap: 5px; font-size: 13px; color: var(--text-secondary); min-width: 0; }
  .corpo .mini > span { display: grid; grid-template-columns: 22px 1fr auto; gap: 8px; min-width: 0; }
  .nm { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .corpo .mini i { font-style: normal; color: var(--text-muted); } .corpo .mini .eu { font-weight: 700; color: var(--text-primary); }
  .segs { display: flex; gap: 4px; padding: 0 16px 14px; } .segs i { flex: 1; height: 5px; border-radius: 3px; background: var(--surface-3); } .segs .ok { background: var(--cor); }
  .mais { min-height: 130px; border: 1.5px dashed var(--border-strong); border-radius: 16px; background: none; color: var(--text-secondary); font: inherit; cursor: pointer; }
  .mais b { display: block; font-size: 28px; color: var(--brand); } .mais:hover { border-color: var(--brand); color: var(--text-primary); }
  @media (max-width: 900px) { .escolha { grid-template-columns: 1fr; } }
</style>
