<script>
  import CarroDeLado from "./CarroDeLado.svelte";
  import CarroDeCima from "./CarroDeCima.svelte";
  import BoxDaVolta from "./BoxDaVolta.svelte";
  import { corDano as corDoDano, medidas } from "./carro.js";

  import Chart from "./Chart.svelte";
  import * as F from "./fmt.js";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  import { itensDosPneus, psi, extremos, asas, tanque, comBoxes, tempoPerdido } from "./pneus.js";

  let { sc = [], voltas, trechos = [], eventos = [], corrida = false, pista = 0, classe = "", carro = "" } = $props();

  const kart = $derived(/kart/i.test(classe || ""));
  const caminhao = $derived(/truck|caminh/i.test(`${classe || ""} ${carro || ""}`));
  const formula = $derived(!kart && /^(f-|f\d|formula|indy)/i.test(classe || ""));

  const asaTraseira = $derived(!formula && !kart && !caminhao && asas(classe, carro).traseira);

  const prototipo = $derived(!formula && !kart && !caminhao && asas(classe, carro).prototipo);

  const lista = $derived(comBoxes(itensDosPneus(voltas, trechos), eventos, corrida, pista));
  const comTempo = $derived(lista.filter((v) => !v.trecho));
  let escolhida = $state(null);
  const chave = $derived(lista.some((v) => v.chave === escolhida) ? escolhida : lista.at(-1)?.chave);
  const volta = $derived(lista.find((v) => v.chave === chave));
  const pos = $derived(lista.findIndex((v) => v.chave === chave));

  const tipoTrecho = $derived(volta?.saida ? "saida" : volta?.fim === "box" || volta?.tempo > 0 ? "pelo_box" : "sem_fechar");
  const nome = $derived(volta?.trecho ? t(`pneus.${tipoTrecho}`) : t("pneus.volta", { n: volta?.n }));
  const temTrecho = $derived(lista.some((v) => v.trecho));
  const explica = $derived(volta?.trecho ? t(`pneus.${tipoTrecho}_${volta.tempo > 0 ? "tempo" : "frase"}`)
    + (volta.saida && volta.box?.parado ? ` ${t("pneus.saida_parou", { s: F.numero(volta.box.parado, { maximumFractionDigits: 0 }) })}` : "")
    + (volta.depois > 0 ? ` ${t("pneus.depois_da", { n: volta.depois })}` : "") : "");

  const comBox = $derived(!!volta?.pit && !(lista[pos - 1]?.trecho && lista[pos - 1].saida));
  const noSC = $derived(corrida && !volta?.trecho && sc.some(([a, b]) => volta?.n >= a && volta?.n <= b));
  const comb = $derived(tanque(volta));

  const linhasComb = $derived(Math.max(0, ...lista.map((v, i) => (tanque(v)?.box ? 1 : 0) + (tanque(v) && i === lista.length - 1 ? 1 : 0))));
  const litros = (x) => F.numero(x, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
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

  const uid = Math.random().toString(36).slice(2, 8);
  const TIPO = $derived(kart ? "kart" : caminhao ? "caminhao" : formula ? "formula" : prototipo ? "prototipo" : "turismo");
  const med = $derived(medidas(TIPO)), VB = $derived(med.VB), ALTURA = $derived(med.ALTURA), RAIO = $derived(med.RAIO);
  const LADO = $derived(med.LADO), ATRAS = $derived(med.ATRAS), POS = $derived(med.POS);
  const largo = (i) => med.largo(i);
  const cheio = (vida) => (vida == null ? ALTURA : Math.max(0, Math.min(1, vida / 100)) * ALTURA);

  const freioMax = $derived(Math.max(1, ...lista.flatMap((v) => v.pneus.map((p) => p[5] ?? 0))));
  const brilho = (fr) => (fr == null ? 0.15 : 0.2 + 0.8 * Math.max(0, Math.min(1, fr / freioMax)));

  const MEIO = 101;
  const LUGARES = $derived(kart
    ? { asas: [[MEIO, -38], [MEIO, 364]], motor: [MEIO + 20, 254], susp: [[86, 108], [116, 108], [86, 318 + ATRAS], [116, 318 + ATRAS]] }
    : caminhao
    ? { asas: [[MEIO, -33], [MEIO, 444]], motor: [MEIO + 26, 300], susp: [[86, 108], [116, 108], [86, 318 + ATRAS], [116, 318 + ATRAS]] }
    : formula
    ? { asas: [[MEIO, -62], [MEIO, 471]], motor: [MEIO, 262], susp: [[70, 112], [132, 112], [73, 401], [129, 401]] }
    : { asas: [[MEIO, prototipo ? -53 : -23], [MEIO, prototipo ? 481 : asaTraseira ? 397 : 364]], motor: [MEIO, prototipo ? 264 : 192], susp: [[86, 108], [116, 108], [86, 318 + ATRAS], [116, 318 + ATRAS]] });

  const SUSP = $derived([73, 283 + ATRAS].flatMap((y, k) => [[LADO + largo(k * 2) + 16, y, 1], [186 - LADO - largo(k * 2), y, -1]]));
  const danoSusp = (i) => Math.round(volta?.danos?.susp?.[i] || 0);

  const CARRO = $derived({ ...C.carro, muted: (formula && C.carro.formula) || C.carro.muted });
  const corSusp = (i) => (danoSusp(i) >= 1 ? corDano(danoSusp(i)) : CARRO.muted);
  const textoSusp = (i) => t(danoSusp(i) ? "dano.dica" : "dano.dica_ok", { nome: t(`dano.susp${i}`), v: danoSusp(i) });
  const corDano = (v) => corDoDano(v, C.critical);
  const pecas = (d) => (d ? [
    ...(d.asas ? [] : [{ v: d.aero, nome: t("dano.carroceria") }]),
    ...(d.asas || []).map((v, i) => ({ v, xy: LUGARES.asas[i], nome: t(formula || (i && asaTraseira) ? `dano.asa${i}` : `dano.parte${i}`) })),
    { v: d.motor, xy: [LUGARES.motor[0] + 13, LUGARES.motor[1]], nome: t("dano.motor"), motor: true },
    ...d.susp.map((v, i) => ({ v, xy: LUGARES.susp[i], nome: t(`dano.susp${i}`) })),
  ].map((x) => ({ ...x, v: Math.round(x.v || 0) })) : []);
  const danos = $derived(pecas(volta?.danos));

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

  const opVida = $derived.by(() => {
    if (comTempo.length < 2) return null;
    return {
      animation: false,
      grid: grade({ bottom: 62, left: 46 }),
      tooltip: tooltip({ trigger: "axis", valueFormatter: (v) => `${F.numero(v, { maximumFractionDigits: 1 })}%` }),
      legend: legenda({ top: "auto", bottom: 0 }),
      xAxis: eixoX({ type: "value", min: comTempo[0].n, max: comTempo.at(-1).n, minInterval: 1, name: t("av.volta"),
        nameLocation: "middle", nameGap: 26 }),
      yAxis: eixoY({ type: "value", scale: true, axisLabel: { color: C.muted, formatter: (v) => `${F.numero(v)}%` } }),
      series: NOMES.map((k, i) => ({
        name: t(`pneus.${k}`), type: "line", showSymbol: false, smooth: false, lineStyle: { width: 2 },
        itemStyle: { color: C.series[i] },
        data: comTempo.map((v) => [v.n, v.pneus[i][4]]),
        ...(i === 0 ? { markLine: { symbol: "none", silent: true, label: { show: false },
          lineStyle: { color: C.muted, type: "dashed" }, data: volta.trecho ? [] : [{ xAxis: volta.n }] },
          markArea: sc.length ? { silent: true, data: sc.map(([a, b]) => [{ xAxis: Math.max(a - 1, comTempo[0].n),
            itemStyle: { color: C.safetyCar.cor, opacity: C.safetyCar.forca } }, { xAxis: b }]) } : undefined } : {}),
      })),
    };
  });
</script>

{#if volta}
  <div class="escolha" class:larga={temTrecho}>
    <button class="btn" disabled={pos <= 0} onclick={() => (escolhida = lista[pos - 1].chave)} aria-label={t("pneus.anterior")}>‹</button>
    <strong data-teste="pneus-nome">{nome}</strong>
    <button class="btn" disabled={pos >= lista.length - 1} onclick={() => (escolhida = lista[pos + 1].chave)} aria-label={t("pneus.proxima")}>›</button>
    {#if lista.length > 2}

      <input type="range" min="0" max={lista.length - 1} value={pos} aria-label={nome}
        oninput={(e) => (escolhida = lista[+e.currentTarget.value].chave)} />
    {/if}
    {#if comBox}<span class="etiqueta">{t("pneus.box")}</span>{/if}
    {#if noSC}<span class="etiqueta">{t("cor.dist.sc")}</span>{/if}
    {#if !volta.trecho && !volta.aberta && volta.valida === false}<span class="etiqueta">{t("pneus.invalida")}</span>{/if}
    {#if volta.aberta}<span class="etiqueta">{t("pneus.abandono")}</span>{/if}
  </div>

  {#if temTrecho}<p class="explica muted" data-teste="pneus-explica">{explica}</p>{/if}

    <div class="topo" style="min-height: {92 + 21 * linhasComb}px">
      {#if volta.tempo > 0}
        <div class="tempo" data-teste="pneus-tempo"><small>{t("pneus.tempo")}</small><b class="digitos">{volta.trecho ? F.tempo(volta.tempo).slice(0, -2) : F.tempo(volta.tempo)}</b></div>
      {/if}
      <div class="canto">
      {#if comb}
        <div class="tempo comb" data-teste="pneus-tanque"><small>{t("pneus.tanque")}</small><b class="digitos">{litros(comb.ini)} L</b>
          {#if comb.box}<span class="conta digitos">{t("pneus.tanque_box", { tinha: litros(comb.box.tinha), pos: litros(comb.box.pos), ficou: litros(comb.box.ficou) })}</span>{/if}
          {#if pos === lista.length - 1}<span class="conta digitos">{t("pneus.tanque_fim", { l: litros(comb.fim) })}</span>{/if}
        </div>
      {/if}
        <CarroDeLado tipo={TIPO} asa={asaTraseira} />
      </div>
    </div>

  <div class="palco" class:com-box={lista.some((v) => v.box)}>
  {#if volta.box}<BoxDaVolta box={{ ...volta.box, perdido: corrida ? tempoPerdido(volta.box, voltas) : null, ...(volta.box.fase === "parou" && comb?.box ? { litros: comb.box.pos } : {}) }} tipo={TIPO} {asaTraseira} />{/if}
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
    <svg viewBox={VB} class="desenho" class:fechado={!formula && !kart} class:prototipo class:formula class:kart class:caminhao style="grid-area: m" role="img" aria-label={t("pneus.titulo")}>
      <CarroDeCima tipo={TIPO} {asaTraseira} asas={volta.danos?.asas} C={CARRO} />
      {#each SUSP as [x, y, lado], i}
        <g class="toca" data-teste="suspensao" role="img" aria-label={textoSusp(i)} {...mostrar(textoSusp(i))}
          transform="translate({x} {y}) scale({lado} 1)" stroke={corSusp(i)} fill="none" stroke-linecap="round" stroke-linejoin="round">
          {#if formula}

            {@const c = i < 2 ? 39 : 30}
            <path d="M0 -4 L{c} -29 V-24 L9 0 L{c} 20 V25 L0 4 Z" fill={corSusp(i)} fill-opacity="0.4" stroke-width="1.3" />
            <path d="M0 0 L{c + 1} -3" stroke-width="2.4" />
          {:else if kart}

            <path d="M1 0 H22" stroke-width="3" />
            <circle cx="22" cy="0" r="2.4" fill={C.surface} stroke-width="1.6" />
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
        {@const L = largo(i)}
        <clipPath id="pneu-{uid}-{i}"><rect x={x} y={y} width={L} height={ALTURA} rx={RAIO} /></clipPath>
        <rect x={x} y={y} width={L} height={ALTURA} rx={RAIO} fill={C.surface} />
        <g clip-path="url(#pneu-{uid}-{i})">
          {#each faixas(i, volta.pneus[i]) as _, k}
            <rect x={x + (k * L) / 3} y={y + ALTURA - h} width={L / 3} height={h} fill={cor(volta.pneus[i])} />
          {/each}
        </g>
        <path d="M{x + L / 3} {y + 5} V{y + ALTURA - 5} M{x + (L * 2) / 3} {y + 5} V{y + ALTURA - 5}" stroke={C.surface} stroke-width="1.2" opacity="0.7" />
        <rect x={x} y={y} width={L} height={ALTURA} rx={RAIO} fill="transparent" stroke={C.carro.axis} stroke-width="1.2" class="toca"
          role="img" aria-label={textoPneu(i, volta.pneus[i])} {...mostrar(textoPneu(i, volta.pneus[i]))} />

        {#if volta.pneus[i][4] != null}
          <text x={x + L / 2} y={i < 2 ? y + ALTURA + 15 : y - 7} text-anchor="middle" class="vida">{vidaTxt(volta.pneus[i][4])}<title>{t("pneus.vida", { v: Math.round(volta.pneus[i][4]) })}</title></text>
        {/if}

        {@const dx = i % 2 === 0 ? x + L + 4 : x - 12}
        {@const fr = volta.pneus[i][5]}
        <g class="toca" role="img" aria-label={textoFreio(i, volta.pneus[i])} {...mostrar(textoFreio(i, volta.pneus[i]))}>
          <rect x={dx} y={y + ALTURA * 0.19} width="8" height={ALTURA * 0.63} rx="2" fill={C.surface} stroke={C.axis} stroke-width="1" />
          <rect x={dx} y={y + ALTURA * 0.19} width="8" height={ALTURA * 0.63} rx="2" fill={C.critical} fill-opacity={brilho(fr) * 0.85} />
          {#each [22, 29, 36, 43, 50, 57, 64] as vy}
            <line x1={dx + 1.5} x2={dx + 6.5} y1={y + (vy * ALTURA) / 86} y2={y + (vy * ALTURA) / 86} stroke={C.surface} stroke-width="1" opacity="0.8" />
          {/each}
          <rect x={i % 2 === 0 ? dx + 4 : dx - 2} y={y + ALTURA * 0.55} width="6" height={ALTURA * 0.21} rx="2" fill={C.axis} stroke={C.surface} stroke-width="1" />
        </g>
        {#if fr != null}<text x={dx + (i % 2 === 0 ? 1 : -1) * (formula && i > 1 ? 9 : 11) + (i % 2 === 0 ? 0 : 8)} y={y + ALTURA - 4} text-anchor="middle" class="temp-freio">{Math.round(fr)}°</text>{/if}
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
    {#if sc.length}<div class="muted leg-sc"><span style:background={C.safetyCar.cor} style:opacity={C.safetyCar.forca * 2} aria-hidden="true"></span>{t("cor.dist.sc")}</div>{/if}
    <Chart option={opVida} height={240} onclick={(e) => (escolhida = Array.isArray(e.value) ? `v${e.value[0]}` : escolhida)} />
  {/if}
{/if}

<style>
  .escolha { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
  .escolha strong { min-width: 70px; text-align: center; }
  .escolha input[type="range"] { flex: 1; min-width: 160px; max-width: 360px; accent-color: var(--accent, #3987e5); }
  .escolha.larga strong { width: 150px; }
  .leg-sc { font-size: 12.5px; }
  .leg-sc span { display: inline-block; width: 14px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
  .explica { min-height: 20px; margin: -4px 0 10px; font-size: 13px; }
  .etiqueta { font-size: 12px; padding: 2px 8px; border-radius: 6px; border: 1px solid var(--border); color: var(--text2); }
  .topo { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px 24px; margin-bottom: 12px; }
  .canto { display: grid; justify-items: end; align-content: start; gap: 8px; margin-left: auto; }
  .comb { text-align: right; }
  .conta { display: block; font-size: 14px; color: var(--text-secondary); }
  .tempo small { display: block; font-size: 12px; color: var(--text-secondary); }
  .tempo b { font-size: 21px; font-weight: 700; }
  .palco { display: flex; flex-wrap: wrap; justify-content: center; align-items: flex-start; gap: 2px; }
  .palco.com-box .carro { column-gap: 10px; }
  .carro { flex: 1 1 560px; min-width: 0; position: relative; display: grid; grid-template-columns: 1fr auto 1fr; grid-template-areas: "a m b" "c m d"; gap: 8px 18px;
    align-items: center; max-width: 800px; margin: 0 auto; }
  .desenho { width: 252px; height: 490px; justify-self: center; }
  .desenho.formula { width: 248px; height: 639px; }
  .desenho.fechado { height: 530px; }
  .desenho.prototipo { width: 248px; height: 614px; }
  .desenho.kart { width: 252px; height: 473px; }
  .desenho.caminhao { width: 252px; height: 552px; }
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
  .marca.quente { color: var(--warning-text, #fab219); }
  .marca.frio { color: #256abf; }
  :global(:root[data-theme="dark"]) .marca.frio { color: #6da7ec; }
  .legenda-cores { display: flex; gap: 14px; flex-wrap: wrap; justify-content: center; font-size: 12px; margin-top: 12px; }
  .legenda-cores i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
  .legenda-cores .nota { flex-basis: 100%; text-align: center; }
  .sub-titulo { font-size: 14px; margin: 18px 0 4px; }
</style>
