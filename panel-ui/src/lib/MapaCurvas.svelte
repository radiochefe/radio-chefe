<script>

  import { t, lingua } from "./i18n.svelte.js";
  import { desenharMapa, gruposDeCurvas, nomeCurva } from "./curvas.js";

  let { mapa } = $props();
  let acesa = $state(null);
  const d = $derived(desenharMapa(mapa));
  const grupos = $derived(gruposDeCurvas(mapa.curvas));
  const ingles = $derived(lingua.atual !== "pt-BR");
  const linha = (pts) => pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const trecho = $derived(acesa ? d.pts.filter((p) => p.m >= acesa.inicio && p.m <= acesa.fim) : []);
  const doGrupo = (n) => grupos.find((g) => g.ns.includes(n));

  const chegada = $derived.by(() => {
    const a = d.pts[0], b = d.pts[Math.min(3, d.pts.length - 1)];
    const graus = (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI;
    return { x: a.x, y: a.y, graus };
  });
</script>

<div class="mapa-curvas">
  <svg viewBox="0 0 {d.largura} {d.altura}" role="img" aria-label={t("mc.titulo")}>
    <polygon points={linha(d.pts)} class="pista" />
    <polygon points={linha(d.pts)} class="miolo" />
    {#if trecho.length}<polyline points={linha(trecho)} class="trecho" />{/if}
    <g transform="translate({chegada.x} {chegada.y}) rotate({chegada.graus})">
      <line x1="0" y1="-17" x2="0" y2="17" class="chegada" />
      <path d="M 14 -30 h 34 m -10 -7 l 10 7 l -10 7" class="seta" />
    </g>
    {#each d.curvas as c (c.n)}
      {@const g = doGrupo(c.n)}
      <g class="numero" class:acesa={g === acesa} role="presentation"
        onmouseenter={() => (acesa = g)} onmouseleave={() => (acesa = null)}>
        <line x1={c.px} y1={c.py} x2={c.x} y2={c.y} />
        <circle cx={c.x} cy={c.y} r="19" />
        <text x={c.x} y={c.y} dy="0.36em">{c.n}</text>
        <title>{nomeCurva(g, ingles)}</title>
      </g>
    {/each}
  </svg>
  {#if grupos.length}
    <ol class:duas={grupos.length > 18} style="--linhas: {Math.ceil(grupos.length / 2)}">
      {#each grupos as g (g.inicio)}
        <li class:acesa={g === acesa} onmouseenter={() => (acesa = g)} onmouseleave={() => (acesa = null)}>
          <span class="ns">{#each g.ns as n}<b>{n}</b>{/each}</span>{nomeCurva(g, ingles)}</li>
      {/each}
    </ol>
  {:else}
    <div class="muted">{t("mc.sem_curvas")}</div>
  {/if}
</div>

<style>
  .mapa-curvas { display: grid; grid-template-columns: minmax(0, 1fr) minmax(200px, 270px); gap: 28px; align-items: center; }
  svg { width: 100%; max-height: 560px; display: block; }
  .pista { fill: none; stroke: var(--axis); stroke-width: 17; stroke-linejoin: round; }
  .miolo { fill: none; stroke: var(--text-primary); stroke-width: 9; stroke-linejoin: round; }
  .trecho { fill: none; stroke: var(--brand); stroke-width: 13; stroke-linejoin: round; stroke-linecap: round; }
  .chegada { stroke: var(--brand); stroke-width: 7; }
  .seta { fill: none; stroke: var(--text-muted); stroke-width: 4; stroke-linecap: round; stroke-linejoin: round; }
  .numero { cursor: default; }
  .numero line { stroke: var(--text-muted); stroke-width: 2; }
  .numero circle { fill: var(--surface-3); stroke: var(--border-strong); stroke-width: 2; }
  .numero text { fill: var(--text-primary); font-size: 21px; font-weight: 700; text-anchor: middle; font-family: var(--num); }
  .numero.acesa circle { fill: var(--brand); stroke: var(--brand); }
  .numero.acesa text { fill: #fff; }
  ol { list-style: none; margin: 0; padding: 0; display: grid; gap: 1px; font-size: 13.5px; }
  ol.duas { grid-template-columns: 1fr 1fr; grid-auto-flow: column; grid-template-rows: repeat(var(--linhas), auto); font-size: 12.5px; }
  li { display: flex; align-items: center; gap: 10px; padding: 4px 8px; border-radius: 8px; cursor: default; }
  li.acesa { background: var(--surface-2); }
  .ns { display: inline-flex; gap: 3px; min-width: 50px; justify-content: flex-end; }
  .ns b { display: inline-grid; place-items: center; min-width: 22px; height: 22px; border-radius: 999px; font-size: 11.5px; line-height: 1; padding-top: 2px; box-sizing: border-box;
          background: var(--surface-3); border: 1px solid var(--border-strong); font-family: var(--num); }
  li.acesa .ns b { background: var(--brand); border-color: var(--brand); color: #fff; }
  @media (max-width: 900px) { .mapa-curvas { grid-template-columns: 1fr; } }
</style>
