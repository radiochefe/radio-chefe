<script>

  import { t, lingua } from "./i18n.svelte.js";
  import * as F from "./fmt.js";
  import { MUITAS, desenharMapa, gruposDeCurvas, nomeCurva, noSetor, numeros } from "./curvas.js";

  let { mapa, setores = null, tempos = null } = $props();
  let mouse = $state(null), fixa = $state(null);
  const grupos = $derived(gruposDeCurvas(mapa.curvas));
  const ingles = $derived(lingua.atual !== "pt-BR");
  const linha = (pts) => pts.map((p) => `${p.x.toFixed(1)},${p.y.toFixed(1)}`).join(" ");
  const acesa = $derived(mouse || fixa);

  const muitas = $derived(mapa.curvas.length > MUITAS);
  const extra = $derived(muitas ? mapa.curvas.find((c) => `c${c.inicio}` === acesa) : null);
  const d = $derived(desenharMapa(mapa, { setores: setores || [], extra }));
  let lista = $state(null);
  $effect(() => {
    const li = fixa && muitas && lista?.querySelector('[aria-pressed="true"]');
    if (!li) return;
    const a = li.getBoundingClientRect(), b = lista.getBoundingClientRect();
    if (a.top < b.top || a.bottom > b.bottom) lista.scrollTop += a.top - b.top - b.height / 2;
  });
  const partes = $derived([...grupos.map((g) => ({ id: `c${g.inicio}`, de: g.inicio, ate: g.fim })),
    ...(setores || []).map(([de, ate], i) => ({ id: `s${i + 1}`, de, ate }))]);
  const trecho = $derived.by(() => {
    const p = partes.find((x) => x.id === acesa);
    return p ? d.pts.filter((q) => q.m >= p.de && q.m <= p.ate) : [];
  });

  const setorAceso = $derived(setores && /^s\d/.test(acesa || "") ? setores[Number(acesa[1]) - 1] : null);
  const curvaAcesa = (g) => acesa === `c${g.inicio}` || (setorAceso != null && noSetor(g, setorAceso));
  const doGrupo = (c) => grupos.find((g) => g.nome === c.nome && c.inicio >= g.inicio && c.fim <= g.fim);

  let filtro = $state(null);
  const visiveis = $derived(muitas && setores && filtro != null ? grupos.filter((g) => noSetor(g, setores[filtro])) : grupos);
  function filtrar(i) {
    filtro = i;
    fixa = i == null ? null : `s${i + 1}`;
    if (lista) lista.scrollTop = 0;
  }
  function clicar(id) {
    const igual = fixa === id;
    if (muitas && /^s\d$/.test(id)) return filtrar(igual ? null : Number(id[1]) - 1);
    fixa = igual ? null : id;
    if (fixa && !visiveis.some((g) => `c${g.inicio}` === fixa)) filtro = null;
  }
  const teclar = (ev, id) => { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); clicar(id); } };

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
    {#each d.curvas as c (c.c.inicio)}
      {@const g = doGrupo(c.c)}
      {@const id = `c${g.inicio}`}
      <g class="numero" class:acesa={curvaAcesa(g)} role="button" tabindex="-1" aria-label={nomeCurva(g, ingles)}
        onclick={() => clicar(id)} onkeydown={(ev) => teclar(ev, id)} onmouseenter={() => (mouse = id)} onmouseleave={() => (mouse = null)}>
        <line x1={c.px} y1={c.py} x2={c.x} y2={c.y} />
        <circle cx={c.x} cy={c.y} r="19" />
        <text x={c.x} y={c.y} dy="0.36em">{c.n}</text>
        <title>{nomeCurva(g, ingles)}</title>
      </g>
    {/each}
    {#each d.setores as s (s.n)}
      {@const id = `s${s.n}`}
      <g class="setor" class:acesa={id === acesa} role="button" tabindex="-1" aria-label={t("mp.setor", { n: s.n })}
        onclick={() => clicar(id)} onkeydown={(ev) => teclar(ev, id)} onmouseenter={() => (mouse = id)} onmouseleave={() => (mouse = null)}>
        {#if s.n > 1}<line x1="0" y1="-17" x2="0" y2="17" transform="translate({s.px} {s.py}) rotate({s.graus})" />{/if}
        <rect x={s.x - 22} y={s.y - 16} width="44" height="32" rx="8" />
        <text x={s.x} y={s.y} dy="0.36em">S{s.n}</text>
        <title>{t("mp.setor", { n: s.n })}</title>
      </g>
    {/each}
  </svg>
  <div class="legenda">
  {#if grupos.length}
    <div class="rot">{t("mc.curvas")}</div>
    {#if muitas && setores}
      <div class="filtro" role="group" aria-label={t("mc.setores")}>
        {#each [null, 0, 1, 2] as i}
          <button class:ativo={filtro === i} aria-pressed={filtro === i} onclick={() => filtrar(i)}>{i == null ? t("mc.todas") : `S${i + 1}`}</button>
        {/each}
      </div>
    {/if}
    <ol bind:this={lista} class:duas={!muitas && grupos.length > 18} class:rola={muitas} style="--linhas: {Math.ceil(grupos.length / 2)}">
      {#each visiveis as g (g.inicio)}
        {@const id = `c${g.inicio}`}
        <li><button class:acesa={curvaAcesa(g)} aria-pressed={id === fixa} onclick={() => clicar(id)}
          onmouseenter={() => (mouse = id)} onmouseleave={() => (mouse = null)}>
          <b>{numeros(g)}</b>{nomeCurva(g, ingles)}</button></li>
      {/each}
    </ol>
  {:else}
    <div class="muted">{t("mc.sem_curvas")}</div>
  {/if}
  {#if setores}
    <div class="rot setores">{t("mc.setores")}{#if tempos}<span>{t("mc.da_melhor")}</span>{/if}</div>
    <ol>
      {#each setores as s, i}
        {@const id = `s${i + 1}`}
        <li><button class:acesa={id === acesa} aria-pressed={id === fixa} onclick={() => clicar(id)}
          onmouseenter={() => (mouse = id)} onmouseleave={() => (mouse = null)}>
          <b class="s">S{i + 1}</b>{#if tempos}<span class="digitos">{F.tempo(tempos[i])}</span>{/if}<small>{F.numero(Math.round(s[1] - s[0]))} m</small></button></li>
      {/each}
    </ol>
  {/if}
  </div>
</div>

<style>
  .mapa-curvas { display: grid; grid-template-columns: minmax(0, 1fr) minmax(220px, 300px); gap: 28px; align-items: center; }
  svg { width: 100%; max-height: 560px; display: block; }
  .pista { fill: none; stroke: var(--axis); stroke-width: 17; stroke-linejoin: round; }
  .miolo { fill: none; stroke: var(--text-primary); stroke-width: 9; stroke-linejoin: round; }
  .trecho { fill: none; stroke: var(--brand); stroke-width: 13; stroke-linejoin: round; stroke-linecap: round; }
  .chegada { stroke: var(--brand); stroke-width: 7; }
  .seta { fill: none; stroke: var(--text-muted); stroke-width: 4; stroke-linecap: round; stroke-linejoin: round; }
  .numero, .setor { cursor: pointer; outline: none; }
  .numero line { stroke: var(--text-muted); stroke-width: 2; }
  .numero circle { fill: var(--surface-3); stroke: var(--border-strong); stroke-width: 2; }
  .numero text { fill: var(--text-primary); font-size: 21px; font-weight: 700; text-anchor: middle; font-family: var(--num); }
  .numero.acesa circle { fill: var(--brand); stroke: var(--brand); }
  .numero.acesa text { fill: #fff; }
  .setor line { stroke: var(--brand); stroke-width: 7; }
  .setor rect { fill: var(--surface-1); stroke: var(--brand); stroke-width: 2.5; }
  .setor text { fill: var(--text-primary); font-size: 20px; font-weight: 700; text-anchor: middle; font-family: var(--num); }
  .setor.acesa rect { fill: var(--brand); }
  .setor.acesa text { fill: #fff; }
  .legenda { border: 1px solid var(--border-strong); border-radius: 12px; background: var(--surface-2); padding: 12px 10px; }
  .rot { font-size: 11px; text-transform: uppercase; letter-spacing: 0.08em; color: var(--text-muted); font-weight: 600; padding: 0 8px 6px; }
  .rot.setores { margin-top: 10px; padding-top: 12px; border-top: 1px solid var(--border); }
  .rot span { text-transform: none; letter-spacing: 0; font-weight: 400; margin-left: 6px; }
  ol { list-style: none; margin: 0; padding: 0; display: grid; gap: 1px; font-size: 13.5px; }
  ol.duas { grid-template-columns: 1fr 1fr; grid-auto-flow: column; grid-template-rows: repeat(var(--linhas), auto); font-size: 12.5px; }
  li button { display: flex; align-items: center; gap: 10px; width: 100%; padding: 4px 8px; border: 0; border-radius: 8px; background: none;
              color: var(--text-primary); font: inherit; text-align: left; cursor: pointer; }
  li button.acesa { background: var(--surface-3); }
  li b { display: inline-grid; place-items: center; min-width: 46px; height: 22px; border-radius: 999px; font-size: 12px; line-height: 1;
         padding: 2px 6px 0; box-sizing: border-box; background: var(--surface-3); border: 1px solid var(--border-strong); font-family: var(--num); }
  li b.s { border-color: var(--brand); border-radius: 7px; }
  li button.acesa b { background: var(--brand); border-color: var(--brand); color: #fff; }
  li .digitos { padding-top: 3px; }
  li small { margin-left: auto; color: var(--text-muted); font-size: 12px; }
  ol.duas b { min-width: 34px; }
  .filtro { display: flex; gap: 4px; padding: 0 8px 10px; }
  .filtro button { flex: 1; padding: 5px 0 4px; border: 1px solid var(--border-strong); border-radius: 8px; background: none; cursor: pointer;
                   color: var(--text-secondary); font: inherit; font-size: 12.5px; font-weight: 600; }
  .filtro button:hover { color: var(--text-primary); }
  .filtro button.ativo { background: var(--brand); border-color: var(--brand); color: #fff; }
  ol.rola { height: 330px; align-content: start; overflow-y: auto; scrollbar-gutter: stable; }
  ol.rola b { flex: none; min-width: 58px; }
  @media (max-width: 900px) { .mapa-curvas { grid-template-columns: 1fr; } }
</style>
