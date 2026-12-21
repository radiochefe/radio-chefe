<script>

  import Chart from "./Chart.svelte";
  import * as F from "./fmt.js";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  import { voltasComPneus, psi, extremos } from "./pneus.js";

  let { voltas, classe = "" } = $props();

  const formula = $derived(/^(f-|f\d|formula|indy|kart)/i.test(classe || ""));

  const lista = $derived(voltasComPneus(voltas));
  let escolhida = $state(null);
  const n = $derived(lista.some((v) => v.n === escolhida) ? escolhida : lista.at(-1)?.n);
  const volta = $derived(lista.find((v) => v.n === n));
  const pos = $derived(lista.findIndex((v) => v.n === n));
  const ext = $derived(volta ? extremos(volta.pneus) : null);

  const NOMES = ["de", "dd", "te", "td"];

  const SEM_COR = "#7d8590";
  const cor = (p) => (p[6] == null ? SEM_COR : `hsl(${Math.round((p[6] + 360) % 360)} 78% 46%)`);
  const temCor = $derived(!!volta?.pneus.some((p) => p[6] != null));
  const vidaTxt = (v) => (v == null ? "" : `${F.numero(v, { maximumFractionDigits: 0 })}%`);
  const corTexto = () => "inherit";

  const faixas = (i, p) => (i % 2 === 0 ? [p[2], p[1], p[0]] : [p[0], p[1], p[2]]);
  const grau = (v) => (v == null ? "—" : `${Math.round(v)}°`);
  const media = (p) => { const xs = [p[0], p[1], p[2]].filter((x) => x != null); return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : null; };

  const ALTURA = 64;
  const cheio = (vida) => (vida == null ? ALTURA : Math.max(0, Math.min(1, vida / 100)) * ALTURA);

  const freioMax = $derived(Math.max(1, ...lista.flatMap((v) => v.pneus.map((p) => p[5] ?? 0))));
  const brilho = (fr) => (fr == null ? 0.15 : 0.2 + 0.8 * Math.max(0, Math.min(1, fr / freioMax)));

  const LUGARES = $derived(formula
    ? { asas: [[75, 10], [75, 253]], motor: [75, 206], susp: [[57, 92], [93, 92], [57, 170], [93, 170]] }
    : { asas: [[75, 18], [75, 247]], motor: [75, 221], susp: [[63, 52], [87, 52], [63, 194], [87, 194]] });
  const corDano = (v) => (v < 1 ? "#2fb457" : v < 10 ? "#e8c61a" : v < 30 ? "#f08a24" : C.critical);
  const pecas = (d) => (d ? [
    ...(d.asas ? [] : [{ v: d.aero, xy: [75, 140], nome: t("dano.carroceria") }]),
    ...(d.asas || []).map((v, i) => ({ v, xy: LUGARES.asas[i], nome: t(formula ? `dano.asa${i}` : `dano.parte${i}`) })),
    { v: d.motor, xy: LUGARES.motor, nome: t("dano.motor") },
    ...d.susp.map((v, i) => ({ v, xy: LUGARES.susp[i], nome: t(`dano.susp${i}`) })),
  ].map((x) => ({ ...x, v: Math.round(x.v || 0) })) : []);
  const danos = $derived(pecas(volta?.danos));
  const danificadas = $derived(danos.filter((x) => x.v >= 1).sort((a, b) => b.v - a.v));

  const consertou = $derived.by(() => {
    const a = lista[pos - 1]?.danos, d = volta?.danos;
    return !!a && !!d && [[a.aero, d.aero], [a.motor, d.motor], ...a.susp.map((x, k) => [x, d.susp[k]])].some(([x, y]) => x - y >= 2);
  });
  const POS = [[0, 22], [110, 22], [0, 178], [110, 178]];

  const opVida = $derived.by(() => {
    if (lista.length < 2) return null;
    return {
      animation: false,
      grid: grade({ bottom: 62, left: 46 }),
      tooltip: tooltip({ trigger: "axis", valueFormatter: (v) => `${F.numero(v, { maximumFractionDigits: 1 })}%` }),
      legend: legenda({ top: "auto", bottom: 0 }),
      xAxis: eixoX({ type: "value", min: lista[0].n, max: lista.at(-1).n, minInterval: 1, name: t("av.volta"),
        nameLocation: "middle", nameGap: 26 }),
      yAxis: eixoY({ type: "value", scale: true, axisLabel: { color: C.muted, formatter: (v) => `${F.numero(v)}%` } }),
      series: NOMES.map((k, i) => ({
        name: t(`pneus.${k}`), type: "line", showSymbol: false, smooth: false, lineStyle: { width: 2 },
        itemStyle: { color: C.series[i] },
        data: lista.map((v) => [v.n, v.pneus[i][4]]),
        ...(i === 0 ? { markLine: { symbol: "none", silent: true, label: { show: false },
          lineStyle: { color: C.muted, type: "dashed" }, data: [{ xAxis: n }] } } : {}),
      })),
    };
  });
</script>

{#if volta}
  <div class="escolha">
    <button class="btn" disabled={pos <= 0} onclick={() => (escolhida = lista[pos - 1].n)} aria-label={t("pneus.anterior")}>‹</button>
    <strong>{t("pneus.volta", { n })}</strong>
    <button class="btn" disabled={pos >= lista.length - 1} onclick={() => (escolhida = lista[pos + 1].n)} aria-label={t("pneus.proxima")}>›</button>
    {#if lista.length > 2}
      <input type="range" min="0" max={lista.length - 1} value={pos} aria-label={t("pneus.volta", { n })}
        oninput={(e) => (escolhida = lista[+e.currentTarget.value].n)} />
    {/if}
    {#if volta.pit}<span class="etiqueta">{t("pneus.box")}</span>{/if}
  </div>

  <div class="carro" data-teste="pneus-volta">
    {#each [0, 1, 2, 3] as i}
      {@const p = volta.pneus[i]}
      <div class="info" class:direita={i % 2 === 1} style="grid-area: {['a', 'b', 'c', 'd'][i]}">
        <div class="nome">{t(`pneus.${NOMES[i]}`)}{#if ext && ext.diferenca >= 4 && ext.quente === i}<span class="marca quente">{t("pneus.mais_quente")}</span>{/if}{#if ext && ext.diferenca >= 4 && ext.frio === i}<span class="marca frio">{t("pneus.mais_frio")}</span>{/if}</div>
        <div class="media" title={t("pneus.media_t")}>{t("pneus.media")} <b style:color={corTexto()}>{grau(media(p))}</b></div>
        <div class="temps">
          <span title={t("pneus.dentro")}>{t("pneus.dentro_c")} <b>{grau(p[0])}</b></span>
          <span title={t("pneus.meio")}>{t("pneus.meio_c")} <b>{grau(p[1])}</b></span>
          <span title={t("pneus.fora")}>{t("pneus.fora_c")} <b>{grau(p[2])}</b></span>
        </div>
        <div class="linha">
          {#if p[3] != null}<span>{F.numero(psi(p[3]), { minimumFractionDigits: 1, maximumFractionDigits: 1 })} psi</span>{/if}
          {#if p[5] != null}<span class="muted">{t("pneus.freio", { v: Math.round(p[5]) })}</span>{/if}
        </div>
      </div>
    {/each}
    <svg viewBox="0 0 150 264" class="desenho" style="grid-area: m" role="img" aria-label={t("pneus.titulo")}>
      {#if formula}

        <g fill={C.surface} stroke={C.axis} stroke-width="1.6" stroke-linejoin="round">
          <path d="M40 54 L60 46 M40 54 L60 66 M110 54 L90 46 M110 54 L90 66" fill="none" stroke-width="1.4" />
          <path d="M40 210 L58 200 M40 210 L58 222 M110 210 L92 200 M110 210 L92 222" fill="none" stroke-width="1.4" />
          <path d="M6 4 H144 V12 Q75 18 6 12 Z" />
          <path d="M68 10 Q75 2 82 10 L88 92 H62 Z" />
          <path d="M62 92 Q52 104 46 120 L46 176 Q60 196 66 238 H84 Q90 196 104 176 L104 120 Q98 104 88 92 Z" />
          <ellipse cx="75" cy="122" rx="10" ry="17" fill="none" />
          <path d="M63 112 Q75 100 87 112" fill="none" stroke-width="2.4" />
          <path d="M28 246 H122 V260 H28 Z" />
          <path d="M70 238 V246 M80 238 V246" fill="none" />
        </g>
      {:else}

        <g fill={C.surface} stroke={C.axis} stroke-width="1.8" stroke-linejoin="round">
          <path d="M44 6 Q75 0 106 6 Q122 10 124 30 L126 96 Q128 132 126 168 L124 236 Q122 256 104 260 Q75 264 46 260 Q28 256 26 236 L24 168 Q22 132 24 96 L26 30 Q28 10 44 6 Z" />
          <path d="M40 82 Q75 70 110 82 L104 108 Q75 100 46 108 Z" fill="none" stroke-width="1.4" />
          <path d="M46 112 Q75 104 104 112 L104 172 Q75 178 46 172 Z" fill="none" stroke-width="1.2" />
          <path d="M46 178 Q75 184 104 178 L108 202 Q75 212 42 202 Z" fill="none" stroke-width="1.4" />
          <path d="M44 252 Q75 258 106 252" fill="none" stroke-width="1.2" />
        </g>
      {/if}
      {#each POS as [x, y], i}
        {@const h = cheio(volta.pneus[i][4])}
        <rect x={x} y={y} width="40" height={ALTURA} rx="4" fill={C.surface} />
        {#each faixas(i, volta.pneus[i]) as _, k}
          <rect x={x + k * 13.33} y={y + ALTURA - h} width="13.33" height={h} fill={cor(volta.pneus[i])} />
        {/each}
        <path d="M{x + 13.33} {y + 3} V{y + ALTURA - 3} M{x + 26.67} {y + 3} V{y + ALTURA - 3}" stroke={C.surface} stroke-width="1.2" opacity="0.7" />
        <rect x={x} y={y} width="40" height={ALTURA} rx="4" fill="none" stroke={C.axis} stroke-width="1.2" />

        {#if volta.pneus[i][4] != null}
          <text x={x + 20} y={i < 2 ? y + ALTURA + 15 : y - 7} text-anchor="middle" class="vida">{vidaTxt(volta.pneus[i][4])}<title>{t("pneus.vida", { v: Math.round(volta.pneus[i][4]) })}</title></text>
        {/if}

        {@const dx = i % 2 === 0 ? x + 43 : x - 11}
        {@const fr = volta.pneus[i][5]}
        <g>
          <title>{t("pneus.freio", { v: fr == null ? "—" : Math.round(fr) })}</title>
          <rect x={dx} y={y + 8} width="8" height="48" rx="2" fill={C.surface} stroke={C.axis} stroke-width="1" />
          <rect x={dx} y={y + 8} width="8" height="48" rx="2" fill={C.critical} fill-opacity={brilho(fr) * 0.85} />
          {#each [16, 22, 28, 34, 40, 46] as vy}
            <line x1={dx + 1.5} x2={dx + 6.5} y1={y + vy} y2={y + vy} stroke={C.surface} stroke-width="1" opacity="0.8" />
          {/each}
          <rect x={i % 2 === 0 ? dx + 4 : dx - 2} y={y + 22} width="6" height="20" rx="2" fill={C.axis} stroke={C.surface} stroke-width="1" />
        </g>
      {/each}
      {#each danos as x}
        {@const larg = x.v >= 100 ? 27 : x.v >= 10 ? 21 : 15}
        <g class="dano">
          <title>{x.nome}: {x.v}%</title>
          <rect x={x.xy[0] - larg / 2} y={x.xy[1] - 7.5} width={larg} height="15" rx="4.5" fill={C.surface} stroke={corDano(x.v)} stroke-width="1.5" />
          <text x={x.xy[0]} y={x.xy[1] + 4} text-anchor="middle" fill={corDano(x.v)}>{x.v}</text>
        </g>
      {/each}
    </svg>
  </div>

  {#if danos.length}
    <div class="danos" data-teste="danos-volta">
      <span class="titulo-danos">{t("dano.titulo")}</span>
      {#each danificadas as x}<span class="etiqueta-dano" style="--d:{corDano(x.v)}">{x.nome} <b>{x.v}%</b></span>
      {:else}<span class="etiqueta-dano" style="--d:{corDano(0)}">{t("dano.nenhum")}</span>{/each}
      {#if consertou}<span class="etiqueta">{t("dano.consertou")}</span>{/if}
    </div>
  {/if}

  <div class="muted legenda-cores"><span class="nota">{t("pneus.normal")} {t(temCor ? "pneus.cor_hud" : "pneus.sem_cor")}{danos.length ? ` ${t("dano.nota")}` : ""}</span></div>

  {#if opVida}
    <h3 class="sub-titulo">{t("pneus.vida_titulo")}</h3>
    <Chart option={opVida} height={240} onclick={(e) => (escolhida = Array.isArray(e.value) ? e.value[0] : escolhida)} />
  {/if}
{/if}

<style>
  .escolha { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
  .escolha strong { min-width: 70px; text-align: center; }
  .escolha input[type="range"] { flex: 1; min-width: 160px; max-width: 360px; accent-color: var(--accent, #3987e5); }
  .etiqueta { font-size: 12px; padding: 2px 8px; border-radius: 6px; border: 1px solid var(--border); color: var(--text2); }
  .carro { display: grid; grid-template-columns: 1fr 200px 1fr; grid-template-areas: "a m b" "c m d"; gap: 8px 18px;
    align-items: center; max-width: 760px; margin: 0 auto; }
  .desenho { width: 190px; height: 334px; justify-self: center; }
  .vida { fill: var(--text-primary); font-size: 13px; font-weight: 700; font-variant-numeric: tabular-nums; paint-order: stroke;
    stroke: var(--surface-1); stroke-width: 4px; stroke-linejoin: round; }
  .dano text { font-size: 11px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .danos { display: flex; flex-wrap: wrap; justify-content: center; align-items: center; gap: 8px; margin-top: 14px; font-size: 13px; }
  .titulo-danos { font-weight: 600; margin-right: 2px; }
  .etiqueta-dano { padding: 3px 9px; border-radius: 6px; border: 1px solid color-mix(in srgb, var(--d) 45%, transparent);
    background: color-mix(in srgb, var(--d) 12%, transparent); }
  .info { text-align: right; }
  .info.direita { text-align: left; }
  .nome { font-weight: 600; margin-bottom: 4px; }
  .temps, .linha { display: flex; gap: 10px; flex-wrap: wrap; font-size: 13px; }
  .info:not(.direita) .temps, .info:not(.direita) .linha { justify-content: flex-end; }
  .temps b, .media b { font-variant-numeric: tabular-nums; }
  .media { font-size: 14px; margin-bottom: 2px; }
  .linha { margin-top: 3px; color: var(--text2); }
  .marca { font-size: 11px; font-weight: 500; margin-left: 6px; padding: 1px 6px; border-radius: 5px; border: 1px solid var(--border); }
  .marca.quente { color: var(--warning, #fab219); }
  .marca.frio { color: #6da7ec; }
  .legenda-cores { display: flex; gap: 14px; flex-wrap: wrap; justify-content: center; font-size: 12px; margin-top: 12px; }
  .legenda-cores i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
  .legenda-cores .nota { flex-basis: 100%; text-align: center; }
  .sub-titulo { font-size: 14px; margin: 18px 0 4px; }
</style>
