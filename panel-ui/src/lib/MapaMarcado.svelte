<script>

  import { fecharVolta } from "./curvas.js";
  let { pontos, marcas = [], escolhida = null, onescolher = null, forca = null, cor = "#ef4b4b", largura = 360, altura = 290, titulo = "" } = $props();
  const M = 34;
  const p = $derived.by(() => {
    const xs = pontos.map((q) => q[0]), ys = pontos.map((q) => q[1]);
    const x0 = Math.min(...xs), x1 = Math.max(...xs), y0 = Math.min(...ys), y1 = Math.max(...ys);
    const k = Math.min((largura - 2 * M) / (x1 - x0 || 1), (altura - 2 * M) / (y1 - y0 || 1));
    const ox = (largura - (x1 - x0) * k) / 2, oy = (altura - (y1 - y0) * k) / 2;
    return fecharVolta(pontos, (q) => q, ([x, y], m) => [x, y, m]).map((q) => [ox + (q[0] - x0) * k, oy + (y1 - q[1]) * k, q[2]]);
  });
  const linha = $derived(p.map((q) => `${q[0].toFixed(1)},${q[1].toFixed(1)}`).join(" "));
  const em = (m) => p.reduce((a, q) => (Math.abs(q[2] - m) < Math.abs(a[2] - m) ? q : a), p[0]);

  const postas = $derived.by(() => {
    const pos = marcas.map((x) => ({ ...x, xy: em(x.m) }));
    const nomes = [];
    return pos.map((x) => {
      const [cx, cy] = x.xy, tam = (x.nome || "").length * 6.6, r = x.r + 6;
      const lados = [[cx + r, cy + 4, "start"], [cx - r, cy + 4, "end"], [cx, cy - r - 2, "middle"], [cx, cy + r + 10, "middle"],
        [cx + r - 3, cy - r + 1, "start"], [cx - r + 3, cy - r + 1, "end"], [cx + r - 3, cy + r + 8, "start"], [cx - r + 3, cy + r + 8, "end"]];
      const esq = ([tx, , a]) => (a === "start" ? tx : a === "end" ? tx - tam : tx - tam / 2);
      const custo = (l) => {
        const ty = l[1], e = esq(l);
        const dentro = (qx, qy, f) => qx > e - f && qx < e + tam + f && qy > ty - 11 - f && qy < ty + 3 + f;
        return p.filter((q) => dentro(q[0], q[1], 4)).length + 40 * pos.filter((o) => o !== x && dentro(o.xy[0], o.xy[1], o.r)).length
          + 60 * nomes.filter(([e2, y2, t2]) => e < e2 + t2 + 4 && e2 < e + tam + 4 && Math.abs(ty - y2) < 13).length
          + (e < 0 || e + tam > largura || ty < 12 || ty > altura - 2 ? 60 : 0);
      };
      const rot = lados.reduce((a, b) => (custo(b) < custo(a) ? b : a));
      if (x.nome) nomes.push([esq(rot), rot[1], tam]);
      return { ...x, rot };
    });
  });
  const tecla = (e, i) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onescolher?.(i); } };
</script>

<svg viewBox="0 0 {largura} {altura}" style:max-width="{largura}px" role="group" aria-label={titulo}>
  <polyline points={linha} class="pista" />
  {#if forca}
    {#each p.slice(1) as q, i (i)}
      {@const f = forca(q[2])}
      {#if f > 0.12}<line x1={p[i][0]} y1={p[i][1]} x2={q[0]} y2={q[1]} stroke={cor} stroke-opacity={0.25 + 0.75 * f} class="trecho" />{/if}
    {/each}
  {/if}
  {#each postas as x, i (i)}
    {#if onescolher}
      <g class="marca" role="button" tabindex="0" aria-pressed={escolhida === i} aria-label={x.dica || x.nome} data-teste="curva-freada"
        onclick={() => onescolher(i)} onkeydown={(e) => tecla(e, i)}>
        <circle cx={x.xy[0]} cy={x.xy[1]} r={x.r} fill={x.cor} class:escolhida={escolhida === i} />
        <text x={x.xy[0]} y={x.xy[1] + 4.5} text-anchor="middle" class="n">{x.texto}</text>
        {#if x.nome}<text x={x.rot[0]} y={x.rot[1]} text-anchor={x.rot[2]} class="nome">{x.nome}</text>{/if}
      </g>
    {:else}
      <circle cx={x.xy[0]} cy={x.xy[1]} r={x.r} class="so-numero" /><text x={x.xy[0]} y={x.xy[1] + 4} text-anchor="middle" class="num">{x.texto}</text>
    {/if}
  {/each}
</svg>

<style>
  svg { display: block; width: 100%; height: auto; }
  .pista { fill: none; stroke: var(--text-muted); stroke-opacity: 0.5; stroke-width: 7; stroke-linejoin: round; stroke-linecap: round; }
  .trecho { stroke-width: 7; stroke-linecap: round; }
  .marca { cursor: pointer; outline: none; }
  .marca circle { stroke: var(--surface-1); stroke-width: 1.5; }
  .marca circle.escolhida { stroke: var(--text-primary); stroke-width: 3; }
  .marca:hover circle, .marca:focus-visible circle { stroke: var(--text-primary); stroke-width: 3; }
  .n { fill: #fff; font-size: 13px; font-weight: 700; pointer-events: none; }
  .nome { fill: var(--text-primary); font-size: 12px; paint-order: stroke; stroke: var(--surface-1); stroke-width: 3px; }
  .so-numero { fill: var(--surface-3); stroke: var(--text-muted); }
  .num { fill: var(--text-primary); font-size: 10.5px; }
</style>
