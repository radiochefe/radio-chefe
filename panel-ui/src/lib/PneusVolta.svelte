<script>

  import Chart from "./Chart.svelte";
  import * as F from "./fmt.js";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  import { voltasComPneus, psi, extremos, asas } from "./pneus.js";

  let { voltas, classe = "", carro = "" } = $props();

  const formula = $derived(/^(f-|f\d|formula|indy|kart)/i.test(classe || ""));

  const asaTraseira = $derived(!formula && asas(classe, carro).traseira);
  const asaDianteira = $derived(!formula && asas(classe, carro).dianteira);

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

  const ALTURA = 86;
  const LARGO = $derived(formula ? 42 : 46);
  const cheio = (vida) => (vida == null ? ALTURA : Math.max(0, Math.min(1, vida / 100)) * ALTURA);

  const freioMax = $derived(Math.max(1, ...lista.flatMap((v) => v.pneus.map((p) => p[5] ?? 0))));
  const brilho = (fr) => (fr == null ? 0.15 : 0.2 + 0.8 * Math.max(0, Math.min(1, fr / freioMax)));

  const K = 1.35, MEIO = 101;
  const LUGARES = $derived(formula
    ? { asas: [[MEIO, -16], [MEIO, 368]], motor: [MEIO, 226], susp: [[86, 108], [116, 108], [86, 318], [116, 318]] }
    : { asas: [[MEIO, asaDianteira ? -23 : -9], [MEIO, asaTraseira ? 397 : 364]], motor: [MEIO, 192], susp: [[86, 108], [116, 108], [86, 318], [116, 318]] });

  const SUSP = $derived([[LARGO + 16, 73, 1], [186 - LARGO, 73, -1], [LARGO + 16, 283, 1], [186 - LARGO, 283, -1]]);
  const danoSusp = (i) => Math.round(volta?.danos?.susp?.[i] || 0);
  const corSusp = (i) => (danoSusp(i) >= 1 ? corDano(danoSusp(i)) : C.muted);
  const textoSusp = (i) => t(danoSusp(i) ? "dano.dica" : "dano.dica_ok", { nome: t(`dano.susp${i}`), v: danoSusp(i) });
  const corDano = (v) => (v < 1 ? "#2fb457" : v < 10 ? "#e8c61a" : v < 40 ? "#f08a24" : C.critical);
  const pecas = (d) => (d ? [
    ...(d.asas ? [] : [{ v: d.aero, nome: t("dano.carroceria") }]),
    ...(d.asas || []).map((v, i) => ({ v, xy: LUGARES.asas[i], nome: t(formula || (i ? asaTraseira : asaDianteira) ? `dano.asa${i}` : `dano.parte${i}`) })),
    { v: d.motor, xy: [LUGARES.motor[0] + 13, LUGARES.motor[1]], nome: t("dano.motor"), motor: true },
    ...d.susp.map((v, i) => ({ v, xy: LUGARES.susp[i], nome: t(`dano.susp${i}`) })),
  ].map((x) => ({ ...x, v: Math.round(x.v || 0) })) : []);
  const danos = $derived(pecas(volta?.danos));

  const danoAsa = (i) => volta?.danos?.asas?.[i] || 0;
  const tinta = (i) => (danoAsa(i) >= 1 ? corDano(danoAsa(i)) : C.muted);

  let dica = $state(null);
  let quadro = $state(null);
  const mostrar = (texto) => ({
    onpointerenter: (e) => mover(e, texto), onpointermove: (e) => mover(e, texto), onpointerleave: () => (dica = null),
  });
  const mover = (e, texto) => {
    const r = quadro.getBoundingClientRect();
    dica = { x: e.clientX - r.left, y: e.clientY - r.top, texto };
  };
  const textoPneu = (i, p) => [t(`pneus.nome_${NOMES[i]}`), media(p) == null ? "" : grau(media(p)),
    p[4] == null ? "" : t("pneus.vida", { v: Math.round(p[4]) })].filter(Boolean).join(" · ");
  const textoFreio = (i, p) => [t(`pneus.freio_${NOMES[i]}`), p[5] == null ? "" : grau(p[5])].filter(Boolean).join(" · ");
  const danificadas = $derived(danos.filter((x) => x.v >= 1).sort((a, b) => b.v - a.v));

  const consertou = $derived.by(() => {
    const a = lista[pos - 1]?.danos, d = volta?.danos;
    return !!a && !!d && [[a.aero, d.aero], [a.motor, d.motor], ...a.susp.map((x, k) => [x, d.susp[k]])].some(([x, y]) => x - y >= 2);
  });
  const POS = $derived([[0, 30], [202 - LARGO, 30], [0, 240], [202 - LARGO, 240]]);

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
    {#if volta.aberta}<span class="etiqueta">{t("pneus.abandono")}</span>{/if}
  </div>

  <div class="carro" data-teste="pneus-volta" bind:this={quadro}>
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
        </div>
      </div>
    {/each}
    <svg viewBox={formula ? "-4 -28 210 408" : "-4 -34 210 442"} class="desenho" class:fechado={!formula} style="grid-area: m" role="img" aria-label={t("pneus.titulo")}>
      {#if formula}

        <g transform="scale({K})" fill={C.surface} stroke={C.axis} stroke-width="1.3" stroke-linejoin="round">
          <path d="M69 8 Q75 1 81 8 L84 44 L88 92 H62 L66 44 Z" />
          <path d="M62 92 Q52 104 47 120 L46 164 Q50 186 64 204 L68 244 H82 L86 204 Q100 186 104 164 L103 120 Q98 104 88 92 Z" />
          <path d="M50 124 Q54 112 61 106 V130 Q54 133 49 141 Z M100 124 Q96 112 89 106 V130 Q96 133 101 141 Z" fill="none" stroke-width="1" />
          <path d="M75 98 Q86 102 86 120 Q86 136 75 140 Q64 136 64 120 Q64 102 75 98 Z" fill="none" stroke-width="1.1" />
          <circle cx="75" cy="122" r="6" fill="none" stroke-width="1.1" />
          <path d="M75 98 V109 M66 128 Q64 109 75 109 Q86 109 84 128" fill="none" stroke-width="2.1" />
        </g>

        <g transform="scale({K})" data-teste="asa-dianteira" fill={tinta(0)} fill-opacity="0.28" stroke={tinta(0)} stroke-width="1.2"
          stroke-linejoin="round" stroke-dasharray={danoAsa(0) >= 100 ? "4 3" : null}>
          <path d="M18 8 Q46 -3 75 -3 Q104 -3 132 8 V18 Q108 9 90 9 H60 Q42 9 18 18 Z" />
          <path d="M18 13 Q46 3 75 3 Q104 3 132 13" fill="none" stroke-width="0.9" />
          <path d="M13.5 4 H18 V21 H13.5 Z M132 4 H136.5 V21 H132 Z" />
        </g>

        <g transform="scale({K})" data-teste="asa-traseira" fill={tinta(1)} fill-opacity="0.28" stroke={tinta(1)} stroke-width="1.2"
          stroke-linejoin="round" stroke-dasharray={danoAsa(1) >= 100 ? "4 3" : null}>
          <path d="M75 238 V248" fill="none" stroke-width="2.2" />
          <path d="M32 248 H118 V261 H32 Z" />
          <path d="M32 256.5 H118" fill="none" stroke-width="0.9" />
          <path d="M28 243 H32 V264 H28 Z M118 243 H122 V264 H118 Z" />
        </g>
      {:else}

        <g transform="scale({K})" fill={C.surface} stroke={C.axis} stroke-width="1.4" stroke-linejoin="round">
          <path d="M44 6 Q75 0 106 6 Q122 10 124 30 L126 96 Q128 132 126 168 L124 236 Q122 256 104 260 Q75 264 46 260 Q28 256 26 236 L24 168 Q22 132 24 96 L26 30 Q28 10 44 6 Z" />
          <path d="M40 82 Q75 70 110 82 L104 108 Q75 100 46 108 Z" fill="none" stroke-width="1.4" />
          <path d="M46 112 Q75 104 104 112 L104 172 Q75 178 46 172 Z" fill="none" stroke-width="1.2" />
          <path d="M46 176 Q75 181 104 176 L105 184 Q75 191 45 184 Z" fill="none" stroke-width="1.4" />
          <path d="M44 252 Q75 258 106 252" fill="none" stroke-width="1" />
        </g>
        {#if asaDianteira}

          <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round" stroke-linecap="round"
            stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity={danoAsa(0) >= 1 ? 0.3 : 0.32}>
            <path d="M19 20 Q22 2 45 -3 Q75 -9 105 -3 Q128 2 131 20 L125 20 Q121 9 104 5 Q75 0 46 5 Q29 9 25 20 Z" />
          </g>
        {/if}
        {#if asaTraseira}

          <g transform="scale({K})" data-teste="asa-traseira" fill={C.surface} stroke={tinta(1)} stroke-width="1.4" stroke-linejoin="round"
            stroke-dasharray={danoAsa(1) >= 100 ? "5 4" : null}>
            <path d="M54 248 V268 M96 248 V268" fill="none" stroke-width="2.4" />
            <path d="M20 266 H130 V282 H20 Z" fill={tinta(1)} fill-opacity={danoAsa(1) >= 1 ? 0.24 : 0.28} />
            <path d="M20 278 H130" fill="none" stroke-width="1" />
            <path d="M15 261 H20 V285 H15 Z M130 261 H135 V285 H130 Z" />
          </g>
        {/if}
      {/if}
      {#each SUSP as [x, y, lado], i}
        <g class="toca" data-teste="suspensao" role="img" aria-label={textoSusp(i)} {...mostrar(textoSusp(i))}
          transform="translate({x} {y}) scale({lado} 1)" stroke={corSusp(i)} fill="none" stroke-linecap="round" stroke-linejoin="round">
          {#if formula}

            <g fill={corSusp(i)} fill-opacity="0.35" stroke-width="1.4">
              <path d="M0 -5 Q17 -10 31 -25 V-15 Q17 -4 0 -1 Z" />
              <path d="M0 5 Q17 10 31 25 V15 Q17 4 0 1 Z" />
            </g>
            <path d="M1 0 H30" stroke-width="2.6" />
            <circle cx="31" cy="0" r="2.6" fill={C.surface} stroke-width="1.6" />
          {:else}

            <path d="M2 6 L22 17 H32" stroke-width="3" />
            <path d="M2 0 H32" stroke-width="5.4" />
            <g transform="translate(8 -4) rotate(28)">
              <path d="M0 0 V-34" stroke-width="5" stroke-opacity="0.45" />
              <path d="M-5.5 -8 H5.5 M-5.5 -28 H5.5" stroke-width="3.2" />
              <path d="M-5.5 -11.5 L5.5 -14 M-5.5 -16 L5.5 -18.5 M-5.5 -20.5 L5.5 -23" stroke-width="2.6" />
              <circle r="3" fill={C.surface} stroke-width="2.2" /><circle cy="-35" r="3" fill={C.surface} stroke-width="2.2" />
            </g>
          {/if}
          <rect x="-2.5" y="-9" width="5" height="18" rx="1.8" fill={corSusp(i)} stroke="none" />
          <rect x="-2" y="-36" width="34" height="58" fill="transparent" stroke="none" />
        </g>
      {/each}
      {#each POS as [x, y], i}
        {@const h = cheio(volta.pneus[i][4])}
        <rect x={x} y={y} width={LARGO} height={ALTURA} rx="4" fill={C.surface} />
        {#each faixas(i, volta.pneus[i]) as _, k}
          <rect x={x + (k * LARGO) / 3} y={y + ALTURA - h} width={LARGO / 3} height={h} fill={cor(volta.pneus[i])} />
        {/each}
        <path d="M{x + LARGO / 3} {y + 3} V{y + ALTURA - 3} M{x + (LARGO * 2) / 3} {y + 3} V{y + ALTURA - 3}" stroke={C.surface} stroke-width="1.2" opacity="0.7" />
        <rect x={x} y={y} width={LARGO} height={ALTURA} rx="4" fill="transparent" stroke={C.axis} stroke-width="1.2" class="toca"
          role="img" aria-label={textoPneu(i, volta.pneus[i])} {...mostrar(textoPneu(i, volta.pneus[i]))} />

        {#if volta.pneus[i][4] != null}
          <text x={x + LARGO / 2} y={i < 2 ? y + ALTURA + 15 : y - 7} text-anchor="middle" class="vida">{vidaTxt(volta.pneus[i][4])}<title>{t("pneus.vida", { v: Math.round(volta.pneus[i][4]) })}</title></text>
        {/if}

        {@const dx = i % 2 === 0 ? x + LARGO + 4 : x - 12}
        {@const fr = volta.pneus[i][5]}
        <g class="toca" role="img" aria-label={textoFreio(i, volta.pneus[i])} {...mostrar(textoFreio(i, volta.pneus[i]))}>
          <rect x={dx} y={y + 16} width="8" height="54" rx="2" fill={C.surface} stroke={C.axis} stroke-width="1" />
          <rect x={dx} y={y + 16} width="8" height="54" rx="2" fill={C.critical} fill-opacity={brilho(fr) * 0.85} />
          {#each [22, 29, 36, 43, 50, 57, 64] as vy}
            <line x1={dx + 1.5} x2={dx + 6.5} y1={y + vy} y2={y + vy} stroke={C.surface} stroke-width="1" opacity="0.8" />
          {/each}
          <rect x={i % 2 === 0 ? dx + 4 : dx - 2} y={y + 47} width="6" height="18" rx="2" fill={C.axis} stroke={C.surface} stroke-width="1" />
        </g>
        {#if fr != null}<text x={dx + (i % 2 === 0 ? 11 : -3)} y={y + 82} text-anchor="middle" class="temp-freio">{Math.round(fr)}°</text>{/if}
      {/each}
      {#each danos.filter((p) => p.xy) as x}
        {@const larg = x.v >= 100 ? 27 : x.v >= 10 ? 21 : 15}
        <g class="dano toca" role="img" aria-label="{x.nome}: {x.v}%" {...mostrar(x.v ? t("dano.dica", { nome: x.nome, v: x.v }) : t("dano.dica_ok", { nome: x.nome }))}>
          {#if x.motor}

            <g transform="translate({LUGARES.motor[0] - 24} {LUGARES.motor[1] - 9})" fill={corDano(x.v)} data-teste="icone-motor">
              <rect x="-2" y="-2" width="28" height="22" fill="transparent" />
              <path fill-rule="evenodd" d="M7 0 H16 V2.4 H13 V4.4 H16.5 L18.6 6.6 H20 V5 H23 V15 H20 V13.2 H18.6 L16 17 H8.4 L5.6 14 H3.6 V10.6 H2 V13.4 H0 V5.4 H2 V8.2 H3.6 V4.4 H10 V2.4 H7 Z M6 6.8 V12.8 L9.4 14.6 H14.6 L16.4 12 V8 L15.2 6.8 Z" />
            </g>
          {/if}
          <rect x={x.xy[0] - larg / 2} y={x.xy[1] - 7.5} width={larg} height="15" rx="4.5" fill={C.surface} stroke={corDano(x.v)} stroke-width="1.5" />
          <text x={x.xy[0]} y={x.xy[1] + 4} text-anchor="middle" fill={corDano(x.v)}>{x.v}</text>
        </g>
      {/each}
    </svg>
    {#if dica}<div class="dica" role="tooltip" style="left:{dica.x}px; top:{dica.y}px">{dica.texto}</div>{/if}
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
  .carro { position: relative; display: grid; grid-template-columns: 1fr 262px 1fr; grid-template-areas: "a m b" "c m d"; gap: 8px 18px;
    align-items: center; max-width: 800px; margin: 0 auto; }
  .desenho { width: 252px; height: 490px; justify-self: center; }
  .desenho.fechado { height: 530px; }
  .toca { cursor: pointer; }
  .dica { position: absolute; pointer-events: none; transform: translate(-50%, calc(-100% - 12px)); background: var(--surface-2);
    color: var(--text-primary); border: 1px solid var(--border); border-radius: 8px; padding: 5px 10px; font-size: 12.5px; white-space: nowrap; z-index: 2; }
  .vida { pointer-events: none; fill: var(--text-primary); font-size: 13px; font-weight: 700; font-variant-numeric: tabular-nums; paint-order: stroke;
    stroke: var(--surface-1); stroke-width: 4px; stroke-linejoin: round; }
  .temp-freio { pointer-events: none; fill: var(--text-primary); font-size: 9.8px; font-weight: 600; font-variant-numeric: tabular-nums;
    paint-order: stroke; stroke: var(--surface-1); stroke-width: 3px; stroke-linejoin: round; }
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
