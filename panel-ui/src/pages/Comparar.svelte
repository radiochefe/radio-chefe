<script>
  import { api, comparacao, comparar } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import Chart from "../lib/Chart.svelte";
  import CampoBusca from "../lib/CampoBusca.svelte";
  import { C, eixoX, eixoY, tooltip, grade, legenda, fonte } from "../lib/theme.js";
  import { t, lingua } from "../lib/i18n.svelte.js";
  import { tempoAcumulado, limitesSetores } from "../lib/calculos.js";
  import { gruposDeCurvas, numeros, nomeCurva, lugar, pontosDaVolta, deVoltaAntiga, pontoEm, naCurva } from "../lib/curvas.js";

  import MiniMapa from "../lib/MiniMapa.svelte";
  import MapaMaisRapida from "../lib/MapaMaisRapida.svelte";
  import AderenciaG from "../lib/AderenciaG.svelte";
  import { miniSetores, miniSetoresDosRelogios } from "../lib/maisrapida.js";
  import { temposDasVoltas, trechosDaVolta, diferencas, escala, relogio } from "../lib/porcurva.js";

  let { ir, inicial = {}, guardar = () => {} } = $props();
  let dados = $state([]);
  let pistas = $state([]);
  let pistaEscolhida = $state(inicial.pistaEscolhida ?? "");
  let carros = $state([]);
  let carroEscolhido = $state(inicial.carroEscolhido ?? "");
  let sugestoes = $state([]);

  let escolhendo = $state(!comparacao.voltas.length);
  $effect(() => {
    if (comparacao.voltas.length) return;
    escolhendo = true;
    dados = [];
    pistaEscolhida = carroEscolhido = "";
  });
  function escolher(v) {
    comparar(v.sessao, v.n);
    if (comparacao.voltas.length > 1) escolhendo = false;
  }

  let todosCarros = $state([]);
  api("filtros").then((o) => { pistas = o.pistas; todosCarros = o.carros.map((c) => c.carro); });

  let pistasDoCarro = $state(null);
  $effect(() => {
    const carro = carroEscolhido;
    pistasDoCarro = null;
    if (carro) api("corridas", { carro }).then((l) => {
      if (carro === carroEscolhido) pistasDoCarro = new Set(l.map((s) => s.pista_id));
    });
  });
  const pistasVisiveis = $derived(pistasDoCarro ? pistas.filter((p) => pistasDoCarro.has(p.pista_id) || p.pista_id === pistaEscolhida) : pistas);
  const opcoesCarro = $derived(pistaEscolhida ? carros.map((c) => ({ carro: c.carro, melhor: c.melhor })) : todosCarros.map((carro) => ({ carro })));

  let pedido = 0;
  $effect(() => {
    const n = ++pedido;
    const v = comparacao.voltas.map((x) => [...x]);
    api("comparar", v).then((r) => { if (n === pedido) dados = r; });
  });

  $effect(() => {
    if (!pistaEscolhida && dados.length && pistas.length) pistaEscolhida = pistasDe(dados)[0] || "";
  });

  $effect(() => {
    const pista = pistaEscolhida;
    carros = [];
    if (pista) api("carros_para_comparar", pista).then((l) => {
      if (pista !== pistaEscolhida) return;
      carros = l;
      if (carroEscolhido && !l.some((c) => c.carro === carroEscolhido)) carroEscolhido = "";
    });
  });

  $effect(() => {
    const [pista, carro] = [pistaEscolhida, carroEscolhido];
    if (pista) api("melhores_voltas", pista, carro || null, 12).then((l) => {
      if (pista === pistaEscolhida && carro === carroEscolhido) sugestoes = l;
    });
  });

  function pistasDe(r) {
    return [...new Set(r.map((x) => pistas.find((p) => p.pista_id === x.pista_id)?.pista_id).filter(Boolean))];
  }

  let sessoesRivais = $state([]), sessaoRival = $state("");
  $effect(() => {
    const pista = pistaEscolhida;
    sessoesRivais = [];
    if (pista) api("rivais_para_comparar", pista).then((l) => {
      if (pista !== pistaEscolhida) return;
      sessoesRivais = l || [];
      sessaoRival = (sessoesRivais.find((s) => comparacao.voltas.some((v) => v[0] === s.sessao)) || sessoesRivais[0])?.sessao ?? "";
    });
  });
  const rivais = $derived(sessoesRivais.find((s) => s.sessao === sessaoRival)?.rivais ?? []);
  const quem = (x) => x.rival || t("cor.volta_n", { n: x.n });
  const naFrase = (x) => x.rival || t("cmp.a_volta_n", { n: x.n });
  const nome = (x) => `${quem(x)} · ${F.tempo(x.tempo)} · ${F.carroCurto(x.carro)} · ${F.dia(x.inicio)}`;
  const cor = (i) => C.duelo[i];
  const esc = (x) => String(x).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);

  const iBase = $derived(Math.max(0, dados.findIndex((x) => !x.rival)));
  const limitesSetor = $derived(dados.length ? limitesSetores(tempoAcumulado(dados[iBase].tracado), dados[iBase].setores) : null);
  const minhas = $derived(dados.map((x, i) => ({ x, i })).filter(({ x }) => !x.rival));
  const temRival = $derived(minhas.length < dados.length);

  const ingles = $derived(lingua.atual !== "pt-BR");
  const grupos = $derived(gruposDeCurvas(dados[0]?.curvas));
  const voltas = $derived(dados.map((x) => pontosDaVolta(x.tracado)));

  const fimDaVolta = $derived(Math.max(0, ...voltas.map((v) => v[v.length - 1]?.m || 0)));
  const maisRapida = $derived(voltas.length < 2 ? { setores: [], metros: [] }
    : temRival && dados.every((x) => x.tempo > 0) ? miniSetoresDosRelogios(temposDasVoltas(dados, fimDaVolta), fimDaVolta) : miniSetores(voltas));
  let janela = $state(inicial.janela ?? null);
  let escolhida = $state(inicial.escolhida ?? null);
  let largura = $state(1000);
  const pistaAtual = $derived(dados[0]?.pista_id);
  $effect(() => {
    pistaAtual;
    janela = null;
    escolhida = null;
  });
  const trecho = $derived(janela || [0, fimDaVolta]);

  function verCurva(i) {
    escolhida = i;
    janela = i == null ? null : [Math.max(0, grupos[i].inicio - 250), Math.min(fimDaVolta, grupos[i].fim + 150)];
  }
  function zoomDoMouse([de, ate]) {
    janela = ate - de >= fimDaVolta - 1 ? null : [de, ate];

    if (escolhida != null && (grupos[escolhida].fim < de || grupos[escolhida].inicio > ate)) escolhida = null;
  }

  const faixas = $derived.by(() => {
    const px = Math.max(largura - 110, 200) / Math.max(trecho[1] - trecho[0], 1);
    let ocupado = -Infinity;
    return grupos.map((g, i) => {
      const nome = nomeCurva(g, ingles);
      const de = Math.max(g.inicio, trecho[0]), ate = Math.min(g.fim, trecho[1]);
      const cabe = (ate - de) * px > nome.length * 6.4;
      const texto = cabe ? nome : numeros(g);
      const meio = ((de + ate) / 2) * px, metade = texto.length * 3.4 + 2;
      const mostra = ate > de && meio - metade > ocupado;
      if (mostra) ocupado = meio + metade;
      return [{ xAxis: g.inicio, name: texto, label: { show: mostra },
        itemStyle: { color: C.text, opacity: i === escolhida ? 0.11 : 0.05 } },
      { xAxis: i + 1 < grupos.length ? Math.max(g.inicio, Math.min(g.fim, grupos[i + 1].inicio)) : g.fim }];
    });
  });

  const marcaCurvas = () => ({ silent: true, data: faixas,
    label: { show: true, position: "top", color: C.text2, fontSize: 11, formatter: "{b}" } });

  const dadosMarcasSetor = $derived(limitesSetor
    ? [limitesSetor[0][1], limitesSetor[1][1]].map((xAxis, i) => ({ xAxis, label: { formatter: `S${i + 2}` } }))
    : []);
  const marcaSetores = $derived({ symbol: "none", silent: true, data: dadosMarcasSetor,
    lineStyle: { type: "dashed", color: C.text, width: 2, opacity: 0.8 },
    label: { color: C.text, fontSize: 13, fontWeight: 700, position: "insideStartTop", rotate: 0, distance: [4, 6] } });

  const zoom = (extra = {}) => [{ type: "inside", startValue: trecho[0], endValue: trecho[1], minValueSpan: 60,
    filterMode: "none", ...extra }];
  const eixoMetros = (extra = {}) => eixoX({ type: "value", min: 0, max: fimDaVolta, name: t("cmp.metros"),
    nameLocation: "middle", nameGap: 26, axisLabel: { color: C.muted, showMinLabel: false, showMaxLabel: false,
      formatter: (v) => `${Math.round(v)}` }, ...extra });

  function onde(m) {
    const l = lugar(grupos, m);
    const nome = l && `${numeros(l.curva)} · ${nomeCurva(l.curva, ingles)}`;
    return `<b>${l ? esc(l.dentro ? nome : t("cmp.rumo", { nome })) : ""}</b> <span style="color:${C.muted}">${Math.round(m)} m</span>`;
  }
  const bolinha = (c) => `<span style="display:inline-block;width:10px;height:4px;border-radius:2px;background:${c};margin-right:6px;vertical-align:middle"></span>`;
  const pct = (x) => `${Math.round(x * 100)}%`;

  function noPonto(ps) {
    const m = ps[0].axisValue;
    const linhas = dados.map((x, i) => {
      const p = pontoEm(voltas[i], m);
      return p ? `<tr><td style="padding-right:12px">${bolinha(cor(i))}${x.rival ? `${esc(x.rival)} ` : ""}${esc(F.tempo(x.tempo))}</td>`
        + `<td style="text-align:right;padding-right:12px">${Math.round(p.v)} km/h</td>`
        + (x.rival ? `<td colspan="3" style="color:${C.muted}">${esc(t("cmp.rival_aprox"))}</td></tr>` : `<td style="padding-right:12px">${esc(t("mp.marcha", { n: p.g }))}</td>`
        + `<td style="text-align:right;color:${C.good};padding-right:12px">${esc(t("cmp.acelerador"))} <b>${pct(p.a)}</b></td>`
        + `<td style="text-align:right;color:${C.freio}">${esc(t("cmp.freio"))} <b>${pct(p.f)}</b></td></tr>`) : "";
    }).join("");
    return `${onde(m)}<table style="width:auto;margin-top:4px;font-size:12.5px;border-spacing:0">${linhas}</table>`;
  }

  const LINHA = 20;
  const legendaVoltas = () => legenda({ orient: "vertical", left: 46, itemGap: 6, textStyle: { color: C.text2, lineHeight: 14, ...fonte } });
  const topo = (n) => n * LINHA + 44;

  const opVel = $derived(dados.length ? {
    animation: false, grid: grade({ top: topo(dados.length) }), legend: legendaVoltas(), tooltip: tooltip({ trigger: "axis", formatter: noPonto }),
    xAxis: eixoMetros(), yAxis: eixoY({ type: "value", name: "km/h", nameGap: 24 }), dataZoom: zoom(),
    series: dados.map((x, i) => ({
      name: nome(x), type: "line", showSymbol: false, lineStyle: { width: 2, color: cor(i) }, itemStyle: { color: cor(i) },
      data: voltas[i].map((p) => [p.m, p.v]), ...(i ? {} : { markArea: marcaCurvas(), markLine: marcaSetores }),
    })),
  } : null);

  const FAIXA = $derived(minhas.length > 1 ? 130 : 230);
  const VAO = 52;
  const alturaPedais = $derived(minhas.length * (FAIXA + VAO) + 46);

  let ordemPedais = $state(inicial.ordemPedais ?? "comparacao");
  const ordem = $derived.by(() => {
    const idx = minhas.map(({ i }) => i);
    if (ordemPedais === "comparacao") return idx;
    const s = ordemPedais === "rapida" ? 1 : -1;
    const tem = (i) => dados[i].tempo > 0;
    return idx.sort((a, b) => (tem(b) - tem(a)) || s * (dados[a].tempo - dados[b].tempo) || a - b);
  });
  const opPedais = $derived.by(() => {
    if (!minhas.length) return null;
    const todos = minhas.map((_, k) => k);
    const ultimo = minhas.length - 1;
    const pedal = (k, campo, nomeP, c, extra = {}) => ({
      name: nomeP, type: "line", showSymbol: false, xAxisIndex: k, yAxisIndex: k, lineStyle: { width: 2.2, color: c },
      itemStyle: { color: c }, areaStyle: { color: c, opacity: 0.1 },
      data: voltas[ordem[k]].map((p) => [p.m, p[campo] * 100]), ...extra });
    return {
      animation: false, tooltip: tooltip({ trigger: "axis", formatter: noPonto }),
      legend: legenda({ data: [t("cmp.acelerador"), t("cmp.freio")], selectedMode: false, right: 18 }),
      axisPointer: { link: [{ xAxisIndex: "all" }] },
      title: todos.map((k) => ({ text: nome(dados[ordem[k]]), left: 46, top: 2 + k * (FAIXA + VAO),
        textStyle: { color: minhas.length > 1 ? cor(ordem[k]) : C.text2, fontSize: 12, fontWeight: 600, ...fonte } })),
      grid: todos.map((i) => grade({ top: VAO - 4 + i * (FAIXA + VAO), height: FAIXA, bottom: undefined })),
      xAxis: todos.map((i) => eixoMetros({ gridIndex: i, ...(i === ultimo ? {} : { name: "", axisLabel: { show: false } }) })),
      yAxis: todos.map((i) => eixoY({ type: "value", gridIndex: i, min: 0, max: 100, interval: 50,
        axisLabel: { color: C.muted, formatter: "{value}%" } })),
      dataZoom: zoom({ xAxisIndex: todos }),
      series: todos.flatMap((i) => [pedal(i, "a", t("cmp.acelerador"), C.good, { markArea: marcaCurvas() }),
        pedal(i, "f", t("cmp.freio"), C.freio)]),
    };
  });

  const comTempo = $derived(dados.length && dados[0].tempo > 0
    ? dados.map((x, i) => ({ x, i })).filter(({ x }) => x.tempo > 0 && x.pista_id === dados[0].pista_id) : []);
  const trechos = $derived(grupos.length && comTempo.length > 1 ? trechosDaVolta(grupos, voltas[iBase], fimDaVolta) : []);
  const tempos = $derived(trechos.length ? temposDasVoltas(comTempo.map(({ x }) => x), fimDaVolta) : []);

  const chave = (x) => `${x.sessao}:${x.n}`;
  let ladoA = $state(inicial.ladoA ?? null), ladoB = $state(inicial.ladoB ?? null);
  $effect(() => guardar({ pistaEscolhida, carroEscolhido, janela: janela && [...janela], escolhida, ordemPedais, ladoA, ladoB }));
  const iA = $derived(Math.max(0, comTempo.findIndex(({ x }) => chave(x) === ladoA)));
  const iB = $derived.by(() => {
    const k = comTempo.findIndex(({ x }) => chave(x) === ladoB);
    return k >= 0 && k !== iA ? k : comTempo.findIndex((_, j) => j !== iA);
  });
  const banco = $derived(comTempo.filter((_, j) => j !== iA && j !== iB));
  function colocar(lado, k) {
    const [a, b] = [chave(comTempo[iA].x), chave(comTempo[iB].x)];
    if (lado === "A") { if (k === b) [ladoA, ladoB] = [b, a]; else [ladoA, ladoB] = [k, b]; }
    else if (k === a) [ladoA, ladoB] = [b, a]; else [ladoA, ladoB] = [a, k];
  }
  const inverter = () => colocar("A", chave(comTempo[iB].x));
  let arrastando = $state(null), sobre = $state(null);
  function soltar(lado, e) {
    e.preventDefault();
    const k = e.dataTransfer?.getData("text/plain") || arrastando;
    if (k) colocar(lado, k);
    arrastando = sobre = null;
  }
  const nomeTrecho = (x) => (x.curva == null ? t("cmp.reta_inicial") : nomeCurva(grupos[x.curva], ingles));
  const barras = $derived.by(() => {
    if (!tempos.length) return null;
    const x = comTempo[iB].x, ref = comTempo[iA].x;
    const valores = diferencas(tempos[iA], tempos[iB], trechos);
    const total = x.tempo - ref.tempo;
    const max = escala(valores, total);
    const cabe = (v) => Math.min(Math.abs(v), max);
    const lado = (sinal) => Math.max(max * 0.12, ...[...valores, total].filter((v) => v * sinal > 0).map(cabe));
    const [esq, dir] = [lado(-1), lado(1)];
    const zero = (esq / (esq + dir)) * 100;
    const linha = (nome, v, casas) => {
      const w = (cabe(v) / (esq + dir)) * 100;
      return { nome, v, w, de: v < 0 ? zero - w : zero, cortada: Math.abs(v) > max * 1.001,
        texto: `${v < 0 ? "−" : "+"}${Math.abs(v).toFixed(casas)} s` };
    };
    const linhas = trechos.map((tr, i) => ({ ...linha(nomeTrecho(tr), valores[i], 2), m0: tr.de, m1: tr.ate, i }));
    const pior = linhas.reduce((a, b) => (b.v > a.v ? b : a)), melhor = linhas.reduce((a, b) => (b.v < a.v ? b : a));
    const frases = [];
    if (pior.v >= 0.005) frases.push(t("cmp.mais_perdeu", { curva: pior.nome, s: pior.texto }));
    if (melhor.v <= -0.005) frases.push(t("cmp.mais_ganhou", { curva: melhor.nome, s: melhor.texto }));
    const aprox = !relogio(x, fimDaVolta) || !relogio(ref, fimDaVolta);
    return { linhas, zero, pior, aprox, total: linha(t("cmp.total"), total, 3), resumo: frases.join(" ") };
  });

  const analise = $derived(escolhida == null ? [] : dados.map((x, i) => ({ x, r: naCurva(voltas[i], grupos, escolhida) })));
  const temAntiga = $derived(dados.some((x) => deVoltaAntiga(x.tracado)));
  const freada = (m) => (m == null ? t("cmp.nao_freou") : m >= 0 ? t("cmp.antes", { m: Math.round(m) }) : t("cmp.dentro", { m: Math.round(-m) }));

  let mapaSobre = $state(null), mapaFixo = $state(null);
  const mapaVisto = $derived(mapaSobre ?? mapaFixo);

  const tracadoMapa = $derived(dados.length ? dados.map((x) => x.tracado)
    .reduce((a, b) => ((b.d?.[0] ?? 99) < (a.d?.[0] ?? 99) || ((b.d?.[0] ?? 99) === (a.d?.[0] ?? 99) && (b.d?.length || 0) > (a.d?.length || 0)) ? b : a)) : null);

  function tirar(i) {
    const { sessao, n } = dados[i];
    comparacao.voltas = comparacao.voltas.filter((v) => v[0] !== sessao || v[1] !== n);
  }
</script>
<div class="tela">

<div class="cabeca"><div><h1>{t("menu.comparar")}</h1><div class="sub">{t("cmp.sub")}</div></div>
  <button class="btn" onclick={() => ir("compararcorridas")} data-teste="ir-corridas">{t("cc.titulo")}</button></div>

<div class="card">
  <h2>{t("cmp.na_comparacao")}</h2>
  {#if !comparacao.voltas.length}
    <div class="muted">{t("cmp.vazio")}</div>
  {/if}
  <div class="chips">
    {#each dados as x, i}
      <span class="chip"><span class="bolinha" style="background:{cor(i)}"></span>{nome(x)}
        <button aria-label={t("cmp.tirar")} onclick={() => tirar(i)}>✕</button></span>
    {/each}
  </div>
  {#if comparacao.voltas.length}
    <div class="acoes">
      {#if escolhendo || comparacao.voltas.length < 4}
        <button class="btn escolher" aria-expanded={escolhendo} onclick={() => (escolhendo = !escolhendo)}>{escolhendo ? t("cmp.fechar_lista") : t("cmp.adicionar")}</button>
      {/if}
      <button class="btn" onclick={() => (comparacao.voltas = [])}>{t("hist.limpar")}</button>
    </div>
  {/if}
  {#if escolhendo}
  <div class="filtros" style="margin-top: 12px; margin-bottom: 0">
    <select bind:value={pistaEscolhida} aria-label={t("tab.pista")}>
      <option value="">{t("cmp.escolha_pista")}</option>
      {#each pistasVisiveis as p}<option value={p.pista_id}>{F.pista(p.pista)}</option>{/each}
    </select>

    <CampoBusca opcoes={pistasVisiveis.map((p) => ({ texto: F.pista(p.pista), valor: p.pista_id }))} campo="comparar_pista"
                placeholder={t("cmp.procurar_pista")} largura="220px" limparAoEscolher
                aoEscolher={(o) => { if (o.valor) pistaEscolhida = o.valor; }} />

    <select class="carro" bind:value={carroEscolhido} aria-label={t("tab.carro")}>
      <option value="">{t("hist.todos_carros")}</option>
      {#each opcoesCarro as c}<option value={c.carro}>{c.carro}{c.melhor ? ` · ${F.tempo(c.melhor)}` : ""}</option>{/each}
    </select>
  </div>
  {#if pistaEscolhida && sugestoes.length}
    <table style="margin-top: 10px">
      <thead><tr><th class="num">{t("cmp.melhores")}</th><th>{t("tab.carro")}</th><th>{t("cmp.sessao")}</th><th>{t("tab.quando")}</th><th></th></tr></thead>
      <tbody>
        {#each sugestoes as v}
          <tr><td class="num"><strong>{F.tempo(v.tempo)}</strong> <span class="muted">{t("cor.volta_min", { n: v.n })}</span></td>
            <td>{v.carro}</td><td>{F.tipo(v.tipo)}</td><td class="muted">{F.data(v.inicio)}</td>
            <td><button class="btn mini" disabled={comparacao.voltas.some((c) => c[0] === v.sessao && c[1] === v.n)}
              onclick={() => escolher(v)}>{t("cmp.comparar")}</button></td></tr>
        {/each}
      </tbody>
    </table>
  {:else if pistaEscolhida}
    <div class="muted" style="margin-top: 10px">{t("cmp.nenhuma")}</div>
  {/if}
  {#if rivais.length}
    <div class="rivais" data-teste="rivais">
      <div class="titulo-ordem"><h3>{t("cmp.rivais")}</h3>
        <select bind:value={sessaoRival} aria-label={t("cmp.rivais_sessao")}>
          {#each sessoesRivais as s (s.sessao)}<option value={s.sessao}>{F.tipo(s.tipo)} · {F.data(s.inicio)}</option>{/each}
        </select></div>
      <div class="lista-rivais">
        {#each rivais as p, i (p.nome + i)}
          <button class="btn" disabled={comparacao.voltas.some((c) => c[0] === sessaoRival && c[1] === `r:${p.nome}`)}
            onclick={() => escolher({ sessao: sessaoRival, n: `r:${p.nome}` })} title={p.carro}>
            <span class="quem">{p.nome}</span><span class="num">{F.tempo(p.tempo)}</span></button>
        {/each}
      </div>
    </div>
  {/if}
  {/if}
</div>

{#if maisRapida.setores.length && tracadoMapa}
  <div class="card" style="margin-top: 14px" data-teste="mapa-mais-rapida"><h2>{t("cmp.mapa.titulo")} <span class="nota-mapa">{t(temRival ? "cmp.mapa.sub_rival" : "cmp.mapa.sub")}</span></h2>
    <MapaMaisRapida tracado={tracadoMapa} setores={maisRapida.setores} metros={maisRapida.metros}
      cores={dados.map((_, i) => cor(i))} nomes={dados.map(nome)} />
  </div>
{/if}

{#if opVel}
  {#if grupos.length}
    <div class="card" style="margin-top: 14px"><h2>{t("cmp.curvas")}</h2>
      <div class="curvas" role="group" aria-label={t("cmp.curvas")}>
        <button class:ativa={!janela} aria-pressed={!janela} onclick={() => verCurva(null)}>{t("cmp.volta_inteira")}</button>
        {#each grupos as g, i (g.inicio)}
          <button class:ativa={escolhida === i} aria-pressed={escolhida === i} onclick={() => verCurva(i)}><b>{numeros(g)}</b>{nomeCurva(g, ingles)}</button>
        {/each}
      </div>
      {#if analise.length}
        <table class="analise">
          <thead><tr><th>{nomeCurva(grupos[escolhida], ingles)}</th><th>{t("cmp.freou")}</th><th>{t("cmp.freio_max")}</th><th>{t("cmp.vmin")}</th><th>{t("cmp.fundo")}</th></tr></thead>
          <tbody>
            {#each analise as { x, r }, i (x.sessao + x.n)}
              <tr><td><span class="bolinha" style="background:{cor(i)}"></span> {nome(x)}</td>
                {#if x.rival && r}<td colspan="2" class="muted">{t("cmp.rival_sem_pedal")}</td><td>≈ {Math.round(r.vmin)} km/h</td><td class="muted">—</td>
                {:else if r}<td>{freada(r.freada)}</td><td>{r.freada == null ? "—" : pct(r.freio)}</td><td>{Math.round(r.vmin)} km/h</td>
                  <td>{r.fundo == null ? t("cmp.sem_fundo") : t("cmp.depois", { m: Math.round(r.fundo) })}</td>
                {:else}<td colspan="4">—</td>{/if}</tr>
            {/each}
          </tbody>
        </table>
      {/if}
      <div class="muted setores" style="margin: 10px 0 0">{t("cmp.dica_zoom")}{temAntiga ? ` ${t("cmp.antiga")}` : ""}</div>
    </div>
  {/if}
  <div class="card" style="margin-top: 14px" bind:clientWidth={largura}><h2>{t("cmp.velocidade")}</h2>
    <Chart option={opVel} height={260 + topo(dados.length)} onzoom={zoomDoMouse} />
    {#if temRival}<div class="muted setores" style="margin: 8px 0 0" data-teste="nota-rival">{t("cmp.rival_nota")}</div>{/if}</div>
  {#if opPedais}
  <div class="card" style="margin-top: 14px" data-ordem={ordem.map((i) => dados[i].tempo).join(" ")}><div class="titulo-ordem"><h2>{t("cmp.pedais")}</h2>
    {#if minhas.length > 1}
      <select bind:value={ordemPedais} aria-label={t("cmp.ordem")}>
        <option value="comparacao">{t("cmp.ordem_comparacao")}</option>
        <option value="rapida">{t("cmp.ordem_rapida")}</option>
        <option value="lenta">{t("cmp.ordem_lenta")}</option>
      </select>
    {/if}</div>
    <Chart option={opPedais} height={alturaPedais} onzoom={zoomDoMouse} /></div>
  {/if}
{/if}
{#if minhas.length && opVel}

  <div class="card" style="margin-top: 14px"><h2>{t("ader.titulo")} <span class="nota-mapa">{t("ader.sub")}</span></h2>
    <AderenciaG dados={minhas.map((m) => m.x)} cor={(k) => cor(minhas[k].i)} {nome} {janela} />
  </div>
{/if}
{#if barras}
  <div class="card porcurva" style="margin-top: 14px"><h2>{t("cmp.por_curva")}</h2>
    {#snippet lutador(lado, j)}
      {@const { x, i } = comTempo[j]}
      <div class="lutador lado{lado}" class:sobre={sobre === lado} role="group" aria-label={t(lado === "A" ? "cmp.lado_a" : "cmp.lado_b")}
           draggable="true" ondragstart={(e) => { arrastando = chave(x); e.dataTransfer.setData("text/plain", chave(x)); }}
           ondragend={() => (arrastando = sobre = null)} ondragover={(e) => { e.preventDefault(); sobre = lado; }}
           ondragleave={() => (sobre = null)} ondrop={(e) => soltar(lado, e)} style="--cor:{cor(i)}">
        <span class="papel">{t(lado === "A" ? "cmp.lado_a" : "cmp.lado_b")}</span>
        <span class="volta">{quem(x)}</span>
        <span class="tempo">{F.tempo(x.tempo)}</span>
        <span class="detalhe">{F.carroCurto(x.carro)} · {F.dia(x.inicio)}</span>
        {#if comTempo.length > 2}
          <select aria-label={t("cmp.trocar_por")} value="" onchange={(e) => { colocar(lado, e.currentTarget.value); e.currentTarget.value = ""; }}>
            <option value="">{t("cmp.trocar_por")}</option>
            {#each comTempo as o, k (chave(o.x))}{#if k !== iA && k !== iB}<option value={chave(o.x)}>{quem(o.x)} · {F.tempo(o.x.tempo)}</option>{/if}{/each}
          </select>
        {/if}
      </div>
    {/snippet}
    <div class="versus">
      {@render lutador("A", iA)}
      <div class="vs"><span>VS</span><button class="btn inverter" onclick={inverter} title={t("cmp.inverter")}>⇄ {t("cmp.inverter")}</button></div>
      {@render lutador("B", iB)}
    </div>
    {#if banco.length}
      <div class="banco"><span class="muted">{t("cmp.banco")}</span>
        {#each banco as { x, i } (chave(x))}
          <span class="reserva" draggable="true" role="listitem" style="--cor:{cor(i)}"
                ondragstart={(e) => { arrastando = chave(x); e.dataTransfer.setData("text/plain", chave(x)); }}
                ondragend={() => (arrastando = sobre = null)}>
            <button class="lado" onclick={() => colocar("A", chave(x))} title={t("cmp.por_na_esquerda")} aria-label={t("cmp.por_na_esquerda")}>◀</button>
            <span class="bolinha" style="background:{cor(i)}"></span>{quem(x)} · {F.tempo(x.tempo)}
            <button class="lado" onclick={() => colocar("B", chave(x))} title={t("cmp.por_na_direita")} aria-label={t("cmp.por_na_direita")}>▶</button>
          </span>
        {/each}
      </div>
    {/if}
    <p class="explica muted">{t(comTempo[iA].x.rival || comTempo[iB].x.rival ? "cmp.explica_rival" : "cmp.explica_barras",
      comTempo[iA].x.rival || comTempo[iB].x.rival ? { b: naFrase(comTempo[iB].x), a: naFrase(comTempo[iA].x) } : { b: comTempo[iB].x.n, a: comTempo[iA].x.n })}</p>
    {#if barras.resumo}<p class="resumo">{barras.resumo}</p>{/if}
    <div class="muted cores"><span><i class="ganhou"></i>{t("cmp.ganhou")}</span><span><i class="perdeu"></i>{t("cmp.perdeu")}</span></div>
    {#snippet barra(l, classe)}
      <div class="barra {classe}">{#if l.m0 != null}<button class="nome" class:fixo={mapaFixo === l}
          onmouseenter={() => (mapaSobre = l)} onmouseleave={() => (mapaSobre = null)} onfocus={() => (mapaSobre = l)}
          onblur={() => (mapaSobre = null)} onclick={() => (mapaFixo = mapaFixo === l ? null : l)}>{l.nome}</button>
        {:else}<span class="nome">{l.nome}</span>{/if}
        <span class="trilho"><i class={l.v < 0 ? "ganhou" : "perdeu"} class:cortada={l.cortada} style="left:{l.de}%;width:{l.w}%"></i>
          <b style="left:{barras.zero}%"></b></span>
        <span class="valor">{l.texto}</span></div>
    {/snippet}

    <div class="corpo">
      <div class="linhas">
        {#each barras.linhas as l, i (i)}{@render barra(l, l === barras.pior && l.v >= 0.005 ? "pior" : "")}{/each}
        {@render barra(barras.total, "total")}
      </div>
      <div class="minimapa"><MiniMapa tracado={tracadoMapa} de={mapaVisto?.m0 ?? 0} ate={mapaVisto?.m1 ?? 0}
        titulo={mapaVisto?.nome ?? t("cmp.mapa_dica")} apagado={!mapaVisto} /></div>
    </div>
    {#if barras.aprox}<div class="muted setores" style="margin: 8px 0 0">{t("cmp.aproximado")}</div>{/if}
  </div>
{/if}
</div>

<style>
  .chips { display: flex; flex-wrap: wrap; gap: 8px; }
  .titulo-ordem { display: flex; align-items: center; justify-content: space-between; gap: 12px; flex-wrap: wrap; }
  .titulo-ordem h2 { margin-bottom: 0; }
  .titulo-ordem select { width: auto; }
  .acoes { display: flex; gap: 8px; margin-top: 12px; }
  .chip { display: inline-flex; align-items: center; gap: 8px; background: var(--surface-2); border: 1px solid var(--border);
          border-radius: 999px; padding: 4px 6px 4px 10px; }
  .chip button { background: none; border: 0; color: var(--text-secondary); cursor: pointer; }
  .bolinha { width: 10px; height: 4px; border-radius: 2px; }
  .setores { font-size: 12px; margin-bottom: 6px; }
  .curvas { display: flex; flex-wrap: wrap; gap: 6px; }
  .curvas button { display: inline-flex; gap: 7px; align-items: center; padding: 5px 11px; border-radius: 8px; cursor: pointer; font: inherit;
                   font-size: 13px; color: var(--text-secondary); background: var(--surface-2); border: 1px solid var(--border); }
  .curvas button:hover { color: var(--text-primary); border-color: var(--border-strong); }
  .curvas button.ativa { color: #fff; background: var(--brand); border-color: var(--brand); }
  .curvas b { font-family: var(--num); font-size: 12px; opacity: 0.75; }
  .analise { margin-top: 12px; }
  .analise .bolinha { display: inline-block; vertical-align: middle; margin-right: 4px; }
  .resumo { margin: 8px 0 10px; color: var(--text-secondary); }
  .cores { display: flex; gap: 16px; font-size: 12px; margin-bottom: 6px; }
  .cores i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; }
  .porcurva i.ganhou { background: var(--good); }
  .porcurva i.perdeu { background: var(--critical); }
  .barra { display: grid; grid-template-columns: 170px minmax(0, 1fr) 84px; gap: 12px; align-items: center; height: 28px; font-size: 13px; }
  .barra:hover { background: var(--surface-2); }
  .corpo { display: grid; grid-template-columns: minmax(0, 1fr) auto; gap: 18px; align-items: start; }
  .minimapa { position: sticky; top: 12px; }
  button.nome { background: none; border: 0; padding: 0; font: inherit; cursor: pointer; text-decoration: underline dotted;
                text-underline-offset: 3px; text-decoration-color: var(--text-muted); }
  button.nome:hover, button.nome.fixo { color: var(--brand); text-decoration-color: var(--brand); }
  .barra .nome { text-align: right; color: var(--text-secondary); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .barra .valor { font-family: var(--num); font-variant-numeric: tabular-nums; }
  .trilho { position: relative; height: 100%; }
  .trilho i { position: absolute; top: 6px; height: 16px; }
  .trilho i.perdeu { border-radius: 0 4px 4px 0; }
  .trilho i.ganhou { border-radius: 4px 0 0 4px; }
  .trilho i.cortada::after { content: ""; position: absolute; top: -3px; bottom: -3px; width: 5px; background: var(--surface-1); transform: skewX(-18deg); }
  .trilho i.perdeu.cortada::after { right: 12%; }
  .trilho i.ganhou.cortada::after { left: 12%; }
  .trilho b { position: absolute; top: 0; bottom: 0; width: 1px; background: var(--text-muted); }
  .barra.pior .nome, .barra.pior .valor { font-weight: 700; color: var(--text-primary); }
  .barra.total { margin-top: 6px; padding-top: 6px; height: 40px; border-top: 1px solid var(--border-strong); font-size: 14px; }
  .barra.total .nome, .barra.total .valor { font-weight: 700; color: var(--text-primary); }
  .btn.mini { padding: 2px 8px; font-size: 12px; }
  .rivais { margin-top: 18px; padding-top: 14px; border-top: 1px solid var(--border); }
  .rivais h3 { margin: 0; font-size: 14px; }
  .lista-rivais { display: grid; grid-template-columns: repeat(auto-fill, minmax(230px, 1fr)); gap: 8px; margin-top: 10px; }
  .lista-rivais .btn { display: flex; justify-content: space-between; gap: 10px; font-weight: 500; font-size: 13px; }
  .lista-rivais .quem { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

  .versus { display: grid; grid-template-columns: minmax(0, 1fr) auto minmax(0, 1fr); gap: 14px; align-items: stretch; margin: 6px 0 10px; }
  .lutador { position: relative; display: flex; flex-direction: column; gap: 2px; padding: 12px 16px; border-radius: 12px; cursor: grab;
             background: linear-gradient(var(--dir, 90deg), color-mix(in srgb, var(--cor) 22%, transparent), var(--surface-2) 70%);
             border: 1px solid var(--border); border-left: 4px solid var(--cor); transition: transform .12s, border-color .12s; }
  .lutador.ladoB { --dir: 270deg; text-align: right; border-left: 1px solid var(--border); border-right: 4px solid var(--cor); align-items: flex-end; }
  .lutador.sobre { border-color: var(--brand); transform: scale(1.02); box-shadow: 0 0 0 2px var(--brand); }
  .lutador .papel { font-size: 11px; letter-spacing: .08em; text-transform: uppercase; color: var(--text-muted); }
  .lutador .volta { font-size: 20px; font-weight: 800; color: var(--text-primary); }
  .lutador .tempo { font-family: var(--num); font-variant-numeric: tabular-nums; font-size: 26px; font-weight: 700; color: var(--cor); }
  .lutador .detalhe { font-size: 12px; color: var(--text-secondary); }
  .lutador select { margin-top: 8px; width: auto; font-size: 12px; padding: 3px 6px; }
  .btn.inverter { padding: 3px 10px; font-size: 12px; }
  .vs { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 8px; }
  .vs span { font-size: 30px; font-weight: 900; font-style: italic; letter-spacing: .02em; color: var(--brand);
             text-shadow: 0 2px 0 rgba(0,0,0,.45); }
  .banco { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; font-size: 13px; }
  .reserva { display: inline-flex; align-items: center; gap: 6px; padding: 3px 4px; border-radius: 999px; cursor: grab;
             background: var(--surface-2); border: 1px solid var(--border); }
  .reserva .bolinha { display: inline-block; }
  .reserva .lado { background: none; border: 0; color: var(--text-muted); cursor: pointer; font-size: 11px; padding: 2px 5px; }
  .reserva .lado:hover { color: var(--brand); }
  .explica { font-size: 12.5px; margin: 0 0 4px; }
  .nota-mapa { font-size: 11px; font-weight: 400; text-transform: none; letter-spacing: 0; color: var(--text-muted); margin-left: 8px; }
</style>
