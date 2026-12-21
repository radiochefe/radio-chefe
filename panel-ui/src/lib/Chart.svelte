<script>

  import { onMount } from "svelte";
  import * as echarts from "echarts/core";
  import { LineChart, BarChart, ScatterChart } from "echarts/charts";
  import { GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent,
    MarkPointComponent, VisualMapComponent, DataZoomComponent, AxisPointerComponent, TitleComponent } from "echarts/components";
  import { CanvasRenderer } from "echarts/renderers";

  echarts.use([LineChart, BarChart, ScatterChart, GridComponent, TooltipComponent, LegendComponent,
    MarkLineComponent, MarkAreaComponent, MarkPointComponent, VisualMapComponent, DataZoomComponent,
    AxisPointerComponent, TitleComponent, CanvasRenderer]);

  let { option, height = 280, onclick = null, onzoom = null, pronto = null } = $props();
  let el;
  let chart;

  onMount(() => {
    chart = echarts.init(el, null, { renderer: "canvas" });
    el.grafico = chart;
    pronto?.(chart);
    if (onclick) chart.on("click", (p) => onclick(p));

    let espera;
    if (onzoom) chart.on("datazoom", () => {
      clearTimeout(espera);
      espera = setTimeout(() => {
        const z = chart?.getOption().dataZoom?.[0];
        if (z) onzoom([z.startValue, z.endValue]);
      }, 120);
    });
    const ro = new ResizeObserver(() => chart && chart.resize());
    ro.observe(el);
    return () => {
      clearTimeout(espera);
      ro.disconnect();
      chart.dispose();
      chart = null;
    };
  });

  $effect(() => {
    if (chart && option) chart.setOption(option, true);
  });
</script>

<div bind:this={el} data-grafico style="width: 100%; height: {height}px"></div>
