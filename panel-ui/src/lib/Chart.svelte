<script>

  import { onMount } from "svelte";
  import * as echarts from "echarts/core";
  import { LineChart, BarChart, ScatterChart } from "echarts/charts";
  import { GridComponent, TooltipComponent, LegendComponent, MarkLineComponent, MarkAreaComponent,
    MarkPointComponent, VisualMapComponent, DataZoomComponent, AxisPointerComponent } from "echarts/components";
  import { CanvasRenderer } from "echarts/renderers";

  echarts.use([LineChart, BarChart, ScatterChart, GridComponent, TooltipComponent, LegendComponent,
    MarkLineComponent, MarkAreaComponent, MarkPointComponent, VisualMapComponent, DataZoomComponent,
    AxisPointerComponent, CanvasRenderer]);

  let { option, height = 280, onclick = null } = $props();
  let el;
  let chart;

  onMount(() => {
    chart = echarts.init(el, null, { renderer: "canvas" });
    if (onclick) chart.on("click", (p) => onclick(p));
    const ro = new ResizeObserver(() => chart && chart.resize());
    ro.observe(el);
    return () => {
      ro.disconnect();
      chart.dispose();
      chart = null;
    };
  });

  $effect(() => {
    if (chart && option) chart.setOption(option, true);
  });
</script>

<div bind:this={el} style="width: 100%; height: {height}px"></div>
