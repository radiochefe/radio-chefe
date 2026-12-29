<script>

  import Chart from "./Chart.svelte";
  import { C, VELOCIDADE, tooltip, fonte } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  import { fecharVolta, semPontoMorto, preencherBuracos } from "./curvas.js";

  let { tracado, setores = null, altura = 420 } = $props();

  const limitesSetor = $derived.by(() => {
    if (!tracado || !setores || setores.length < 3 || !setores.every((s) => s > 0)) return null;
    let acc = 0;
    const tempos = [];
    for (let i = 0; i < tracado.d.length; i++) {
      const v = Math.max(tracado.v[i], 5) / 3.6;
      const passo = i ? (tracado.d[i] - tracado.d[i - 1]) * 20 : 0;
      acc += passo / v;
      tempos.push(acc);
    }
    const corte1 = setores[0], corte2 = setores[0] + setores[1];
    const i1 = tempos.findIndex((x) => x >= corte1);
    const i2 = tempos.findIndex((x) => x >= corte2);
    return i1 < 0 || i2 < 0 ? null : [i1, i2];
  });

  const option = $derived.by(() => {
    if (!tracado) return null;
    let pts = [];
    const marcha = semPontoMorto(tracado.m || []);
    for (let i = 0; i < tracado.d.length; i++) {

      const x = tracado.mx ? tracado.mx[i] : tracado.x[i], y = tracado.my ? tracado.my[i] : tracado.z[i];
      if (x == null || y == null) continue;
      pts.push([x, y, tracado.v[i], tracado.d[i] * 20, marcha[i]]);
    }
    if (!pts.length) return null;

    const unida = fecharVolta(pts, (p) => [p[0], p[1], p[3]], (p, m) => [p[0], p[1], p[2], m, p[4]]);
    const fechou = unida.length > pts.length;
    pts = preencherBuracos(unida);
    if (fechou) pts.pop();

    const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]);

    const [x0, x1, y0, y1] = tracado.caixa || [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
    const meio = Math.max(x1 - x0, y1 - y0) / 2 * 1.06;
    const cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    const vs = pts.map((p) => p[2]);
    const lado = altura - 70;

    const prox = pts[Math.min(5, pts.length - 1)];
    const horizontal = Math.abs(prox[0] - pts[0][0]) >= Math.abs(prox[1] - pts[0][1]);
    const [ladoChegada, ladoS1] = horizontal ? ["top", "bottom"] : ["left", "right"];
    const marcas = [{ coord: [pts[0][0], pts[0][1]], name: t("mp.chegada_largada"), value: t("mp.chegada"), label: { position: ladoChegada } },
      { coord: [pts[0][0], pts[0][1]], name: t("mp.setor", { n: 1 }), value: "S1", itemStyle: { color: "transparent", borderWidth: 0 }, label: { position: ladoS1 } },
      ...(limitesSetor ? limitesSetor.map((i, k) => ({ coord: [pts[i][0], pts[i][1]], name: t("mp.setor", { n: k + 2 }), value: `S${k + 2}` })) : [])];
    return {
      grid: { left: "center", top: 8, width: lado, height: lado },
      xAxis: { type: "value", min: cx - meio, max: cx + meio, show: false },
      yAxis: { type: "value", min: cy - meio, max: cy + meio, show: false },
      visualMap: {
        type: "continuous", dimension: 2, min: Math.floor(Math.min(...vs)), max: Math.ceil(Math.max(...vs)),
        inRange: { color: VELOCIDADE }, orient: "horizontal", left: "center", bottom: 4, itemHeight: 220,
        text: [t("mp.rapido"), t("mp.devagar")], textStyle: { color: C.text2, ...fonte }, calculable: false,
        formatter: (v) => `${Math.round(v)} km/h`,
      },
      tooltip: tooltip({
        trigger: "item",
        formatter: (p) => p.componentType === "markPoint" ? p.name
          : p.value[5] ? `${t("mp.da_linha", { m: Math.round(p.value[3]) })}<br>${t("mp.sem_dado")}`
          : `${t("mp.da_linha", { m: Math.round(p.value[3]) })}<br><b>${Math.round(p.value[2])} km/h</b> · ${t("mp.marcha", { n: p.value[4] })}`,
      }),
      series: [
        { type: "scatter", data: pts, symbolSize: 7, itemStyle: { borderWidth: 0 },
        markPoint: { symbol: "circle", symbolSize: 9, itemStyle: { color: "#fff", borderColor: C.axis, borderWidth: 2 },
          label: { show: true, formatter: "{c}", position: "top", color: C.text, fontSize: 11, fontWeight: 700,
            textBorderColor: C.surface, textBorderWidth: 3 },
          data: marcas } }],
    };
  });
</script>

{#if option}
  <Chart {option} height={altura} />
{:else}
  <div class="vazio">{t("mp.sem")}</div>
{/if}
