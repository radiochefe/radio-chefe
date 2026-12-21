<script>

  import Chart from "./Chart.svelte";
  import { C, eixoX, eixoY, grade } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  import { posicaoNaVolta, maisPerto, sobrenome } from "./posicoes.js";

  let { todos, lista, areas = undefined, height = 400 } = $props();

  let sobre = $state(null);
  let dica = $state(null);
  const total = $derived(todos.length);
  const fim = $derived(Math.max(...todos.flatMap((p) => p.pts.map((x) => x[0]))));
  const naLargada = $derived(Object.fromEntries(todos.filter((p) => p.largadaGrupo).map((p) => [p.largadaGrupo, p])));
  const naChegada = $derived(Object.fromEntries(todos.map((p) => [p.chegada, p])));
  const destaque = $derived(lista.some((p) => p.nome === sobre) ? sobre : null);
  const nomeDe = (p) => (p.voce ? t("cor.voce") : sobrenome(p.nome));
  const limpo = (x) => x.replace(/[{}|]/g, "");

  const eixo = (lado, mapa) => {
    const estilos = { p: { width: 26, align: "left", color: C.muted, fontSize: 11 }, vazio: { width: 78 } };
    lista.forEach((p, i) => {
      const apagado = destaque && destaque !== p.nome;
      estilos[`n${i}`] = { width: 78, align: "left", fontSize: 11, color: apagado ? C.axis : p.cor,
        fontWeight: destaque === p.nome || p.voce ? 700 : 400 };
    });
    return eixoY({ type: "value", inverse: true, min: 1, max: total, interval: 1, position: lado,
      axisLabel: { margin: 10, rich: estilos, formatter: (v) => {
        const i = lista.findIndex((p) => p.nome === mapa[v]?.nome);
        return `{p|P${v}}${i < 0 ? "{vazio|}" : `{n${i}|${limpo(nomeDe(lista[i]))}}`}`;
      } },
      splitLine: { show: lado === "left", lineStyle: { color: C.grid, opacity: 0.5 } } });
  };
  const option = $derived({
    animation: false,
    grid: { ...grade(), left: 122, right: 122, top: 14, bottom: 40 },
    xAxis: eixoX({ type: "value", min: 0, max: fim, minInterval: 1, name: t("cor.eixo_volta"), nameLocation: "middle", nameGap: 26,
      axisLabel: { color: C.muted, formatter: (v) => (v === 0 ? t("cor.largada_curto") : v) } }),
    yAxis: [eixo("left", naLargada), eixo("right", naChegada)],
    series: lista.map((p, i) => {
      const meu = destaque === p.nome, apagado = destaque && !meu;
      return { type: "line", name: p.nome, data: p.pts, smooth: 0.2, showSymbol: false, silent: true, markArea: i ? undefined : areas,
        z: meu ? 9 : p.voce ? 5 : 3,
        lineStyle: { width: meu ? 5 : p.voce ? 4 : 2, color: p.cor, opacity: apagado ? 0.13 : p.fora ? 0.55 : 1 } };
    }),
  });

  function ligar(chart) {
    const zr = chart.getZr();
    zr.on("mousemove", ({ offsetX: x, offsetY: y }) => {
      const [vx, vy] = chart.convertFromPixel({ xAxisIndex: 0, yAxisIndex: 0 }, [x, y]);
      const px = Math.abs(chart.convertToPixel({ yAxisIndex: 0 }, 2) - chart.convertToPixel({ yAxisIndex: 0 }, 1));
      if (vx < 0 || vx > fim) {
        const p = (vx < 0 ? naLargada : naChegada)[Math.round(vy)];
        sobre = p && lista.some((q) => q.nome === p.nome) ? p.nome : null;
        dica = null;
        return;
      }
      sobre = maisPerto(lista, vx, vy, { raio: 24 / px, folga: 5 / px, atual: sobre });
      const p = lista.find((q) => q.nome === sobre), volta = Math.round(vx);
      const pos = p && posicaoNaVolta(p.pts, volta);
      dica = pos ? { x, y, volta, pos: Math.round(pos), nome: p.voce ? `${p.nome} (${t("cor.voce")})` : p.nome, cor: p.cor } : null;
    });
    zr.on("globalout", () => { sobre = null; dica = null; });
  }
</script>

<div class="posicoes" data-teste="posicoes-todos" data-destaque={destaque || ""}>
  <Chart {option} {height} pronto={ligar} />
  {#if dica}
    <div class="dica" class:esquerda={dica.x > 520} style="left:{dica.x}px; top:{dica.y}px">
      <span class="traco" style:background={dica.cor}></span><b>{dica.nome}</b><br>
      {dica.volta === 0 ? t("cor.largada_curto") : t("cor.volta_n", { n: dica.volta })}: <b>P{dica.pos}</b>
    </div>
  {/if}
</div>

<style>
  .posicoes { position: relative; }
  .dica { position: absolute; pointer-events: none; transform: translate(14px, -50%); background: var(--surface-2); color: var(--text-primary);
    border: 1px solid var(--border); border-radius: 8px; padding: 6px 10px; font-size: 12.5px; line-height: 1.5; white-space: nowrap; z-index: 2; }
  .dica.esquerda { transform: translate(calc(-100% - 14px), -50%); }
  .traco { display: inline-block; width: 12px; height: 4px; border-radius: 2px; margin-right: 6px; vertical-align: middle; }
</style>
