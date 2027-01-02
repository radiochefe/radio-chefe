<script>
  import { resumoDoEngenheiro } from "../lib/resumo.js";
  import { api, comparar, comparacao } from "../lib/api.svelte.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import * as F from "../lib/fmt.js";
  import Chart from "../lib/Chart.svelte";
  import MapaPista from "../lib/MapaPista.svelte";
  import Classificacao from "../lib/Classificacao.svelte";
  import PosicoesTodos from "../lib/PosicoesTodos.svelte";
  import OndeGanha from "../lib/OndeGanha.svelte";
  import PneusVolta from "../lib/PneusVolta.svelte";
  import NoCampeonato from "../lib/NoCampeonato.svelte";
  import Freadas from "../lib/Freadas.svelte";
  import Transito from "../lib/Transito.svelte";
  import { itensDosPneus } from "../lib/pneus.js";
  import { C, eixoX, eixoY, tooltip, grade } from "../lib/theme.js";
  import { t } from "../lib/i18n.svelte.js";
  import { duracaoDaProva, lados, ladosDaChuva, sobra, melhorComTracado, melhorVolta, ritmoMedio as calcRitmo, ritmosDaCorrida, CHUVA_VOLTA, voltasAindaMolhadas, distanciaLider, voltasComChuva, voltasEconomizando, voltasSafetyCar, semSobrepor, resumoDistancia, posicoesDeTodos } from "../lib/calculos.js";

  let { id, ir, voltar, trocar = (x) => ir("corrida", { id: x }), inicial = {}, guardar = () => {} } = $props();
  let d = $state(null);
  let voltaMapa = $state(null);
  let aba = $state(inicial.aba ?? null);
  let tracado = $state(null);
  let falasFiltro = $state(inicial.falasFiltro ?? "todas");

  const LIMITE_VOLTAS = 10;
  let rivalMapa = $state(inicial.rivalMapa ?? null);
  let voltasAbertas = $state(inicial.voltasAbertas ?? false);

  let piloto = $state(inicial.piloto ?? "");
  const linhaPiloto = $derived(piloto && d ? d.classificacao?.find((l) => l.nome === piloto && !l.voce) ?? null : null);
  const outro = $derived(!!linhaPiloto);
  const voltasVis = $derived.by(() => {
    if (!d) return [];
    if (!outro) return d.voltas;
    return (linhaPiloto.voltas_det || []).map(([n, tempo, pit, valida, posicao, posicao_classe, setores]) => ({
      n, tempo, pit, valida, posicao, posicao_classe, primeira: n === 1, setores: setores || [], combustivel: null,
      desgaste_medio: null, dano: false }));
  });
  const voltasMostradas = $derived(
    voltasAbertas || voltasVis.length <= LIMITE_VOLTAS ? voltasVis : voltasVis.slice(0, LIMITE_VOLTAS));

  api("corrida", id).then((r) => {
    d = r;
    if (r) voltaMapa = r.tracados.includes(inicial.voltaMapa) ? inicial.voltaMapa : melhorComTracado(r.voltas, r.tracados);
  });

  $effect(() => {
    if (!d?.classificacao?.some((l) => l.previsto) || Date.now() - new Date(d.sessao.fim).getTime() > 15 * 60e3) return;
    const timer = setTimeout(() => api("corrida", id).then((r) => { if (r) d = r; }), 4000);
    return () => clearTimeout(timer);
  });

  let freadas = $state(null), transito = $state(null);
  let curvaFreada = inicial.curvaFreada ?? null;
  api("freadas", id).then((r) => (freadas = r)).catch(() => {});
  api("transito", id).then((r) => (transito = r)).catch(() => {});
  $effect(() => guardar({ curvaFreada, aba, voltaMapa, falasFiltro, voltasAbertas, piloto, modoPos, escolhidos, rivalMapa }));

  $effect(() => {
    const n = voltaMapa;
    if (n != null) api("tracado", id, n).then((t) => { if (n === voltaMapa) tracado = t; });
  });

  const s = $derived(d?.sessao);
  let resumoAberto = $state(localStorage.getItem("rc_resumo_aberto") === "1");
  const guardarResumo = (aberto) => { resumoAberto = aberto; localStorage.setItem("rc_resumo_aberto", aberto ? "1" : "0"); };
  const resumo = $derived(s && s.tipo === "corrida" && !s.compactada ? resumoDoEngenheiro(s, d.voltas || [],
    { multiclasse: !!s.multiclasse, classificacao: d.classificacao || [], eventos: d.eventos || [], curvas: d.curvas || [], molhadas: d.molhadas }) : []);
  const corrida = $derived(s?.tipo === "corrida");
  const duracao = $derived(s ? duracaoDaProva(s, d.voltas, d.classificacao) : null);
  const chegada = $derived(s && !F.soTempo(s.tipo) ? s.chegada_classe || s.chegada : null);
  const largada = $derived(s ? s.largada_classe || s.largada : null);
  const validas = $derived(voltasVis.filter((v) => v.tempo > 0));
  const melhorN = $derived(melhorVolta(validas));

  let modoPos = $state(inicial.modoPos ?? "um");
  let escolhidos = $state(inicial.escolhidos ?? []);
  const todosPos = $derived(d && corrida ? posicoesDeTodos(d.classificacao, d.voltas, s.multiclasse ? s.classe : null) : []);
  const alternar = (nome) => {
    escolhidos = escolhidos.includes(nome) ? escolhidos.filter((x) => x !== nome)
      : [...escolhidos, nome];
  };
  let limpou = false;
  $effect(() => {
    if (modoPos === "escolher" && !escolhidos.length && todosPos.length && !limpou) {
      const i = todosPos.findIndex((p) => p.voce);
      escolhidos = todosPos.slice(Math.max(0, i - 1), Math.max(0, i - 1) + 3).map((p) => p.nome);
    }
  });
  const corPos = (k, total) => (total <= C.series.length ? C.series[k] : `hsl(${Math.round((k * 137.5) % 360)} 62% 58%)`);
  const listaPos = $derived.by(() => {
    if (modoPos === "um" || todosPos.length < 2) return [];
    if (modoPos === "todos") return todosPos.map((p, k) => ({ ...p, cor: corPos(k, todosPos.length) }));
    return todosPos.filter((p) => escolhidos.includes(p.nome)).map((p) => ({ ...p, cor: corPos(escolhidos.indexOf(p.nome), escolhidos.length) }));
  });

  const faixasChuva = $derived(voltasComChuva(d?.voltas));
  const faixasMolhada = $derived(corrida ? voltasAindaMolhadas(d?.voltas) : []);
  const faixasSC = $derived(d ? voltasSafetyCar(d.eventos, d.voltas) : []);
  const faixa = (de, ate, cor, opacity) => [{ xAxis: de, itemStyle: { color: cor, opacity } }, { xAxis: ate }];

  const listras = $derived.by(() => {
    const c = document.createElement("canvas"); c.width = c.height = 8;
    const g = c.getContext("2d"); if (!g) return C.muted;
    g.strokeStyle = C.muted; g.lineWidth = 1.6;
    for (const k of [-8, 0, 8]) { g.beginPath(); g.moveTo(k, 8); g.lineTo(k + 8, 0); g.stroke(); }
    return { image: c, repeat: "repeat" };
  });
  const marcar = (chuva, sc, molhada) => (chuva.length || sc.length || molhada.length ? { silent: true, data: [
    ...molhada.map(([a, b]) => faixa(a, b, listras, 0.2)),
    ...chuva.map(([a, b]) => faixa(a, b, C.muted, 0.16)), ...sc.map(([a, b]) => faixa(a, b, C.safetyCar.cor, C.safetyCar.forca))] } : undefined);
  const noSC = $derived(faixasSC.map((f) => f.voltas));
  const ladosChuva = $derived(ladosDaChuva(semSobrepor(faixasChuva, noSC), noSC));
  const areas = $derived(marcar(ladosChuva, lados(noSC), lados(semSobrepor(faixasMolhada, noSC))));

  const paradas = $derived.by(() => {
    if (!d || !corrida) return [];
    const linha = outro ? linhaPiloto : d.classificacao?.find((l) => l.voce);
    return linha?.paradas?.length ? linha.paradas : voltasVis.filter((v, i) => v.pit && !(i && voltasVis[i - 1].pit)).map((v) => v.n);
  });

  const tracoBox = () => ({ color: C.text, type: [5, 5], width: 1.5, opacity: 0.45 });

  const linhasDoBox = (voltas, iniX, fimX, position, so = false) => {
    let ultimo = -Infinity;
    return voltas.filter((n) => n >= iniX && n <= fimX).map((n) => {
      const cabe = (n - ultimo) / (fimX - iniX) > 0.05;
      if (cabe) ultimo = n;
      return { xAxis: n, lineStyle: so ? { opacity: 0 } : tracoBox(),
        label: { show: cabe, formatter: t("cor.box"), color: C.text, opacity: 1, fontWeight: 700, position } };
    });
  };

  const opPosicao = $derived.by(() => {
    if (!d || !corrida) return null;

    const naClasse = s.multiclasse && voltasVis.some((v) => v.posicao_classe);
    const campo = naClasse ? "posicao_classe" : "posicao";
    const inicio = outro ? (naClasse ? null : linhaPiloto.largada) : naClasse ? s.largada_classe : s.largada;
    const pts = voltasVis.filter((v) => v[campo]).map((v) => [v.n, v[campo]]);
    if (pts.length < 2) return null;
    const fimX = pts[pts.length - 1][0], iniX = inicio ? 0 : pts[0][0] - 1;
    const maxPos = Math.max(...pts.map((p) => p[1]), inicio || 1);
    return {
      grid: grade(),
      tooltip: tooltip({ trigger: "axis", formatter: (p) => `${t("cor.volta_n", { n: p[0].value[0] })}: <b>P${p[0].value[1]}</b>` }),

      xAxis: eixoX({ type: "value", name: t("cor.eixo_volta"), nameLocation: "middle", nameGap: 26,
        min: inicio ? 0 : pts[0][0] - 1, max: pts[pts.length - 1][0],
        minInterval: 1 }),
      yAxis: eixoY({ type: "value", inverse: true, min: 1, max: maxPos, minInterval: 1,
        axisLabel: { color: C.muted, formatter: (v) => `P${v}` } }),
      series: [{
        type: "line", step: "end", data: inicio ? [[0, inicio], ...pts] : pts, showSymbol: false,
        lineStyle: { width: 2, color: C.series[0] }, itemStyle: { color: C.series[0] },

        markLine: { symbol: "none", silent: true, data: linhasDoBox(paradas, iniX, fimX, "start") },
        markArea: areas,
      }],
    };
  });

  let comparados = $state(null);
  const corRival = (k) => (k + 1 < C.series.length ? C.series[k + 1] : `hsl(${Math.round((k * 137.5) % 360)} 62% 58%)`);
  const ocupar = (vagas, nome) => { const k = vagas.indexOf(null); return k < 0 ? [...vagas, nome] : vagas.with(k, nome); };
  const distancia = $derived.by(() => {
    if (!d || !corrida) return null;
    const pilotos = distanciaLider(d.classificacao, d.voltas, s.multiclasse ? s.classe : null);
    if (pilotos.length < 2) return null;
    const i = pilotos.findIndex((p) => (outro ? p.nome === linhaPiloto.nome && !p.voce : p.voce));
    if (i < 0) return null;

    const [nFim, gFim] = pilotos[i].pts[pilotos[i].pts.length - 1];
    const outros = pilotos.filter((p, k) => k !== i);
    const rivais = comparados ? comparados.map((n) => outros.find((p) => p.nome === n))
      : outros.filter((p) => p.pts.some((x) => x[0] === nFim))
        .sort((a, b) => Math.abs(a.pts.find((x) => x[0] === nFim)[1] - gFim) - Math.abs(b.pts.find((x) => x[0] === nFim)[1] - gFim))
        .slice(0, 2);
    const faixas = faixasSC;
    const naClasse = s.multiclasse && voltasVis.some((v) => v.posicao_classe);
    const posicoes = voltasVis.map((v) => [v.n, naClasse ? v.posicao_classe : v.posicao]).filter((x) => x[1]);
    const cores = new Map(rivais.map((p, k) => [p, corRival(k)]).filter(([p]) => p));
    return { foco: pilotos[i], vagas: rivais.map((p) => p?.nome ?? null), rivais: [...cores.keys()], cores, faltam: outros.filter((p) => !rivais.includes(p)), faixas, resumo: resumoDistancia(pilotos[i].pts, faixas, posicoes) };
  });
  const UMA = { minimumFractionDigits: 1, maximumFractionDigits: 1 };

  const curto = (nome) => { const n = nome.split(" ")[0]; return n.length > 12 ? `${n.slice(0, 11)}…` : n; };
  const nomeDe = (p) => (p.voce ? t("cor.voce") : p.nome);
  const distNoFim = (p) => { const g = p.pts[p.pts.length - 1][1]; return g === 0 ? t("cor.dist.lider") : `+${F.numero(g, UMA)} s`; };
  const ALTURA_DIST = 230;
  const opDistancia = $derived.by(() => {
    const D = distancia;
    if (!D) return null;
    const naTela = [D.foco, ...D.rivais];
    const ultima = Math.max(...naTela.flatMap((p) => p.pts.map((x) => x[0])));
    const destaque = naTela.flatMap((p) => p.pts.map((x) => x[1]));

    const alto = Math.max(...destaque) * 1.15;
    const passo = alto > 150 ? 60 : alto > 60 ? 30 : 10;
    const teto = Math.max(30, Math.ceil(alto / passo) * passo);
    const corDe = (p) => (p === D.foco ? C.series[0] : D.cores.get(p));

    const px = (p) => (p.pts[p.pts.length - 1][1] / teto) * ALTURA_DIST;
    const nomes = naTela.filter((p) => p.pts[p.pts.length - 1][0] >= ultima - 1).sort((a, b) => px(a) - px(b));
    const desce = new Map();
    nomes.forEach((p, k) => {
      const antes = k ? px(nomes[k - 1]) + desce.get(nomes[k - 1]) : -Infinity;
      desce.set(p, Math.max(0, antes + 16 - px(p)));
    });
    const series = naTela.map((p) => {
      const cor = corDe(p), f = p === D.foco;
      return {
        type: "line", name: nomeDe(p), z: f ? 5 : 4,
        data: p.pts.map(([n, g, , parada]) => ({ value: [n, g], box: parada,
          ...(f && parada ? { symbol: "circle", symbolSize: 8, itemStyle: { color: cor, borderColor: C.surface, borderWidth: 1.5 } } : {}) })),
        showSymbol: f, symbol: "none", symbolSize: 0,
        lineStyle: { width: f ? 3.5 : 2.2, color: cor, join: "round" },
        itemStyle: { color: cor },

        areaStyle: f ? { opacity: 1, color: { type: "linear", x: 0, y: 0, x2: 0, y2: 1, colorStops: [{ offset: 0, color: `${cor}08` }, { offset: 1, color: `${cor}3d` }] } } : undefined,
        endLabel: { show: true, formatter: `${curto(nomeDe(p))}  ${distNoFim(p)}`, color: cor, fontWeight: f ? 700 : 600, distance: 8, offset: [0, desce.get(p) || 0] },
        emphasis: { disabled: true },
        markLine: f ? (() => {
          const box = p.pts.filter((x, k) => x[3] && !(k && p.pts[k - 1][3])).map((x) => x[0]);
          return { symbol: "none", silent: true, data: linhasDoBox(paradas.length ? paradas : box, 1, ultima, "start") };
        })() : undefined,
        markArea: f ? areas : undefined,
      };
    });
    return {
      grid: { ...grade(), right: 140 },
      tooltip: tooltip({ trigger: "axis", formatter: (lista) => {
        const n = lista[0].value[0];
        const linhas = lista.filter((p) => p.value[0] === n).sort((a, b) => a.value[1] - b.value[1]).slice(0, 12)
          .map((p) => {
            const g = p.value[1];
            const q = g === 0 ? t("cor.dist.lider") : `+${F.numero(g, { minimumFractionDigits: 1, maximumFractionDigits: 1 })} s`;
            const forte = p.seriesName === nomeDe(D.foco);
            return `${p.marker}${forte ? `<b>${p.seriesName}</b>` : p.seriesName}: ${forte ? `<b>${q}</b>` : q}${p.data.box ? ` · ${t("cor.box")}` : ""}`;
          });
        return `<b>${t("cor.volta_n", { n })}</b><br>${linhas.join("<br>")}`;
      } }),
      xAxis: eixoX({ type: "value", name: t("cor.dist.eixo"), nameLocation: "middle", nameGap: 28, minInterval: 1,
        min: 1, max: ultima }),
      yAxis: eixoY({ type: "value", inverse: true, min: 0, max: teto, interval: passo,
        axisLabel: { color: C.muted, formatter: (v) => (v === 0 ? t("cor.dist.lider") : `${v} s`) } }),
      series,
    };
  });

  const voltasPneus = $derived(d?.volta_aberta && !d.voltas.some((v) => v.n === d.volta_aberta.n)
    ? [...d.voltas, { ...d.volta_aberta, aberta: true }] : d?.voltas || []);

  const abas = $derived.by(() => {
    if (!d) return [];
    const a = [];
    if (opPosicao) a.push(["posicao", s.multiclasse ? t("cor.aba.posicao_classe") : t("cor.aba.posicao")]);
    if (opRitmo) a.push(["tempos", t("cor.aba.tempos")]);
    if (voltasVis.length) a.push(["voltas", t("cor.aba.voltas")]);
    if (opDistancia) a.push(["distancia", t("cor.aba.distancia")]);

    if (!outro && itensDosPneus(voltasPneus, d.trechos).length) a.push(["pneus", t("cor.aba.pneus")]);

    if (!outro && (freadas || !s.compactada)) a.push(["freadas", t("cor.aba.freadas")]);
    if (!outro && corrida && (transito || !s.compactada)) a.push(["transito", t("cor.aba.transito")]);
    return a;
  });
  $effect(() => {
    if (abas.length && !abas.some(([k]) => k === aba)) aba = abas[0][0];
  });

  const ritmoMedio = $derived(calcRitmo(validas));
  const molhadas = $derived(new Set(d?.molhadas ?? (d?.voltas || []).filter((v) => v.chuva >= CHUVA_VOLTA).map((v) => v.n)));
  const ritmos = $derived(ritmosDaCorrida(validas, molhadas, noSC));

  const faixasEco = $derived(semSobrepor(voltasEconomizando(voltasVis), [...noSC, ...faixasChuva, ...faixasMolhada]));
  const corEco = $derived(C.series[2]);
  const opRitmo = $derived.by(() => {
    if (!d || validas.length < 2) return null;
    const med = ritmoMedio;

    const teto = Math.max(med, ritmos.chuva || 0, ritmos.economia || 0) * 1.08;
    const ini = voltasVis[0].n;

    const dentro = (faixas, y) => (y ? faixas.map(([a, b]) => [
      { coord: [Math.max(a, ini), y], lineStyle: tracoBox() }, { coord: [b, y] }]).filter(([a, b]) => b.coord[0] > a.coord[0]) : []);
    const verdes = lados(faixasEco).map(([a, b]) => faixa(a, b, corEco, 0.2));

    const fimEixo = voltasVis[voltasVis.length - 1].n, eco = lados(faixasEco);
    const fora = sobra(ini, fimEixo, [...(ritmos.chuva ? ladosChuva : []), ...(ritmos.economia ? eco : [])]);
    const pts = validas.map((v) => ({
      value: [v.n, Math.min(v.tempo, teto)],
      real: v.tempo, v,
      symbol: "circle",
      symbolSize: v.pit ? 10 : 8,
      itemStyle: { color: v.pit ? C.critical : !v.valida ? C.warning : C.series[0], borderColor: C.surface, borderWidth: 2 },
    }));
    return {
      grid: grade(),
      tooltip: tooltip({
        trigger: "item",
        formatter: (p) => {
          const v = p.data.v;
          const extras = [v.pit ? t("cor.box") : "", v.valida ? "" : t("cor.invalida"), v.dano ? t("cor.com_dano") : "", v.primeira ? t("cor.largada") : "", v.tanque?.poupou ? t("cor.economizando") : ""]
            .filter(Boolean).join(" · ");
          return `${t("cor.volta_n", { n: v.n })}: <b>${F.tempo(v.tempo)}</b>${extras ? `<br><span style="color:${C.muted}">${extras}</span>` : ""}`;
        },
      }),
      xAxis: eixoX({ type: "value", name: t("cor.eixo_volta"), nameLocation: "middle", nameGap: 26, minInterval: 1,
        min: Math.max(1, voltasVis[0].n), max: voltasVis[voltasVis.length - 1].n }),
      yAxis: eixoY({ type: "value", scale: true, max: teto, axisLabel: { color: C.muted, formatter: (v) => (v === teto ? "" : F.tempo(v)) } }),
      series: [{
        type: "line", data: pts, lineStyle: { width: 2, color: C.series[0] }, symbolSize: 8,
        markLine: { symbol: "none", silent: true, data: [...dentro(fora, ritmos.seco || med), ...dentro(ladosChuva, ritmos.chuva), ...dentro(eco, ritmos.economia),
          ...linhasDoBox(paradas, voltasVis[0].n, voltasVis[voltasVis.length - 1].n, "end", true)], label: { show: false }, lineStyle: tracoBox() },
        markArea: verdes.length ? { silent: true, data: [...(areas?.data || []), ...verdes] } : areas,
      }],
    };
  });

  const TIPOS_EVENTO = ["box_entrada", "box_saida", "dano", "limite_de_pista", "safety_car", "abandono", "punicao", "recorde"];
  const nomeEvento = (tp) => (TIPOS_EVENTO.includes(tp) ? t(`cor.ev.${tp}`) : tp);

  function detalheEvento(e) {
    try {
      if (e.tipo === "box_saida") {
        const x = JSON.parse(e.detalhe);
        return [x.parado_s ? t("cor.ev.parado", { s: F.casas(x.parado_s) }) : "", x.litros ? `+${F.casas(x.litros)} L` : "",
          t("cor.ev.pit_lane", { s: x.pit_lane_s })].filter(Boolean).join(" · ");
      }
      if (e.tipo === "dano") {
        const x = JSON.parse(e.detalhe);

        const lado = x.direction ? t(`cor.ev.lado.${x.direction}`) : "";
        return [x.hard ? t("cor.ev.forte") : t("cor.ev.leve"), lado.startsWith("cor.ev.lado.") ? x.direction : lado]
          .filter(Boolean).join(" · ");
      }
      if (e.tipo === "limite_de_pista") return t("cor.ev.aviso_n", { n: parseInt(e.detalhe, 10) });
      if (e.tipo === "safety_car") return e.detalhe.split(" ")[0];
      if (e.tipo === "recorde") return F.tempo(Number(e.detalhe));
    } catch {  }
    return e.detalhe || "";
  }

  const falas = $derived(d ? d.falas.filter((f) => falasFiltro === "todas"
    || (falasFiltro === "urgentes" && (f.prioridade === "EMERGENCIA" || f.prioridade === "ALTA"))
    || (falasFiltro === "respostas" && f.chave.startsWith("resposta."))) : []);

  const relogio = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
  const naComparacao = (n) => comparacao.voltas.some((v) => v[0] === id && v[1] === n);

  function alternarComparacao(n) {
    if (naComparacao(n)) comparacao.voltas = comparacao.voltas.filter((v) => !(v[0] === id && v[1] === n));
    else comparar(id, n);
  }
</script>

{#snippet legendaFaixas()}
  {#if faixasChuva.length || faixasSC.length}
    <div class="muted legenda-mini" data-teste="legenda-faixas">
      {#if faixasChuva.length}<span class="faixa-chuva" aria-hidden="true"></span>{t("cor.chuva")} &nbsp;{/if}
      {#if faixasMolhada.length}<span class="faixa-chuva molhada" aria-hidden="true"></span>{t("cor.molhada")} &nbsp;{/if}
      {#if faixasSC.length}<span class="faixa-sc" aria-hidden="true" style:background={C.safetyCar.cor} style:opacity={C.safetyCar.forca * 2}></span>{t("cor.dist.sc")}{/if}
    </div>
  {/if}
{/snippet}
<div class="tela">

<button class="btn" onclick={voltar}>← {t("bv.voltar")}</button>

{#if !d}
  <Esqueleto tipo="corrida" />
{:else}
  {#if d.grupo && d.grupo.length > 1}
    <div class="abas-sessao" role="tablist">
      {#each d.grupo as g}
        <button role="tab" aria-selected={g.id === id} class:ativa={g.id === id} onclick={() => g.id !== id && trocar(g.id)}>
          {F.tipo(g.tipo)}{g.parte ? ` ${g.parte}` : ""}
          <span class="muted">{g.chegada ? `P${g.chegada}` : g.melhor_volta ? F.tempo(g.melhor_volta) : g.tipo === "classificacao" ? t("sl.sem_tempo") : "—"}</span>
        </button>
      {/each}
    </div>
  {/if}
  <header class="topo">
    <div>
      <div class="muted">{F.tipo(s.tipo)} · {F.data(s.inicio)}{s.origem && s.origem !== "ao_vivo" ? ` · ${t("cor.importada")}` : ""}</div>
      <h1>{F.pista(s.pista)}</h1>
      <div class="secondary">{s.carro} <span class="muted">· {s.classe}{s.multiclasse ? ` · ${t("cor.multiclasse")}` : ""}</span></div>
    </div>
    {#if corrida}<div class="acoes-corrida">{#if d.classificacao?.length}<NoCampeonato {id} {ir} />{/if}
      {#if !s.compactada && s.voltas > 1}<button class="btn" data-teste="comparar-corrida" onclick={() => ir("compararcorridas", { a: id })}>{t("cc.botao")}</button>{/if}</div>{/if}
    {#if corrida || chegada}
      <div class="resultado">
        {#if s.abandono}
          <div class="grande critico">{t("cor.ev.abandono")}</div>
        {:else}
          <div class="grande">{F.pos(chegada)}</div>
          <div class="muted">{s.multiclasse ? t("cor.na_classe") : t("cor.geral")}{largada && corrida ? ` · ${t("sl.largou", { pos: F.pos(largada) })}` : ""}</div>
        {/if}
      </div>
    {/if}
  </header>

  <div class="tiles">
    <div class="tile"><div class="label">{t("cor.sua_melhor")}</div><div class="value">{F.tempo(s.melhor_volta)}</div>
      {#if s.melhor_sessao && s.melhor_volta}
        <div class="sub">{s.melhor_volta <= s.melhor_sessao + 0.0005 ? t(s.multiclasse ? "cor.mais_rapida_classe" : "cor.mais_rapida") : t(s.multiclasse ? "cor.da_mais_rapida_classe" : "cor.da_mais_rapida", { delta: F.delta(s.melhor_volta - s.melhor_sessao) })}</div>
      {/if}
    </div>
    <div class="tile"><div class="label">{t("cor.recorde")}</div><div class="value">{F.tempo(d.recorde)}</div>
      <div class="sub">{t("cor.recorde_sub")}</div></div>
    <div class="tile"><div class="label">{t("cor.aba.voltas")}</div><div class="value">{s.voltas}</div>
      <div class="sub">{s.comprimento ? `${F.casas(s.comprimento * s.voltas / 1000)} km` : ""}</div></div>
    {#if duracao}
      <div class="tile" data-teste="duracao"><div class="label">{t(corrida ? "cor.duracao" : "cor.duracao_tempo")}</div><div class="value">{F.duracao(duracao.s)}</div>
        <div class="sub">{t(`cor.duracao_${duracao.ate}`)}</div></div>
    {/if}
    {#if !F.soTempo(s.tipo)}
      <div class="tile"><div class="label">{t("cor.carros")}</div><div class="value">{s.carros}</div>
        <div class="sub">{s.multiclasse ? t("cor.na_sua_classe", { n: s.carros_classe }) : ""}</div></div>
    {/if}
    {#if s.punicao_s}
      <div class="tile"><div class="label">{t("cor.ev.punicao")}</div><div class="value">+{s.punicao_s} s</div></div>
    {/if}
  </div>

  {#if resumo.length}

    <details class="card resumo" style="margin-top: 14px" data-teste="resumo-engenheiro" open={resumoAberto}
             ontoggle={(ev) => guardarResumo(ev.currentTarget.open)}>
      <summary><h2>{t("res.titulo")}</h2><span class="botao-resumo">{resumoAberto ? t("res.fechar") : t("res.abrir")}</span></summary>
      <ul>
        {#each resumo as p (p.chave)}<li><b>{t(`res.t.${p.chave}`)}</b><span>{p.texto}</span></li>{/each}
      </ul>
    </details>
  {/if}

  {#if d.classificacao?.length && !F.soTempo(s.tipo)}
    <div class="card" style="margin: 14px 0"><h2>{corrida ? t("cor.classificacao") : t("cor.resultado")}</h2>
      <Classificacao linhas={d.classificacao} punicao={s.punicao_s || 0} multiclasse={!!s.multiclasse} modo={corrida ? "corrida" : "tempo"}
        voltas={corrida ? d.voltas : null} selecionado={piloto || null} onescolher={(n) => (piloto = n || "")} /></div>
  {/if}

  {#if F.soTempo(s.tipo) && d.classificacao?.length > 1}

    <div class="card" style="margin: 14px 0" data-teste="tabela-fantasmas"><h2>{t("cor.fantasmas")}</h2>
      <Classificacao linhas={d.classificacao} modo="fantasmas" /></div>
  {/if}

  {#if s.compactada}
    <div class="card compactada muted">{t("cor.compactada")}</div>
  {/if}
  {#if !s.compactada && (abas.length || outro)}
    <div class="card" style="margin-top: 14px">
      <div class="linha-titulo">
        <div class="seletor" role="tablist" aria-label={t("cor.dados")}>
          {#each abas as [chave, nome]}
            <button role="tab" class:ativa={aba === chave} aria-selected={aba === chave} onclick={() => (aba = chave)}>{nome}</button>
          {/each}
        </div>
        {#if d.classificacao?.length > 1 && !F.soTempo(s.tipo)}
          <label class="filtro-piloto">{t("cor.piloto")}
            <select bind:value={piloto} aria-label={t("cor.piloto")}>
              {#each d.classificacao as l, i (l.nome + i)}
                <option value={l.voce ? "" : l.nome}>{l.voce ? `${l.nome} (${t("cor.voce")})` : l.nome}</option>
              {/each}
            </select>
          </label>
        {/if}
      </div>
      {#if outro && !voltasVis.length}
        <div class="muted vazio-piloto">{t("cor.sem_dados_piloto", { nome: linhaPiloto.nome })}</div>
      {/if}
      {#if aba === "posicao" && corrida && todosPos.length > 1}
        <div class="modo-pos" role="group" aria-label={t("cor.pos_modo")}>
          {#each [["um", t("cor.pos_um")], ["todos", t("cor.pos_todos")], ["escolher", t("cor.pos_escolher")]] as [m, nome]}
            <button class="btn" class:ativo={modoPos === m} aria-pressed={modoPos === m} onclick={() => (modoPos = m)}>{nome}</button>
          {/each}
        </div>
        {#if modoPos === "escolher"}
          <div class="escolher-pos">
            <button class="btn mini" disabled={escolhidos.length === todosPos.length} onclick={() => (escolhidos = todosPos.map((p) => p.nome))}>{t("cor.pos_marcar")}</button>
            <button class="btn mini" disabled={!escolhidos.length} onclick={() => { limpou = true; escolhidos = []; }}>{t("cor.pos_limpar")}</button>
            {#each todosPos as p, i (p.nome + i)}
              {@const k = escolhidos.indexOf(p.nome)}
              <button class="chip" class:on={k >= 0} aria-pressed={k >= 0}
                style={k >= 0 ? `border-color:${corPos(k, escolhidos.length)};color:${corPos(k, escolhidos.length)}` : ""}
                onclick={() => alternar(p.nome)}>P{p.chegada} {p.voce ? t("cor.voce") : p.nome}</button>
            {/each}
          </div>
        {/if}
      {/if}
      {#if aba === "posicao" && listaPos.length}
        <PosicoesTodos todos={todosPos} lista={listaPos} {areas} height={Math.max(320, 26 * todosPos.length + 60)} />
        {@render legendaFaixas()}
      {:else if aba === "posicao" && modoPos === "escolher" && todosPos.length > 1}
        <div class="muted vazio-piloto">{t("cor.pos_vazio")}</div>
      {:else if aba === "posicao" && opPosicao}
        <Chart option={opPosicao} height={300} />
        {@render legendaFaixas()}
      {:else if aba === "distancia" && opDistancia}
        {@const R = distancia.resumo}
        <div class="dist-resumo">
          {#if R.lider}
            <div class="dist-tile"><div class="label">{t("cor.dist.na_lideranca")}</div>
              <div class="value">{t(R.lider === 1 ? "cor.dist.volta1" : "cor.dist.voltas", { n: R.lider })}</div></div>
          {/if}
          {#if R.recuperou}
            <div class="dist-tile"><div class="label">{t("cor.dist.recuperou")}</div>
              <div class="value">P{R.recuperou.de} → P{R.recuperou.ate}</div></div>
          {/if}
          {#if R.pior}
            <div class="dist-tile"><div class="label">{t("cor.dist.mais_perdeu")}</div>
              <div class="value">{t("cor.volta_n", { n: R.pior.n })} <span class="secondary">+{F.numero(R.pior.s, UMA)} s</span></div></div>
          {/if}
          <div class="dist-tile"><div class="label">{t("cor.dist.no_fim")}</div>
            <div class="value">{R.fim === 0 ? t("cor.dist.na_frente") : t("cor.dist.do_lider", { s: F.numero(R.fim, UMA) })}</div></div>
        </div>

        <div class="muted dist-ajuda">{t("cor.dist.ajuda")}</div>
        <div class="dist-quem" data-teste="dist-quem">
          <span class="quem"><i style:background={C.series[0]}></i>{nomeDe(distancia.foco)}</span>
          {#each distancia.rivais as r, k (r.nome + k)}
            <button type="button" class="quem" title={t("cor.dist.tirar", { nome: nomeDe(r) })} aria-label={t("cor.dist.tirar", { nome: nomeDe(r) })} onclick={() => (comparados = distancia.vagas.map((n) => (n === r.nome ? null : n)))}><i style:background={distancia.cores.get(r)}></i>{nomeDe(r)}<em>×</em></button>
          {/each}
          {#if distancia.faltam.length}
            <select aria-label={t("cor.dist.por")} value="" onchange={(e) => { const n = e.currentTarget.value; e.currentTarget.value = ""; if (n) comparados = ocupar(distancia.vagas, n); }} data-teste="dist-por">
              <option value="">{t("cor.dist.por")}</option>
              {#each distancia.faltam as p, k (p.nome + k)}<option value={p.nome}>{nomeDe(p)}</option>{/each}
            </select>
          {/if}
        </div>
        <Chart option={opDistancia} height={360} />
        <div class="muted legenda-mini dist-legenda">
          <span><span class="traco-box" style="border-color:{C.text2}" aria-hidden="true"></span>{t("cor.dist.parada")}</span>
          {#if faixasChuva.length}<span><span class="faixa-chuva" aria-hidden="true"></span>{t("cor.chuva")}</span>{/if}
          {#if faixasMolhada.length}<span><span class="faixa-chuva molhada" aria-hidden="true"></span>{t("cor.molhada")}</span>{/if}
          {#if distancia.faixas.length}<span><span class="faixa-sc" aria-hidden="true" style:background={C.safetyCar.cor} style:opacity={C.safetyCar.forca * 2}></span>{t("cor.dist.sc")}</span>{/if}
        </div>
      {:else if aba === "tempos" && opRitmo}
        <Chart option={opRitmo} height={300} />
        <div class="muted legenda-mini">
          <span style="color:{C.series[0]}">●</span> {t("cor.valida")} &nbsp;
          <span style="color:{C.warning}">●</span> {t("cor.invalida")} &nbsp;
          <span style="color:{C.critical}">●</span> {t("cor.com_box")} &nbsp;
          {#if ritmoMedio}{#if !ritmos.geral}<span class="tracejado" aria-hidden="true"></span> {/if}{t("cor.ritmo", { tempo: F.tempo(ritmos.geral ?? ritmoMedio) })}{/if}
          {#if ritmos.seco}&nbsp; <span data-teste="ritmo-seco"><span class="tracejado" aria-hidden="true"></span> {t("cor.ritmo_seco", { tempo: F.tempo(ritmos.seco) })}</span>{/if}
          {#if faixasChuva.length || ritmos.chuva}&nbsp; <span data-teste="ritmo-chuva"><span class="faixa-ritmo" class:traco={ritmos.chuva} aria-hidden="true" style:--f={C.muted}></span>{ritmos.chuva ? t("cor.ritmo_chuva", { tempo: F.tempo(ritmos.chuva) }) : t("cor.chuva")}</span>{/if}
          {#if faixasMolhada.length}&nbsp; <span data-teste="pista-molhada"><span class="faixa-chuva molhada" aria-hidden="true"></span>{t("cor.molhada")}</span>{/if}
          {#if faixasEco.length}&nbsp; <span data-teste="ritmo-economia" title={t("cor.ritmo_economia_dica")}><span class="faixa-ritmo" class:traco={ritmos.economia} aria-hidden="true" style:--f={corEco}></span>{ritmos.economia ? t("cor.ritmo_economia", { tempo: F.tempo(ritmos.economia) }) : t("cor.economizando")}</span>{/if}
          {#if faixasSC.length}&nbsp; <span class="faixa-sc" aria-hidden="true" style:background={C.safetyCar.cor} style:opacity={C.safetyCar.forca * 2}></span>{t("cor.dist.sc")}{/if}
        </div>
      {:else if aba === "pneus"}
        <PneusVolta sc={noSC} voltas={voltasPneus} trechos={d.trechos} eventos={d.eventos} corrida={s.tipo === "corrida"} pista={s.comprimento} classe={s.classe} carro={s.carro} />
      {:else if aba === "freadas" && freadas}
        <Freadas dados={freadas} sid={s.id} classe={s.classe} carro={s.carro} inicial={curvaFreada}
          guardar={(i) => { curvaFreada = i; guardar({ curvaFreada, aba, voltaMapa, falasFiltro, voltasAbertas, piloto, modoPos, escolhidos, rivalMapa }); }} />
      {:else if aba === "transito" && transito}
        <Transito dados={transito} multiclasse={!!s.multiclasse} />
      {:else if aba === "freadas" || aba === "transito"}
        <div class="vazio" data-teste="sem-medida">{t("cor.sem_medida")}</div>
      {:else if aba === "voltas"}
        <div class="rolagem">
          <table>
      <thead><tr><th>{t("av.volta")}</th><th>{t("cor.tempo")}</th><th>S1</th><th>S2</th><th>S3</th>{#if corrida}<th>{t("av.posicao")}</th>{/if}
        {#if !outro}<th>{t("av.combustivel")}</th><th>{t("cor.vida_pneu")}</th>{/if}<th></th><th></th></tr></thead>
      <tbody>
        {#each voltasMostradas as v, i (v.n)}
          <tr class:melhor={v.n === melhorN}>
            <td>{v.n}</td>
            <td class:invalida={!v.valida}>{F.tempo(v.tempo)}</td>
            {#each [0, 1, 2] as i}<td class="muted">{F.tempo(v.setores[i])}</td>{/each}
            {#if corrida}<td>{F.pos(s.multiclasse && v.posicao_classe ? v.posicao_classe : v.posicao)}</td>{/if}

            {#if !outro}
            <td class="muted">{v.combustivel ? F.litros(v.combustivel) : "—"}</td>
            <td class="muted">{v.desgaste_medio != null ? `${Math.round((1 - v.desgaste_medio) * 100)}%` : "—"}</td>
            {/if}
            <td>

              {#if v.pit && !(i && voltasVis[i - 1].pit)}<span class="badge">{t("cor.box")}</span>{/if}
              {#if !v.valida}<span class="badge warning">{t("cor.invalida")}</span>{/if}
              {#if v.dano && !(i && voltasVis[i - 1].dano)}<span class="badge critical">{t("cor.batida")}</span>{/if}
              {#if v.n === melhorN}<span class="badge good">{t("av.melhor")}</span>{/if}
            </td>
            <td>{#if !outro && d.tracados.includes(v.n)}<button class="btn mini" class:escolhida={naComparacao(v.n)}
              title={naComparacao(v.n) ? t("cor.comparar_tirar_dica") : t("cor.comparar_ir_dica")}
              onclick={() => alternarComparacao(v.n)}>{naComparacao(v.n) ? `✓ ${t("cor.comparar_ir")}` : t("cor.comparar_ir")}</button>{/if}</td>
          </tr>
        {/each}
      </tbody>
    </table>
        </div>
        {#if !outro && comparacao.voltas.length}
          <div class="abrir-comparacao"><button class="btn" onclick={() => ir("comparar")}>{t("cor.abrir_comparacao", { n: comparacao.voltas.length })}</button></div>
        {/if}
        {#if voltasVis.length > LIMITE_VOLTAS}
          <button class="btn mini expandir" onclick={() => (voltasAbertas = !voltasAbertas)}>
            {voltasAbertas ? `${t("comum.menos")} ▲` : `${t("comum.mais", { n: voltasVis.length - LIMITE_VOLTAS })} ▼`}
          </button>
        {/if}
      {/if}
    </div>
  {/if}

  {#if !s.compactada}
    <OndeGanha {id} ordem={(d.classificacao || []).map((l) => l.nome)} inicialRival={rivalMapa} guardar={(n) => (rivalMapa = n)} abrir={(v) => { comparacao.voltas = v; ir("comparar"); }} />
  {/if}

  {#if !s.compactada && d.tracados.length}
    <div class="card" style="margin-top: 14px">
      <div class="linha-titulo">
        <h2>{t("cor.mapa_titulo")}</h2>
        <select bind:value={voltaMapa} aria-label={t("cor.volta_mapa")}>
          {#each d.tracados as n}
            {@const v = d.voltas.find((x) => x.n === n)}
            <option value={n}>{t("cor.volta_n", { n })}{v?.tempo ? ` · ${F.tempo(v.tempo)}` : ""}{n === melhorN ? ` (${t("av.melhor")})` : ""}</option>
          {/each}
        </select>
        <button class="btn" disabled={naComparacao(voltaMapa)} onclick={() => comparar(id, voltaMapa)}>
          {naComparacao(voltaMapa) ? t("cor.na_comparacao") : t("cor.comparar")}
        </button>
        {#if comparacao.voltas.length}<button class="btn" onclick={() => ir("comparar")}>{t("cor.abrir_comparacao", { n: comparacao.voltas.length })}</button>{/if}
      </div>
      <MapaPista {tracado} setores={d.voltas.find((v) => v.n === voltaMapa)?.setores} />
    </div>
  {/if}

  {#if !s.compactada}
  <div class="duas" style="margin-top: 14px">
    <div class="card">
      <h2>{t("cor.aconteceu")}</h2>
      {#if !d.eventos.length}<div class="muted">{t("cor.nada")}</div>{/if}
      <ul class="linha-tempo">
        {#each d.eventos.filter((e) => e.tipo !== "fila_sc") as e}
          <li><span class="quando num">{relogio(e.t)}</span><span class="volta muted">{t("cor.volta_min", { n: e.volta })}</span>
            <span>{nomeEvento(e.tipo)}</span> <span class="muted">{detalheEvento(e)}</span></li>
        {/each}
      </ul>
    </div>
    <div class="card">
      <div class="linha-titulo">
        <h2>{t("cor.falou", { n: d.falas.length })}</h2>
        <select bind:value={falasFiltro} aria-label={t("cor.filtro_falas")}>
          <option value="todas">{t("cor.todas")}</option><option value="urgentes">{t("cor.urgentes")}</option><option value="respostas">{t("cor.respostas")}</option>
        </select>
      </div>
      <ul class="linha-tempo falas">
        {#each falas as f}
          <li><span class="quando num">{relogio(f.t)}</span>
            <span class="prio {f.prioridade.toLowerCase()}" title={f.prioridade}></span><span>{f.texto}</span></li>
        {/each}
      </ul>
    </div>
  </div>
  {/if}
{/if}
</div>

<style>
  .dist-resumo { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 10px; margin: 4px 0 10px; }
  .dist-tile { background: var(--surface-2); border-radius: 10px; padding: 9px 12px; }
  .dist-tile .label { font-size: 12px; color: var(--text-secondary); }
  .dist-tile .value { font-size: 18px; font-weight: 600; font-variant-numeric: tabular-nums; margin-top: 2px; }
  .dist-ajuda { font-size: 12.5px; margin: 0 0 2px; }
  .dist-quem { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 10px 0 4px; }
  .quem { display: inline-flex; align-items: center; gap: 7px; padding: 5px 11px; border-radius: 999px; border: 1px solid var(--border-strong); background: var(--surface-2); color: var(--text-primary); font: inherit; font-size: 13px; }
  .quem i { width: 14px; height: 4px; border-radius: 2px; } .quem em { font-style: normal; color: var(--text-muted); } button.quem { cursor: pointer; } button.quem:hover em { color: var(--text-primary); }
  .dist-quem select { font-size: 13px; padding: 5px 9px; border-radius: 999px; }
  .dist-legenda { display: flex; flex-wrap: wrap; gap: 6px 16px; justify-content: center; }
  .dist-legenda > span { display: inline-flex; align-items: center; gap: 6px; }
  .traco-box { display: inline-block; width: 0; height: 12px; border-left: 2px dashed; margin: 0 6px -1px 4px; }
  .losango { display: inline-block; width: 7px; height: 7px; transform: rotate(45deg); vertical-align: 1px; margin: 0 2px; }
  .faixa-sc { display: inline-block; width: 14px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
  .abas-sessao { display: flex; gap: 6px; margin-top: 14px; background: var(--surface-1); border: 1px solid var(--border);
                 border-radius: 12px; padding: 5px; width: fit-content; }
  .abas-sessao button { background: none; border: 0; border-radius: 8px; padding: 8px 16px; cursor: pointer; color: var(--text-secondary);
                        display: inline-flex; gap: 8px; align-items: baseline; font-weight: 500; }
  .abas-sessao button:hover { color: var(--text-primary); background: var(--surface-2); }
  .abas-sessao button.ativa { background: var(--surface-3); color: var(--text-primary); box-shadow: inset 0 -2px 0 var(--brand); }
  .topo { display: flex; justify-content: space-between; align-items: center; margin: 14px 0 14px; gap: 20px;
          padding: 22px 26px; border-radius: var(--radius); border: 1px solid var(--border);
          background: radial-gradient(600px 260px at 100% 0%, var(--glow), transparent 65%),
                      repeating-linear-gradient(135deg, var(--stripe) 0 2px, transparent 2px 12px), var(--surface-1); }
  .topo h1 { margin: 6px 0 2px; font-size: 30px; letter-spacing: -0.01em; }
  .acoes-corrida { margin-left: auto; display: flex; gap: 8px; }
  .resultado { text-align: right; }
  .grande { font-family: var(--num); font-size: 60px; font-weight: 700; line-height: 0.95; }
  .critico { color: var(--critical); font-size: 26px; }
  .duas { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 14px; margin-top: 14px; }
  .linha-titulo { display: flex; gap: 10px; align-items: center; margin-bottom: 8px; flex-wrap: wrap; }
  .linha-titulo h2 { margin: 0; margin-right: auto; }
  .legenda-mini { font-size: 12px; margin-top: 4px; }
  .modo-pos { display: flex; gap: 6px; margin: 4px 0 10px; flex-wrap: wrap; }
  .modo-pos .btn.ativo { border-color: var(--accent, #3987e5); color: var(--accent, #3987e5); }
  .escolher-pos { display: flex; gap: 6px; flex-wrap: wrap; margin-bottom: 10px; }
  .chip { font-size: 12px; padding: 3px 9px; border-radius: 999px; border: 1px solid var(--border); background: none;
    color: var(--text2); cursor: pointer; }
  .chip.on { font-weight: 600; }
  .faixa-chuva.molhada { background: repeating-linear-gradient(135deg, var(--text-secondary, #8a8f98) 0 1.5px, transparent 1.5px 4px); opacity: 0.6; }
  .faixa-chuva { display: inline-block; width: 14px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px;
    background: var(--text-secondary, #8a8f98); opacity: .35; }
  .faixa-ritmo { display: inline-block; position: relative; width: 22px; height: 12px; border-radius: 2px; margin-right: 5px; vertical-align: -2px;
    background: color-mix(in srgb, var(--f) 30%, transparent); }
  .faixa-ritmo.traco::after { content: ""; position: absolute; inset: 5px 2px auto; border-top: 2px dashed var(--text-primary); opacity: .45; }
  .compactada { margin-top: 14px; font-size: 13px; }
  .tracejado { display: inline-block; width: 18px; vertical-align: middle; border-top: 2px dashed var(--text-primary);
               opacity: .45; margin-right: 2px; }
  .filtro-piloto { margin-left: auto; display: flex; gap: 6px; align-items: center; font-size: 13px; color: var(--text-secondary); }
  .filtro-piloto select { max-width: 200px; }
  .vazio-piloto { padding: 16px 0; }
  tr.melhor td { background: color-mix(in srgb, var(--good) 8%, transparent); }
  td.invalida { color: var(--warning-text); text-decoration: line-through; }
  .btn.mini { padding: 2px 8px; font-size: 12px; }
  .linha-tempo { list-style: none; margin: 0; padding: 0; max-height: 380px; overflow: auto; }
  .linha-tempo li { display: flex; gap: 10px; padding: 6px 0; border-bottom: 1px solid var(--grid); align-items: baseline; }
  .quando { color: var(--text-muted); min-width: 44px; }
  .volta { min-width: 30px; }
  .prio { width: 8px; height: 8px; border-radius: 50%; flex: none; background: var(--text-muted); align-self: center; }
  .prio.emergencia { background: var(--critical); }
  .prio.alta { background: var(--warning); }
  .seletor { display: inline-flex; flex-wrap: wrap; background: var(--surface-2); border: 1px solid var(--border);
             border-radius: 9px; padding: 3px; }
  .seletor button { background: none; border: 0; padding: 7px 14px; border-radius: 7px; cursor: pointer;
                    color: var(--text-secondary); font-size: 13px; }
  .seletor button.ativa { background: var(--surface-3); color: var(--text-primary); box-shadow: inset 0 -2px 0 var(--brand); }
  .rolagem { overflow-x: auto; }
  .rolagem th, .rolagem td { text-align: center; }
  .expandir { display: block; margin: 10px auto 2px; }
  .abrir-comparacao { display: flex; justify-content: flex-end; margin-top: 10px; }
  .btn.mini.escolhida { color: #fff; background: var(--brand); border-color: var(--brand); }
  .resumo summary { display: flex; align-items: center; gap: 10px; cursor: pointer; list-style: none; }
  .resumo summary::-webkit-details-marker { display: none; }
  .resumo summary h2 { margin: 0; }
  .resumo summary h2::before { content: "▸"; display: inline-block; margin-right: 8px; transition: transform .15s; color: var(--text-muted); }
  .resumo[open] summary h2::before { transform: rotate(90deg); }
  .resumo summary { justify-content: space-between; }
  .botao-resumo { padding: 6px 14px; border-radius: 9px; border: 1px solid var(--border); background: var(--surface-2);
    color: var(--text-primary); font-size: 13px; font-weight: 600; }
  .resumo summary:hover .botao-resumo { background: var(--surface-3); }
  .resumo[open] ul { margin-top: 12px; }
  .resumo ul { list-style: none; margin: 0; padding: 0; display: grid; gap: 10px; }
  .resumo li { display: grid; grid-template-columns: 130px 1fr; gap: 12px; align-items: baseline; font-size: 14px; line-height: 1.45; color: var(--text-primary); }
  .resumo li b { font-size: 12px; text-transform: uppercase; letter-spacing: .04em; color: var(--text-muted); font-weight: 600; }
</style>
