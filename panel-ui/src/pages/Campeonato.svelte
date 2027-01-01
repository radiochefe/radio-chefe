<script>

  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Chart from "../lib/Chart.svelte";
  import Icon from "../lib/Icon.svelte";
  import FundoFoto from "../lib/FundoFoto.svelte";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import FormCampeonato from "../lib/FormCampeonato.svelte";
  import EtapaManual from "../lib/EtapaManual.svelte";
  import EquipesCampeonato from "../lib/EquipesCampeonato.svelte";
  import MontarCampeonato from "../lib/MontarCampeonato.svelte";
  import PrevisaoCampeonato from "../lib/PrevisaoCampeonato.svelte";
  import AdicionarCorridas from "../lib/AdicionarCorridas.svelte";
  import Tracado from "../lib/Tracado.svelte";
  import { CORES, confronto, corridasDa, etapasVazias, noGrafico, numeroDa, porRodada } from "../lib/camp.js";
  import { C, eixoX, eixoY, tooltip, grade } from "../lib/theme.js";
  import { t } from "../lib/i18n.svelte.js";

  let { id, ir, inicial = {}, guardar = () => {} } = $props();
  let c = $state(null), sumiu = $state(false), erro = $state(false);
  let aba = $state(inicial.aba || "tabela"), classe = $state(inicial.classe ?? null);

  let rascunho = $state.raw(inicial.rascunho || null), abriuRegras = $state(false);
  $effect(() => { if (aba === "regras") abriuRegras = true; });
  $effect(() => guardar({ aba, classe, aberta, um, dois, rascunho, documento, montar }));
  const carregar = () => api("campeonato", id).then((r) => { c = r; sumiu = !r; });
  const fim = $derived(!!c && (!!c.finalizado || ligas.some((l) => l.id === c.liga && l.finalizada)));
  let ligas = $state([]), adicionando = $state(false), aMao = $state(null), guardado = $state(false);
  api("ligas").then((l) => (ligas = l)).catch(() => {});

  let previsao = $state.raw(null);
  $effect(() => { if (c) { const quem = [c, qual || null]; api("campeonato_previsao", id, qual || null, null).then((r) => { if (quem[0] === c && quem[1] === (qual || null)) previsao = r; }).catch(() => {}); } });
  const parecidos = $derived(c?.parecidos || []);
  const juntar = (pares) => mudar({ iguais: { ...c.iguais, ...Object.fromEntries(pares) } });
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
  const vistos = $derived(tab ? (todosNaTabela ? tab.linhas : tab.linhas.filter((l, i) => i < LISTA || l.voce)) : []);
  const comEquipes = $derived(c?.regras.equipes !== false);
  const ABAS = $derived(["tabela", "etapas", "previsao", ...(comEquipes ? ["equipes"] : []), "confronto", "regras"]);
  $effect(() => { if (c && !ABAS.includes(aba)) aba = "tabela"; });
  const equipeDe = (l) => !comEquipes ? "" : l.etapas.findLast((e) => e?.equipe)?.equipe || "";
  let documento = $state(inicial.documento || false), montar = $state.raw(inicial.montar || null);
  async function acrescentar(lido) {

    if (lido.regras.calendario.length) await mudar({ regras: { ...c.regras, calendario: lido.regras.calendario } });
    erro = !(await api("campeonato_acrescentar", id, lido.corridas)).ok;
    await carregar();
    if (!erro) { documento = false; montar = null; }
  }

  const eu = $derived(tab?.linhas.find((l) => l.voce));
  const rodadas = $derived(c ? porRodada(c.rodadas) : []), varias = $derived(rodadas.some((r) => r.quais.length > 1));
  const feitas = $derived(c?.rodadas.at(-1)?.[0] || 0);
  const previstas = $derived(c?.regras.etapas_previstas ? Math.max(c.regras.etapas_previstas, feitas) : 0);
  const meia = $derived(feitas > 0 && c.rodadas.at(-1)[1] < corridasDa(c.regras, feitas));
  const nVem = $derived(meia ? feitas : feitas + 1), vem = $derived(c?.regras.calendario?.[nVem - 1]);
  const acabou = $derived(previstas > 0 && feitas >= previstas && !meia);
  const frase = $derived.by(() => {
    if (!eu) return "";
    if (eu.pos > 1) return t(eu.atras === 1 ? "camp.atras1" : eu.atras ? "camp.atras" : "camp.empatado", { n: pts(eu.atras) });
    if (acabou) return t("camp.campeao");
    const folga = tab.linhas[1] ? eu.pontos - tab.linhas[1].pontos : 0;
    return !tab.linhas[1] ? "" : t(folga === 1 ? "camp.folga1" : folga ? "camp.folga" : "camp.empatado", { n: pts(folga) });
  });
  const ultima = $derived(c?.contornos[c.etapas.at(-1)?.pista_id]);
  const abrirEtapa = (s) => { aba = "etapas"; aberta = aberta === s ? null : s; };

  const cor = (l, i) => (l.voce ? C.series[0] : C.series[(i % (C.series.length - 1)) + 1]);
  const op = $derived.by(() => {
    if (!tab || c.etapas.length < 2) return null;
    const quem = noGrafico(tab.linhas);
    return { grid: grade({ right: 20 }), tooltip: tooltip({ trigger: "axis", order: "valueDesc" }),
      xAxis: eixoX({ type: "category", data: c.rodadas.map(numeroDa), name: t("camp.eixo"), nameLocation: "middle", nameGap: 26 }),
      yAxis: eixoY({ type: "value" }),
      series: quem.map((l, i) => ({ type: "line", name: nome(l.nome), data: tab.evolucao[l.nome], symbolSize: 6,
        lineStyle: { width: l.voce ? 3.2 : 1.8, color: cor(l, i) }, itemStyle: { color: cor(l, i) } })) };
  });

  let aberta = $state(inicial.aberta ?? null);
  const etapa = $derived(c?.etapas.find((e) => e.sessao === aberta));
  const nomesDe = (campo) => etapa.resultado.filter((r) => r[campo]).map((r) => r.nome);
  const naEtapa = (m) => mudar({ etapa: { sessao: aberta, ...m } });

  const tem = (campo, n) => { const i = c.etapas.indexOf(etapa), quem = c.iguais[n] || n; return Object.values(c.tabelas).some((x) => x.linhas.find((l) => l.nome === quem)?.etapas[i]?.[campo]); };

  let puxando = $state(0), alvo = $state(0);
  const numeros = $derived(c ? Array.from({ length: Math.max(feitas + 1, previstas) }, (_, i) => i + 1) : []);
  const trocar = (de, para) => { if (de && para && de !== para) mudar({ trocar: [de, para] }); };
  const solta = (n) => ({ ondragover: (e) => { if (puxando) { e.preventDefault(); alvo = n; } }, ondragleave: () => { if (alvo === n) alvo = 0; },
    ondrop: (e) => { if (!puxando) return; e.preventDefault(); trocar(puxando, n); puxando = alvo = 0; } });
  let pistas = $state([]);
  api("pistas").then((l) => (pistas = l)).catch(() => {});
  function mover(i, passo) {
    const ordem = etapa.resultado.map((r) => r.nome);
    [ordem[i], ordem[i + passo]] = [ordem[i + passo], ordem[i]];
    naEtapa({ ordem });
  }
  const marcar = (campo, n, sim) => naEtapa({ [campo]: sim ? [...nomesDe(campo), n] : nomesDe(campo).filter((x) => x !== n) });

  let um = $state(inicial.um ?? null), dois = $state(inicial.dois ?? null);
  const a = $derived(tab?.linhas.some((l) => l.nome === um) ? um : (tab?.linhas.find((l) => l.voce) || tab?.linhas[0])?.nome);
  const b = $derived.by(() => {
    if (!tab) return null;
    if (dois !== a && tab.linhas.some((l) => l.nome === dois)) return dois;
    const i = tab.linhas.findIndex((l) => l.nome === a);
    return (tab.linhas[i - 1] || tab.linhas[i + 1])?.nome;
  });
  const duelo = $derived(tab && a && b ? confronto(tab, a, b) : null);
  const cel = (e) => (!e ? "—" : e.dsq ? t("camp.dsq") : e.fora ? t("camp.ab") : F.pos(e.pos));

  let apagando = $state(false), de = $state(""), para = $state("");
  async function salvarRegras(d) { guardado = false; await mudar(d); guardado = !erro; }
  const todos = $derived(c ? [...new Set(c.etapas.flatMap((e) => e.resultado.map((x) => x.nome)))].sort((x, y) => nome(x).localeCompare(nome(y))) : []);
  async function apagar() { if ((await api("campeonato_apagar", id)).ok) ir("campeonatos"); else erro = true; }
  carregar();
</script>

{#snippet trocaram()}
      {#if parecidos.length}<div class="card parecidos" data-teste="camp-parecidos"><h2>{t(parecidos.length === 1 ? "camp.parecidos1" : "camp.parecidos", { n: parecidos.length })}</h2>
        <div class="muted dica" style="margin:0 0 10px">{t("camp.parecidos_dica")}</div>
        {#each parecidos as [x, y] (x)}<div class="par"><span>{x} = <b>{nome(y)}</b></span><span><button class="btn mini" onclick={() => juntar([[x, y]])} data-teste="camp-juntar-um">{t("camp.juntar")}</button><button class="btn mini fantasma" onclick={() => mudar({ diferentes: [...(c.diferentes || []), [x, y]] })} data-teste="camp-nao-e">{t("camp.parecidos_nao")}</button></span></div>{/each}
        {#if parecidos.length > 1}<button class="btn mini primario" onclick={() => juntar(parecidos)} data-teste="camp-juntar-todos">{t("camp.juntar_todos")}</button>{/if}</div>{/if}
{/snippet}

<div class="tela" data-teste="tela-campeonato">
  <div class="topo"><button class="btn" onclick={() => ir("campeonatos", { finalizados: fim })} data-teste="camp-lista">← {t(fim ? "camp.finalizados" : "camp.titulo")}</button>
    {#if c}<span class="acoes">
      {#if apagando}<span class="muted">{t("camp.apagar_certeza")}</span><button class="btn perigo" onclick={apagar} data-teste="camp-apagar-sim"><Icon nome="lixeira" tamanho={16} />{t("camp.apagar_sim")}</button><button class="btn" onclick={() => (apagando = false)}>{t("cmd.cancelar")}</button>
      {:else}<button class="btn" onclick={() => (aba = "regras")} data-teste="camp-editar"><Icon nome="lapis" tamanho={16} />{t("camp.editar")}</button><button class="btn" onclick={() => (apagando = true)} data-teste="camp-apagar"><Icon nome="lixeira" tamanho={16} />{t("camp.excluir")}</button>{/if}</span>{/if}</div>
  {#if sumiu}<div class="card vazio" style="margin-top:14px">{t("camp.sumiu")}</div>
  {:else if !c}<Esqueleto tipo="tabela" />
  {:else}
    <div class="capa" class:baixa={aba === "regras"} style:--cor={CORES[c.cor]}>
      <FundoFoto foto={c.foto} />
      {#if ultima && !c.foto}<svg viewBox="-6 -6 112 112" aria-hidden="true"><polyline points={ultima} /></svg>{/if}
      <div class="nome"><h1>{c.nome}</h1>
        <div>{previstas ? t(previstas === 1 ? "camp.x_de_1" : "camp.x_de_y", { n: rodadas.length, total: previstas }) : t(rodadas.length === 1 ? "camp.etapa1" : "camp.etapas", { n: rodadas.length })}{tab.em_jogo ? ` · ${t("camp.em_jogo", { n: pts(tab.em_jogo) })}` : ""}{ligas.some((l) => l.id === c.liga) ? ` · ${ligas.find((l) => l.id === c.liga).nome}` : ""}</div></div>
      {#if eu}<div class="q"><b>{F.pos(eu.pos)}</b><span>{frase}</span></div>{/if}
    </div>
    {#if documento}<div class="doc"><button class="btn" onclick={() => { documento = false; erro = false; }}>← {t("bv.voltar")}</button>{#if erro}<div class="erro" role="alert">{t("camp.erro")}</div>{/if}
      <MontarCampeonato camp={c} eu={c.apelido || c.eu} rascunho={montar} mexeu={(x) => (montar = x)} pronto={acrescentar} botao={t("camp.doc_por")} /></div>
    {:else}
    {#if aba !== "regras"}<div class="ets" class:varias style:--cor={CORES[c.cor]}>
      {#each rodadas as r, k (r.n)}
        {#each Array.from({ length: r.n - 1 - (rodadas[k - 1]?.n || 0) }, (_, i) => r.n - 1 - i).reverse() as n (n)}{@render vazia(n)}{/each}
        {@const e = c.etapas[r.quais[0]]}
        <div class="et cheia" role="group" aria-label={t("camp.etapa_n", { n: r.n })} title={rodadas.length > 1 ? t("camp.arraste") : null} draggable={rodadas.length > 1} class:alvo={alvo === r.n && puxando !== r.n} class:puxando={puxando === r.n} {...solta(r.n)}
          ondragstart={(ev) => { puxando = r.n; ev.dataTransfer.effectAllowed = "move"; ev.dataTransfer.setData("text/plain", String(r.n)); }} ondragend={() => (puxando = alvo = 0)} class:v={r.quais.some((i) => eu?.etapas[i]?.pos === 1 && !eu.etapas[i].dsq)} data-teste="rodada">
          <span class="qual">{t("camp.etapa_n", { n: r.n })}</span>
          <span class="d">{#if c.contornos[e.pista_id]}<Tracado pontos={c.contornos[e.pista_id]} tamanho={varias ? 72 : 58} grosso={5} carro={false} />{:else}<Icon nome="bandeira" tamanho={26} />{/if}</span>
          <span class="onde" title={e.nome}>{F.pista(e.nome)}</span>
          <div class="cors">{#each r.quais as i (i)}
            {@const x = c.etapas[i]}{@const m = eu?.etapas[i]}
            <button class:s={aba === "etapas" && aberta === x.sessao} onclick={() => abrirEtapa(x.sessao)} title="{x.nome} · {x.manual ? (x.data ? F.dia(x.data) : t("camp.man_titulo")) : F.data(x.data)}" data-teste="etapa">
              {#if r.quais.length > 1}<span class="muted">{t("camp.corrida_n", { n: c.rodadas[i][1] })}</span>{:else if varias}<span class="muted">{t("camp.corrida_unica")}</span>{/if}<b class:um={m?.pos === 1 && !m.dsq}>{m ? cel(m) : "—"}</b><span class="muted">{m ? `+${pts(m.pontos)}` : t("camp.faltou")}</span></button>
          {/each}</div></div>
      {/each}

      {#if !fim}<button class="et falta add" class:fino={acabou} class:vem={vem?.nome && !acabou} onclick={() => (adicionando = true)} data-teste="camp-adicionar">{#if vem?.nome && !acabou}<span class="qual">{t("camp.etapa_n", { n: nVem })}</span><span class="d">{#if c.contornos[vem.pista_id]}<Tracado pontos={c.contornos[vem.pista_id]} tamanho={varias ? 72 : 58} grosso={5} carro={false} />{:else}<Icon nome="bandeira" tamanho={26} />{/if}</span><span class="onde" title={vem.nome}>{F.pista(vem.nome)}</span>{/if}<span class="mais"><b>+</b>{t("camp.add_corrida")}</span></button>
      {#each etapasVazias(meia ? feitas - 1 : feitas, previstas) as n (n)}{@render vazia(n)}{/each}{/if}
    </div>{/if}
    <div class="barra-abas">
      <div class="seletor">{#each ABAS as x}<button class:ativo={aba === x} onclick={() => { if (x === "etapas" && aba === x) aberta = null; aba = x; }} data-teste="camp-aba-{x}">{t(x === "previsao" && acabou ? "camp.aba.como_foi" : `camp.aba.${x}`)}</button>{/each}</div>
      {#if chaves.length > 1}<select value={qual} onchange={(e) => (classe = e.target.value)} aria-label={t("tra.classe")}>{#each chaves as k}<option value={k}>{k}</option>{/each}</select>{/if}
    </div>
    {#if erro}<div class="erro">{t("camp.erro")}</div>{/if}

    {#if !c.etapas.length && aba !== "regras"}<div class="card vazio">{t("camp.sem_etapas")}</div>
    {:else if aba === "tabela"}
      {@render trocaram()}
      <div class="duas" style:--cor={CORES[c.cor]}>
        <div class="card"><h2>{t("camp.aba.tabela")}</h2><table>
          <thead><tr><th class="num">{t("camp.col.pos")}</th><th>{t("cor.piloto")}</th><th class="larga"></th><th class="num" title={t("camp.col.correu_dica")}>{t("camp.aba.etapas")}</th><th class="num">{t("camp.col.pontos")}</th><th class="num">{t("camp.col.atras")}</th><th class="num">{t("camp.col.vitorias")}</th><th class="num">{t("camp.col.podios")}</th></tr></thead>
          <tbody>{#each vistos as l (l.pos)}
            <tr class:voce={l.voce}><td class="num pp">{l.pos}</td><td class="quem">{nome(l.nome)}{#if equipeDe(l)}<small>{equipeDe(l)}</small>{/if}{#if l.faltou}<small class="presenca">{t(l.fora_final ? "camp.fora_final" : "camp.presenca_baixa", { n: l.presenca })}</small>{/if}</td>
              <td><div class="barra" class:fraca={!l.voce} style:width="{Math.max(1, (100 * l.pontos) / (tab.linhas[0].pontos || 1))}%"></div></td>
              <td class="num" class:muted={l.correu < rodadas.length} data-teste="tab-correu">{l.correu}/{rodadas.length}</td>
              <td class="num pp total">{pts(l.pontos)}</td><td class="num secondary">{l.atras ? `−${pts(l.atras)}` : "—"}</td><td class="num">{l.vitorias || "—"}</td><td class="num">{l.podios || "—"}</td></tr>
          {/each}</tbody></table>{@render mais()}</div>
        <div class="lado">
          {#if tab.linhas.length > 2}<div class="card"><h2>{t("camp.podio")}</h2><div class="podio">
            {#each [[1, 64, "#a9b3bf"], [0, 92, "#e0b030"], [2, 46, "#c98a55"]] as [k, h, fundo] (k)}<div><span class:forte={tab.linhas[k].voce}>{nome(tab.linhas[k].nome)}</span><u style:height="{h}px" style:background={fundo}>{tab.linhas[k].pos}</u></div>{/each}</div></div>{/if}
          {#if duelo}<div class="card"><h2>{t("camp.contra", { a: nome(a), b: nome(b) })}</h2><div class="fatos">
            {#each ["corrida", "largada", "vitorias"] as k}<div><span>{t(`camp.duelo.${k}`)}</span><b>{t("camp.x_a_y", { x: duelo[k][0], y: duelo[k][1] })}</b></div>{/each}</div>
            <button class="btn mini" style="margin-top:12px" onclick={() => (aba = "confronto")}>{t("camp.outro_piloto")}</button></div>{/if}
        </div>
      </div>
      {#if op}<div class="card" style="margin-top:14px"><h2>{t("camp.evolucao")}</h2><Chart option={op} height={300} />
        <div class="legenda">{#each noGrafico(tab.linhas) as l, i}<span><i style:background={cor(l, i)}></i>{nome(l.nome)}</span>{/each}{#if tab.descartes || tab.contam}<span class="muted">{t("camp.sem_descarte")}</span>{/if}</div></div>{/if}

    {:else if aba === "previsao"}<PrevisaoCampeonato camp={c} pronta={previsao} classe={qual} {tab} {nome} cor={CORES[c.cor]} />
    {:else if aba === "equipes"}<div style:--cor={CORES[c.cor]}><EquipesCampeonato camp={c} {tab} {nome} {mudar} /></div>
    {:else if aba === "etapas"}
      {#if etapa}
        {@const [n, vez, quantas] = c.rodadas[c.etapas.indexOf(etapa)]}
        <div class="card" data-teste="corrigir-etapa"><h2>{t("camp.corrigir_titulo", { nome: etapa.nome })}</h2>
          <div class="muted dica" style="margin:0 0 10px">{t("camp.corrigir_dica")}</div>
          <div class="campos"><label>{t("camp.nome_etapa")}<input type="text" value={etapa.nome} maxlength="60" onchange={(e) => naEtapa({ nome: e.target.value })} /></label>
            <label>{t("camp.peso_etapa")}<input type="text" class="curto" inputmode="decimal" value={etapa.peso} onchange={(e) => naEtapa({ peso: e.target.value })} /></label>
            {#if etapa.manual}<button class="btn" onclick={() => (aMao = etapa)} data-teste="man-editar"><Icon nome="lapis" tamanho={16} />{t("camp.man_editar")}</button>{:else}<button class="btn" onclick={() => ir("corrida", { id: etapa.sessao })}>{t("camp.relatorio")}</button>{/if}
            <button class="btn" onclick={async () => { await api("campeonato_corrida", id, etapa.sessao, false); aberta = null; carregar(); }}><Icon nome="lixeira" tamanho={16} />{t("camp.tirar")}</button>
            <button class="btn" onclick={() => (aberta = null)}>{t("camp.fechar")}</button></div>
          <div class="campos onde-fica"><label>{t("camp.fica_na")}<select value={n} onchange={(e) => naEtapa({ rodada: +e.target.value })} data-teste="etapa-numero">{#each numeros as x (x)}<option value={x}>{t("camp.etapa_n", { n: x })}</option>{/each}</select></label>
            {#if quantas > 1}<label>{t("camp.corrida")}<select value={vez} onchange={(e) => naEtapa({ vez: +e.target.value })} data-teste="etapa-vez">{#each Array.from({ length: quantas }, (_, i) => i + 1) as x (x)}<option value={x}>{x}</option>{/each}</select></label>{/if}
            {#if etapa.manual}<label>{t("camp.desenho")}<select value={etapa.pista_id || ""} onchange={(e) => naEtapa({ pista_id: e.target.value })} data-teste="etapa-desenho"><option value="">{t("camp.sem_desenho")}</option>{#each pistas as p (p.pista_id)}<option value={p.pista_id}>{F.pista(p.pista)}</option>{/each}</select></label>{/if}
            {#if quantas > 1}<label>{t("camp.trocar_inteira")}<select value="" onchange={(e) => { trocar(n, +e.target.value); e.target.value = ""; }} data-teste="etapa-trocar"><option value="">—</option>{#each numeros.filter((x) => x !== n) as x (x)}<option value={x}>{t("camp.etapa_n", { n: x })}</option>{/each}</select></label>{/if}</div>
          <div class="rola"><table><thead><tr><th class="num">{t("camp.col.pos")}</th><th></th><th>{t("cor.piloto")}</th><th class="num">{t("camp.man_pole")}</th><th class="num">{t("camp.man_volta")}</th>{#if c.regras.treino}<th class="num">{t("camp.man_treino")}</th>{/if}<th class="num">{t("camp.abandonou")}</th><th class="num">{t("camp.desclassificado")}</th><th class="num">{t("camp.ajuste")}</th></tr></thead>
            <tbody>{#each etapa.resultado as x, i (`${etapa.sessao}|${x.nome}`)}
              <tr class:voce={x.nome === c.chave_eu}><td class="num">{i + 1 + (chaves.length > 1 ? 0 : etapa.resultado.slice(0, i + 1).reduce((n, r) => n + (r.vagas || 0), 0))}</td>
                <td class="setas"><button class="btn mini" disabled={!i} aria-label={t("camp.sobe", { nome: nome(x.nome) })} onclick={() => mover(i, -1)}>▲</button><button class="btn mini" disabled={i === etapa.resultado.length - 1} aria-label={t("camp.desce", { nome: nome(x.nome) })} onclick={() => mover(i, 1)}>▼</button></td>
                <td>{nome(x.nome)}{#if chaves.length > 1}<span class="muted"> · {x.classe}</span>{/if}</td>
                {#each ["pole", "volta", ...(c.regras.treino ? ["treino"] : [])] as k (k)}<td class="num"><input type="checkbox" checked={tem(k, x.nome)} aria-label={t(`camp.man_${k}`)} onchange={async (e) => { const el = e.target; await naEtapa({ [k]: { nome: x.nome, sim: el.checked } }); el.checked = tem(k, x.nome); }} data-teste="etapa-{k}" /></td>{/each}
                <td class="num"><input type="checkbox" checked={x.fora} aria-label={t("camp.abandonou")} onchange={(e) => marcar("fora", x.nome, e.target.checked)} /></td>
                <td class="num"><input type="checkbox" checked={x.dsq} aria-label={t("camp.desclassificado")} onchange={(e) => marcar("dsq", x.nome, e.target.checked)} /></td>
                <td class="num"><input type="text" class="curto" inputmode="decimal" value={etapa.ajustes[x.nome] ?? ""} placeholder="0" aria-label={t("camp.ajuste")} onchange={(e) => naEtapa({ ajustes: { ...etapa.ajustes, [x.nome]: e.target.value } })} /></td></tr>
            {/each}</tbody></table></div>
        </div>
      {:else}
        <div class="card"><h2>{t("camp.por_etapa")}</h2><div class="muted dica" style="margin:0 0 10px">{t("camp.por_etapa_dica")}</div><div class="rola"><table class:densa={c.etapas.length > 12}>
          <thead>{#if varias}<tr class="de-cima"><th></th><th class="num">{t("camp.col.etapa")}</th>{#each rodadas as r (r.n)}<th class="abre" colspan={r.quais.length} title={c.etapas[r.quais[0]].nome}>{r.n}</th>{/each}<th></th></tr>{/if}
            <tr><th class="num">{t("camp.col.pos")}</th><th>{t("cor.piloto")}</th>{#each c.etapas as e, i (e.sessao)}<th class="num" class:abre={varias && c.rodadas[i][1] === 1}><button class="cab" title={e.data ? `${e.nome} · ${F.dia(e.data)}` : e.nome} onclick={() => abrirEtapa(e.sessao)}>{varias ? t("camp.c_n", { n: c.rodadas[i][1] }) : numeroDa(c.rodadas[i])}{e.peso !== 1 ? ` (${F.numero(e.peso)}×)` : ""}</button></th>{/each}<th class="num">{t("camp.col.pontos")}</th></tr></thead>
          <tbody>{#each vistos as l (l.pos)}
            <tr class:voce={l.voce}><td class="num">{l.pos}</td><td class="quem">{nome(l.nome)}</td>
              {#each l.etapas as e, i}<td class="num etapa" class:abre={varias && c.rodadas[i][1] === 1} class:descartada={e && l.descartadas.includes(i)} title={e ? `${cel(e)}${e.pole ? ` · ${t("camp.pole")}` : ""}${e.volta ? ` · ${t("camp.volta")}` : ""}${e.treino ? ` · ${t("camp.man_treino")}` : ""}` : t("camp.faltou")}>{e ? pts(e.pontos) : "—"}</td>{/each}<td class="num total">{pts(l.pontos)}</td></tr>
          {/each}</tbody></table></div>{@render mais()}
          {#if tab.descartes}<div class="muted dica">{t(tab.descartes === 1 ? "camp.descarte1" : "camp.descarte", { n: tab.descartes })} {t(c.regras.dsq_descarta ? "camp.descarte_dsq_sim" : "camp.descarte_dsq_nao")}</div>{:else if tab.contam}<div class="muted dica">{t("camp.contam_dica", { n: tab.contam })}</div>{/if}</div>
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
            <tbody>{#each duelo.etapas as [x, y], i}<tr><td class="num">{numeroDa(c.rodadas[i])}</td><td>{c.etapas[i].nome}</td>
              <td class="num" class:melhor={x && y && x.pos < y.pos}>{cel(x)}</td><td class="num" class:melhor={x && y && y.pos < x.pos}>{cel(y)}</td></tr>{/each}</tbody></table>
        {:else}<div class="vazio">{t("camp.sem_rival")}</div>{/if}
      </div>

    {/if}
    {#if abriuRegras}<div hidden={aba !== "regras"}>
      <FormCampeonato dados={c} rascunho={inicial.rascunho} mexeu={(x) => (rascunho = x)} {ligas} botao={t("camp.salvar")} salvar={salvarRegras} contornos={c.contornos}>{#snippet aviso()}{#if guardado}<span class="certo" role="status">{t("camp.guardado")}</span>{/if}{/snippet}</FormCampeonato>
      {#if c.classes.length > 1}<div class="card" style="margin-top:14px"><label class="marca"><input type="checkbox" checked={c.por_classe} onchange={(e) => mudar({ por_classe: e.target.checked })} />{t("camp.por_classe")}</label></div>{/if}
      {#if parecidos.length}<div style="margin-top:14px">{@render trocaram()}</div>{/if}
      {#if todos.length}<div class="card regras" style="margin-top:14px"><h2>{t("camp.iguais")}</h2><div class="muted dica" style="margin:0">{t("camp.iguais_dica")}</div>
        {#each Object.entries(c.iguais) as [x, y] (x)}<div class="campos">{nome(x)} = <b>{nome(y)}</b>
          <button class="btn mini" onclick={() => { const m = { ...c.iguais }; delete m[x]; mudar({ iguais: m }); }}>{t("camp.separar")}</button></div>{/each}
        <div class="campos"><select bind:value={de} aria-label={t("camp.iguais_de")}><option value="">{t("camp.iguais_de")}</option>{#each todos.filter((n) => n !== c.chave_eu) as n}<option value={n}>{nome(n)}</option>{/each}</select>
          <span>=</span><select bind:value={para} aria-label={t("camp.iguais_para")}><option value="">{t("camp.iguais_para")}</option>{#each todos.filter((n) => n !== de) as n}<option value={n}>{nome(n)}</option>{/each}</select>
          <button class="btn" disabled={!de || !para || de === para} onclick={() => { mudar({ iguais: { ...c.iguais, [de]: para } }); de = para = ""; }}>{t("camp.juntar")}</button></div></div>
      <div class="card regras" style="margin-top:14px" data-teste="camp-convidados"><h2>{t("camp.convidados")}</h2><div class="muted dica" style="margin:0">{t("camp.convidados_dica")}</div>
        {#each c.convidados || [] as x (x)}<div class="campos">{nome(x)} <button class="btn mini" onclick={() => mudar({ convidados: c.convidados.filter((n) => n !== x) })} aria-label={`${t("camp.nao_convidado")}: ${nome(x)}`}>{t("camp.nao_convidado")}</button></div>{/each}
        <div class="campos"><select value="" aria-label={t("camp.convidado_novo")} onchange={(e) => { const n = e.target.value; e.target.value = ""; if (n) mudar({ convidados: [...(c.convidados || []), n] }); }} data-teste="camp-convidado-novo"><option value="">{t("camp.convidado_novo")}</option>{#each todos.filter((n) => n !== c.chave_eu && !(c.convidados || []).includes(n)) as n}<option value={n}>{nome(n)}</option>{/each}</select></div></div>{/if}
    </div>{/if}
    {/if}
  {/if}
</div>
{#if adicionando}<AdicionarCorridas camp={c} metade={meia} fechar={() => { adicionando = false; carregar(); }} manual={() => { adicionando = false; aMao = {}; }} documento={() => { adicionando = false; documento = true; }} />{/if}
{#if aMao}<EtapaManual camp={c} etapa={aMao.sessao ? $state.snapshot(aMao) : null} fechar={(mudou) => { aMao = null; if (mudou) carregar(); }} />{/if}
{#snippet vazia(n)}<div class="et falta" role="group" class:alvo={alvo === n} {...solta(n)} data-teste="etapa-vazia">{t("camp.etapa_n", { n })}{#if c.regras.calendario?.[n - 1]?.nome}{@const x = c.regras.calendario[n - 1]}{#if c.contornos[x.pista_id]}<span class="tr"><Tracado pontos={c.contornos[x.pista_id]} tamanho={varias ? 66 : 54} grosso={5} carro={false} /></span>{/if}<small>{F.pista(x.nome)}</small>{/if}</div>{/snippet}
{#snippet mais()}{#if tab.linhas.length > LISTA + 1}<button class="btn mini" style="margin-top:8px" onclick={() => (todosNaTabela = !todosNaTabela)}>{todosNaTabela ? `${t("comum.menos")} ▲` : `${t("comum.mais", { n: tab.linhas.length - LISTA })} ▼`}</button>{/if}{/snippet}

<style>
  .topo { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; } .acoes { display: flex; align-items: center; gap: 10px; }
  .capa { position: relative; overflow: hidden; border-radius: 18px; background: var(--cor); color: #fff; padding: 26px 30px; min-height: 150px; box-sizing: border-box; display: flex; justify-content: space-between; align-items: flex-end; gap: 20px; margin: 14px 0 16px; }
  .capa.baixa { min-height: 0; padding: 14px 24px; align-items: center; margin-bottom: 12px; } .baixa h1 { font-size: 22px; margin-bottom: 2px; } .baixa .q { display: none; }
  .capa svg { position: absolute; right: 220px; top: -40px; width: 260px; height: 240px; opacity: 0.2; }
  .capa polyline { fill: none; stroke: #fff; stroke-width: 2.4; stroke-linejoin: round; }
  .capa .nome { position: relative; min-width: 0; } .capa h1 { font-size: 32px; margin: 0 0 6px; color: #fff; overflow-wrap: anywhere; }
  .q { position: relative; text-align: right; flex: none; } .q b { font-family: var(--num); font-size: 62px; line-height: 1; display: block; }
  .ets { display: grid; grid-template-columns: repeat(auto-fill, minmax(116px, 1fr)); gap: 10px; margin-bottom: 16px; }
  .et { border: 1px solid var(--border); border-top-width: 3px; border-radius: 13px; background: var(--surface-1); padding: 10px 8px 11px; text-align: center; font: inherit; font-size: 12.5px; color: inherit; min-width: 0; box-sizing: border-box; min-height: 142px; }
  button.et { cursor: pointer; } button.et:hover { border-color: var(--cor); }
  .ets.varias { grid-template-columns: repeat(auto-fill, minmax(176px, 1fr)); } .varias .d { height: 74px; }
  .et.fino { grid-column: 1 / -1; min-height: 0; padding: 7px; display: flex; justify-content: center; align-items: center; gap: 8px; } .fino b { font-size: 19px; }
  .cheia { display: flex; flex-direction: column; padding: 8px 0 0; overflow: hidden; }
  .qual { font-size: 11px; font-weight: 700; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-secondary); } .cheia .onde { padding: 0 8px 8px; }
  .cors { display: flex; margin-top: auto; border-top: 1px solid var(--border); }
  .cors button { flex: 1; min-width: 0; border: 0; background: none; color: inherit; font: inherit; padding: 7px 4px 9px; cursor: pointer; } .cors button + button { border-left: 1px solid var(--border); }
  .cors button:hover, .cors .s { background: var(--surface-2); } .cors span { display: block; } .cors .um { color: #d9a514; }
  .abre { border-left: 1px solid var(--border); } .de-cima th { text-align: center; padding-bottom: 2px; }
  .d { display: grid; place-items: center; height: 60px; } .d :global(svg) { color: var(--text-muted); }
  .onde { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .et b { display: block; font-family: var(--num); font-size: 21px; line-height: 1.2; }
  .et.v { border-top-color: #d9a514; }
  .falta { border: 1px dashed var(--border-strong); background: transparent; color: var(--text-muted); display: grid; place-content: center; }
  .et small { display: block; } .quem small { display: block; font-size: 12px; font-weight: 400; color: var(--text-muted); } .quem .presenca { color: var(--serious-text, var(--text-secondary)); } .doc { display: grid; gap: 12px; justify-items: start; } .doc > :global(.monta) { width: 100%; }
  .tr { display: grid; place-items: center; margin: 5px 0 3px; } .tr :global(svg) { opacity: 0.75; }
  .add { border-color: var(--cor); color: var(--text-primary); } .add b { color: var(--cor); font-size: 30px; }

  .add.vem { display: flex; flex-direction: column; padding: 8px 0 0; overflow: hidden; } .vem .onde { padding: 0 8px 8px; font-weight: 600; }
  .vem .d :global(svg) { color: var(--text-secondary); } .vem .mais { display: flex; justify-content: center; align-items: center; gap: 6px; margin-top: auto; padding: 9px 4px 10px; border-top: 1px dashed var(--border-strong); } .vem .mais b { font-size: 20px; line-height: 1; }
  .vem:hover .mais { background: var(--surface-2); } .fino .mais { display: contents; }
  .barra-abas { display: flex; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
  .duas { display: grid; grid-template-columns: minmax(0, 1fr) 320px; gap: 16px; align-items: start; }
  .lado { display: grid; gap: 14px; }
  .larga { width: 28%; } .barra { height: 8px; border-radius: 4px; background: var(--cor); } .fraca { opacity: 0.45; }
  .pp { font-family: var(--num); font-size: 17px; font-weight: 700; }
  .podio { display: grid; grid-template-columns: 1fr 1fr 1fr; gap: 8px; align-items: end; font-size: 13px; text-align: center; }
  .podio div { min-width: 0; } .podio span { display: block; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } .forte { font-weight: 700; }
  .podio u { display: grid; place-items: center; margin-top: 7px; border-radius: 9px 9px 0 0; text-decoration: none; color: #14161a; font-family: var(--num); font-size: 26px; font-weight: 700; }
  .fatos { display: grid; gap: 10px; font-size: 14px; } .fatos div { display: flex; justify-content: space-between; } .fatos span { color: var(--text-secondary); } .fatos span::first-letter { text-transform: uppercase; } .fatos span { display: block; }
  .cab { border: 0; background: none; color: inherit; font: inherit; cursor: pointer; text-decoration: underline; text-underline-offset: 3px; }
  .onde-fica { margin: 4px 0 14px; } .et[draggable="true"] { cursor: grab; } .et.puxando { opacity: 0.45; } .et.alvo { border: 2px dashed var(--cor); background: var(--surface-2); }
  .parecidos { margin-bottom: 14px; } .par { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 7px 0; border-top: 1px solid var(--border); } .par span:last-child { display: flex; gap: 6px; flex: none; } .parecidos > .primario { margin-top: 10px; }
  .certo { color: var(--good-text); font-weight: 600; }
  @media (max-width: 1080px) { .duas { grid-template-columns: 1fr; } }
  .seletor { display: flex; gap: 4px; background: var(--surface-2); border-radius: 10px; padding: 4px; }
  .seletor button { border: 0; background: none; border-radius: 7px; padding: 6px 13px; cursor: pointer; color: var(--text-secondary); font-weight: 600; }
  .seletor .ativo { background: var(--surface-1); color: var(--text-primary); box-shadow: var(--shadow); }
  .rola { overflow-x: auto; }
  td, th { padding: 8px 9px; } .densa td, .densa th { padding: 8px 3px; }
  tr.voce td { background: color-mix(in srgb, var(--brand) 10%, transparent); font-weight: 600; }
  .quem { white-space: nowrap; }
  .total { font-weight: 700; font-size: 15px; }
  .etapa { color: var(--text-secondary); }
  .descartada { text-decoration: line-through; color: var(--text-muted); opacity: 0.7; }
  .dica { font-size: 12.5px; margin-top: 10px; }
  .erro { color: var(--critical-text); margin: 4px 0; }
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
  .marca { display: flex; gap: 8px; align-items: center; cursor: pointer; }
</style>
