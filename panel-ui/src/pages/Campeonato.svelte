<script>

  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Chart from "../lib/Chart.svelte";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import { confronto, noGrafico, pontosDigitados } from "../lib/camp.js";
  import { C, eixoX, eixoY, tooltip, grade } from "../lib/theme.js";
  import { t } from "../lib/i18n.svelte.js";

  let { id, ir, voltar, inicial = {}, guardar = () => {} } = $props();
  let c = $state(null), sumiu = $state(false), erro = $state(false);
  let aba = $state(inicial.aba || "tabela"), classe = $state(inicial.classe ?? null);
  $effect(() => guardar({ aba, classe }));
  const carregar = () => api("campeonato", id).then((r) => { c = r; sumiu = !r; if (r) abrirRegras(r); });
  async function mudar(m) {
    erro = !(await api("campeonato_salvar", id, $state.snapshot(m))).ok;
    await carregar();
  }
  const nome = (n) => (n === c.chave_eu ? c.eu || t("camp.voce") : n);
  const pts = (x) => F.numero(x, { maximumFractionDigits: 2 });
  const chaves = $derived(c ? Object.keys(c.tabelas) : []);
  const qual = $derived(classe != null && chaves.includes(classe) ? classe : chaves[0]);
  const tab = $derived(c?.tabelas[qual]);
  const LISTA = 25;
  let todosNaTabela = $state(false);
  const ABAS = ["tabela", "etapas", "confronto", "regras"];

  const cor = (l, i) => (l.voce ? C.series[0] : C.series[(i % (C.series.length - 1)) + 1]);
  const op = $derived.by(() => {
    if (!tab || c.etapas.length < 2) return null;
    const quem = noGrafico(tab.linhas);
    return { grid: grade({ right: 20 }), tooltip: tooltip({ trigger: "axis", order: "valueDesc" }),
      xAxis: eixoX({ type: "category", data: c.etapas.map((_, i) => `${i + 1}`), name: t("camp.eixo"), nameLocation: "middle", nameGap: 26 }),
      yAxis: eixoY({ type: "value" }),
      series: quem.map((l, i) => ({ type: "line", name: nome(l.nome), data: tab.evolucao[l.nome], symbolSize: 6,
        lineStyle: { width: l.voce ? 3.2 : 1.8, color: cor(l, i) }, itemStyle: { color: cor(l, i) } })) };
  });

  let aberta = $state(null);
  const etapa = $derived(c?.etapas.find((e) => e.sessao === aberta));
  const nomesDe = (campo) => etapa.resultado.filter((r) => r[campo]).map((r) => r.nome);
  const naEtapa = (m) => mudar({ etapa: { sessao: aberta, ...m } });
  function mover(i, passo) {
    const ordem = etapa.resultado.map((r) => r.nome);
    [ordem[i], ordem[i + passo]] = [ordem[i + passo], ordem[i]];
    naEtapa({ ordem });
  }
  const marcar = (campo, n, sim) => naEtapa({ [campo]: sim ? [...nomesDe(campo), n] : nomesDe(campo).filter((x) => x !== n) });

  let um = $state(inicial.um ?? null), dois = $state(null);
  const a = $derived(tab?.linhas.some((l) => l.nome === um) ? um : (tab?.linhas.find((l) => l.voce) || tab?.linhas[0])?.nome);
  const b = $derived.by(() => {
    if (!tab) return null;
    if (dois !== a && tab.linhas.some((l) => l.nome === dois)) return dois;
    const i = tab.linhas.findIndex((l) => l.nome === a);
    return (tab.linhas[i - 1] || tab.linhas[i + 1])?.nome;
  });
  const duelo = $derived(tab && a && b ? confronto(tab, a, b) : null);
  const cel = (e) => (!e ? "—" : e.dsq ? t("camp.dsq") : e.fora ? t("camp.ab") : F.pos(e.pos));

  let r = $state(null), pontosTxt = $state(""), colado = $state(""), lido = $state(null), apagando = $state(false);
  let nomeNovo = $state(""), de = $state(""), para = $state("");
  function abrirRegras(x) {
    r = { ...x.regras };
    pontosTxt = x.regras.pontos.join(" - ");
    nomeNovo = x.nome;
  }
  const digitados = $derived(pontosDigitados(pontosTxt));
  const salvarRegras = () => mudar({ nome: nomeNovo, regras: { ...r, pontos: digitados } });
  const ler = async () => (lido = (await api("ler_regulamento", colado)).pontos);
  const todos = $derived(c ? [...new Set(c.etapas.flatMap((e) => e.resultado.map((x) => x.nome)))].sort((x, y) => nome(x).localeCompare(nome(y))) : []);
  async function apagar() { if ((await api("campeonato_apagar", id)).ok) ir("campeonatos"); else erro = true; }
  carregar();
</script>

<div class="tela" data-teste="tela-campeonato">
  <button class="btn" onclick={voltar}>← {t("bv.voltar")}</button>
  {#if sumiu}<div class="card vazio" style="margin-top:14px">{t("camp.sumiu")}</div>
  {:else if !c}<Esqueleto tipo="tabela" />
  {:else}
    <div class="cabeca"><div><h1>{c.nome}</h1>
      <div class="sub">{t(c.etapas.length === 1 ? "camp.etapa1" : "camp.etapas", { n: c.etapas.length })}{c.regras.etapas_previstas ? ` ${t("camp.de", { n: c.regras.etapas_previstas })}` : ""}{tab.em_jogo ? ` · ${t("camp.em_jogo", { n: pts(tab.em_jogo) })}` : ""}</div></div>
      <div class="acoes">
        {#if chaves.length > 1}<select value={qual} onchange={(e) => (classe = e.target.value)} aria-label={t("tra.classe")}>{#each chaves as k}<option value={k}>{k}</option>{/each}</select>{/if}
        <div class="seletor">{#each ABAS as x}<button class:ativo={aba === x} onclick={() => (aba = x)} data-teste="camp-aba-{x}">{t(`camp.aba.${x}`)}</button>{/each}</div>
      </div></div>
    {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}

    {#if !c.etapas.length && aba !== "regras"}<div class="card vazio">{t("camp.sem_etapas")}</div>
    {:else if aba === "tabela"}
      <div class="card"><div class="rola"><table>
        <thead><tr><th class="num">{t("camp.col.pos")}</th><th>{t("cor.piloto")}</th><th class="num">{t("camp.col.pontos")}</th><th class="num">{t("camp.col.atras")}</th><th class="num">{t("camp.col.vitorias")}</th><th class="num">{t("camp.col.podios")}</th>
          {#each c.etapas as e, i (e.sessao)}<th class="num" title="{e.nome} · {F.dia(e.data)}">{i + 1}</th>{/each}</tr></thead>
        <tbody>{#each todosNaTabela ? tab.linhas : tab.linhas.filter((l, i) => i < LISTA || l.voce) as l (l.pos)}
          <tr class:voce={l.voce}><td class="num">{l.pos}</td><td class="quem">{nome(l.nome)}</td><td class="num total">{pts(l.pontos)}</td>
            <td class="num secondary">{l.atras ? `−${pts(l.atras)}` : "—"}</td><td class="num">{l.vitorias || "—"}</td><td class="num">{l.podios || "—"}</td>
            {#each l.etapas as e, i}<td class="num etapa" class:descartada={e && l.descartadas.includes(i)} title={e ? `${cel(e)}${e.pole ? ` · ${t("camp.pole")}` : ""}${e.volta ? ` · ${t("camp.volta")}` : ""}` : t("camp.faltou")}>{e ? pts(e.pontos) : "—"}</td>{/each}</tr>
        {/each}</tbody></table></div>
        {#if tab.linhas.length > LISTA + 1}<button class="btn mini" style="margin-top:8px" onclick={() => (todosNaTabela = !todosNaTabela)}>{todosNaTabela ? `${t("comum.menos")} ▲` : `${t("comum.mais", { n: tab.linhas.length - LISTA })} ▼`}</button>{/if}
        {#if c.regras.descartes}<div class="muted dica">{t(c.regras.descartes === 1 ? "camp.descarte1" : "camp.descarte", { n: c.regras.descartes })}</div>{/if}
      </div>
      {#if op}<div class="card" style="margin-top:14px"><h2>{t("camp.evolucao")}</h2><Chart option={op} height={300} />
        <div class="legenda">{#each noGrafico(tab.linhas) as l, i}<span><i style:background={cor(l, i)}></i>{nome(l.nome)}</span>{/each}{#if c.regras.descartes}<span class="muted">{t("camp.sem_descarte")}</span>{/if}</div></div>{/if}

    {:else if aba === "etapas"}
      <div class="card"><table>
        <thead><tr><th class="num">{t("camp.col.etapa")}</th><th>{t("tab.pista")}</th><th>{t("tab.quando")}</th><th>{t("camp.vencedor")}</th><th class="num">{t("camp.peso")}</th><th></th></tr></thead>
        <tbody>{#each c.etapas as e, i (e.sessao)}
          <tr><td class="num">{i + 1}</td><td><b>{e.nome}</b></td><td class="secondary">{F.data(e.data)}</td><td>{e.resultado[0] ? nome(e.resultado[0].nome) : "—"}</td>
            <td class="num">{F.numero(e.peso)}×</td>
            <td class="acoes-linha"><button class="btn mini" data-teste="corrigir" onclick={() => (aberta = aberta === e.sessao ? null : e.sessao)}>{t(aberta === e.sessao ? "camp.fechar" : "camp.corrigir")}</button>
              <button class="btn mini" onclick={() => ir("corrida", { id: e.sessao })}>{t("camp.relatorio")}</button></td></tr>
        {/each}</tbody></table></div>
      {#if etapa}
        <div class="card" style="margin-top:14px" data-teste="corrigir-etapa"><h2>{t("camp.corrigir_titulo", { nome: etapa.nome })}</h2>
          <div class="muted dica" style="margin:0 0 10px">{t("camp.corrigir_dica")}</div>
          <div class="campos"><label>{t("camp.nome_etapa")}<input type="text" value={etapa.nome} maxlength="60" onchange={(e) => naEtapa({ nome: e.target.value })} /></label>
            <label>{t("camp.peso_etapa")}<input type="text" class="curto" inputmode="decimal" value={etapa.peso} onchange={(e) => naEtapa({ peso: e.target.value })} /></label>
            <button class="btn" onclick={async () => { await api("campeonato_corrida", id, etapa.sessao, false); aberta = null; carregar(); }}>{t("camp.tirar")}</button></div>
          <div class="rola"><table><thead><tr><th class="num">{t("camp.col.pos")}</th><th></th><th>{t("cor.piloto")}</th><th class="num">{t("camp.abandonou")}</th><th class="num">{t("camp.desclassificado")}</th><th class="num">{t("camp.ajuste")}</th></tr></thead>
            <tbody>{#each etapa.resultado as x, i (`${etapa.sessao}|${x.nome}`)}
              <tr class:voce={x.nome === c.chave_eu}><td class="num">{i + 1}</td>
                <td class="setas"><button class="btn mini" disabled={!i} aria-label={t("camp.sobe", { nome: nome(x.nome) })} onclick={() => mover(i, -1)}>▲</button><button class="btn mini" disabled={i === etapa.resultado.length - 1} aria-label={t("camp.desce", { nome: nome(x.nome) })} onclick={() => mover(i, 1)}>▼</button></td>
                <td>{nome(x.nome)}{#if chaves.length > 1}<span class="muted"> · {x.classe}</span>{/if}</td>
                <td class="num"><input type="checkbox" checked={x.fora} aria-label={t("camp.abandonou")} onchange={(e) => marcar("fora", x.nome, e.target.checked)} /></td>
                <td class="num"><input type="checkbox" checked={x.dsq} aria-label={t("camp.desclassificado")} onchange={(e) => marcar("dsq", x.nome, e.target.checked)} /></td>
                <td class="num"><input type="text" class="curto" inputmode="decimal" value={etapa.ajustes[x.nome] ?? ""} placeholder="0" aria-label={t("camp.ajuste")} onchange={(e) => naEtapa({ ajustes: { ...etapa.ajustes, [x.nome]: e.target.value } })} /></td></tr>
            {/each}</tbody></table></div>
        </div>
      {/if}

    {:else if aba === "confronto"}
      <div class="card">
        <div class="campos centro"><select value={a} onchange={(e) => (um = e.target.value)} aria-label={t("camp.piloto1")}>{#each tab.linhas as l}<option value={l.nome}>{nome(l.nome)}</option>{/each}</select>
          <span class="muted">×</span>
          <select value={b} onchange={(e) => (dois = e.target.value)} aria-label={t("camp.piloto2")}>{#each tab.linhas.filter((l) => l.nome !== a) as l}<option value={l.nome}>{nome(l.nome)}</option>{/each}</select></div>
        {#if duelo}
          <div class="duelo">
            {#each ["corrida", "largada", "pontos", "vitorias", "podios"] as k}
              {@const [x, y] = duelo[k]}
              <span class="lado-a" class:melhor={x > y}>{pts(x)}</span><span class="oque">{t(`camp.duelo.${k}`)}</span><span class="lado-b" class:melhor={y > x}>{pts(y)}</span>
            {/each}
          </div>
          <table><thead><tr><th class="num">{t("camp.col.etapa")}</th><th>{t("tab.pista")}</th><th class="num">{nome(a)}</th><th class="num">{nome(b)}</th></tr></thead>
            <tbody>{#each duelo.etapas as [x, y], i}<tr><td class="num">{i + 1}</td><td>{c.etapas[i].nome}</td>
              <td class="num" class:melhor={x && y && x.pos < y.pos}>{cel(x)}</td><td class="num" class:melhor={x && y && y.pos < x.pos}>{cel(y)}</td></tr>{/each}</tbody></table>
        {:else}<div class="vazio">{t("camp.sem_rival")}</div>{/if}
      </div>

    {:else if r}
      <div class="card regras">
        <label>{t("camp.nome")}<input type="text" bind:value={nomeNovo} maxlength="60" /></label>
        <label>{t("camp.pontos")}<input type="text" bind:value={pontosTxt} data-teste="camp-pontos" /></label>
        <div class="modelos">{#each Object.entries(c.modelos) as [k, lista]}<button class="btn mini" onclick={() => (pontosTxt = lista.join(" - "))}>{t(`camp.modelo.${k}`)}</button>{/each}</div>
        {#if !digitados}<div class="erro">{t("camp.pontos_erro")}</div>{:else}<div class="muted dica">{t("camp.pontos_dica", { n: digitados.length })}</div>{/if}
        <div class="campos">
          <label>{t("camp.pole_regra")}<input type="text" class="curto" inputmode="decimal" bind:value={r.pole} /></label>
          <label>{t("camp.volta_regra")}<input type="text" class="curto" inputmode="decimal" bind:value={r.melhor_volta} /></label>
          <label>{t("camp.descartes")}<input type="text" class="curto" inputmode="numeric" bind:value={r.descartes} /></label>
          <label>{t("camp.previstas")}<input type="text" class="curto" inputmode="numeric" bind:value={r.etapas_previstas} /></label>
        </div>
        <label class="marca"><input type="checkbox" bind:checked={r.abandono_pontua} />{t("camp.abandono_pontua")}</label>
        {#if c.classes.length > 1}<label class="marca"><input type="checkbox" checked={c.por_classe} onchange={(e) => mudar({ por_classe: e.target.checked })} />{t("camp.por_classe")}</label>{/if}
        <div><button class="btn primario" disabled={!digitados || !nomeNovo.trim()} onclick={salvarRegras} data-teste="camp-salvar">{t("camp.salvar")}</button></div>
      </div>
      <div class="card regras" style="margin-top:14px"><h2>{t("camp.colar")}</h2>
        <textarea bind:value={colado} placeholder={t("camp.colar_exemplo")} aria-label={t("camp.colar")} data-teste="camp-colar"></textarea>
        <div class="campos"><button class="btn" disabled={!colado.trim()} onclick={ler} data-teste="camp-ler">{t("camp.ler")}</button>
          {#if lido?.length}<span>{t("camp.achei", { lista: lido.join(" - ") })}</span><button class="btn primario" onclick={() => { pontosTxt = lido.join(" - "); lido = null; }}>{t("camp.usar")}</button>
          {:else if lido}<span class="erro">{t("camp.nao_achei")}</span>{/if}</div>
      </div>
      {#if todos.length}<div class="card regras" style="margin-top:14px"><h2>{t("camp.iguais")}</h2><div class="muted dica" style="margin:0">{t("camp.iguais_dica")}</div>
        {#each Object.entries(c.iguais) as [x, y] (x)}<div class="campos">{nome(x)} = <b>{nome(y)}</b>
          <button class="btn mini" onclick={() => { const m = { ...c.iguais }; delete m[x]; mudar({ iguais: m }); }}>{t("camp.separar")}</button></div>{/each}
        <div class="campos"><select bind:value={de} aria-label={t("camp.iguais_de")}><option value="">{t("camp.iguais_de")}</option>{#each todos.filter((n) => n !== c.chave_eu) as n}<option value={n}>{nome(n)}</option>{/each}</select>
          <span>=</span><select bind:value={para} aria-label={t("camp.iguais_para")}><option value="">{t("camp.iguais_para")}</option>{#each todos.filter((n) => n !== de) as n}<option value={n}>{nome(n)}</option>{/each}</select>
          <button class="btn" disabled={!de || !para || de === para} onclick={() => { mudar({ iguais: { ...c.iguais, [de]: para } }); de = para = ""; }}>{t("camp.juntar")}</button></div></div>{/if}
      <div class="card regras" style="margin-top:14px"><div class="campos">
        {#if apagando}<span>{t("camp.apagar_certeza")}</span><button class="btn" onclick={apagar} data-teste="camp-apagar-sim">{t("camp.apagar_sim")}</button><button class="btn" onclick={() => (apagando = false)}>{t("cmd.cancelar")}</button>
        {:else}<button class="btn" onclick={() => (apagando = true)} data-teste="camp-apagar">{t("camp.apagar")}</button>{/if}</div></div>
    {/if}
  {/if}
</div>

<style>
  .cabeca { margin-top: 14px; }
  .seletor { display: flex; gap: 4px; background: var(--surface-2); border-radius: 10px; padding: 4px; }
  .seletor button { border: 0; background: none; border-radius: 7px; padding: 6px 13px; cursor: pointer; color: var(--text-secondary); font-weight: 600; }
  .seletor .ativo { background: var(--surface-1); color: var(--text-primary); box-shadow: var(--shadow); }
  .rola { overflow-x: auto; }
  td, th { padding: 8px 9px; }
  tr.voce td { background: color-mix(in srgb, var(--brand) 10%, transparent); font-weight: 600; }
  .quem { white-space: nowrap; }
  .total { font-weight: 700; font-size: 15px; }
  .etapa { color: var(--text-secondary); }
  .descartada { text-decoration: line-through; color: var(--text-muted); opacity: 0.7; }
  .dica { font-size: 12.5px; margin-top: 10px; }
  .erro { color: var(--critical-text); margin: 4px 0; }
  .acoes-linha { text-align: right; white-space: nowrap; }
  .campos { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
  .campos.centro { justify-content: center; margin-bottom: 14px; }
  .campos label { display: flex; align-items: center; gap: 8px; color: var(--text-secondary); font-size: 13px; }
  input.curto { width: 64px; min-width: 0; text-align: center; }
  .setas { white-space: nowrap; }
  .setas .btn { padding: 1px 7px; font-size: 10px; margin-right: 3px; }
  .legenda { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 13px; }
  .legenda i { display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 7px; vertical-align: -1px; }
  .duelo { display: grid; grid-template-columns: 1fr auto 1fr; gap: 6px 22px; align-items: baseline; max-width: 460px; margin: 0 auto 18px; }
  .duelo span { font-variant-numeric: tabular-nums; }
  .lado-a { text-align: right; font-size: 21px; font-weight: 700; color: var(--text-secondary); }
  .lado-b { font-size: 21px; font-weight: 700; color: var(--text-secondary); }
  .oque { text-align: center; color: var(--text-muted); font-size: 12.5px; min-width: 130px; }
  .duelo .melhor, td.melhor { color: var(--good-text); }
  .regras { display: grid; gap: 12px; }
  .regras h2 { margin: 0; }
  .regras > label:not(.marca) { display: grid; gap: 5px; color: var(--text-secondary); font-size: 13px; }
  .marca { display: flex; gap: 8px; align-items: center; cursor: pointer; }
  .modelos { display: flex; gap: 6px; flex-wrap: wrap; }
</style>
