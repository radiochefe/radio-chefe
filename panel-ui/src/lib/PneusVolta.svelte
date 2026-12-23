<script>
  import CarroDeLado from "./CarroDeLado.svelte";

  import Chart from "./Chart.svelte";
  import * as F from "./fmt.js";
  import { C, eixoX, eixoY, tooltip, grade, legenda } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  import { itensDosPneus, psi, extremos, asas, tanque } from "./pneus.js";

  let { voltas, trechos = [], classe = "", carro = "" } = $props();

  const kart = $derived(/kart/i.test(classe || ""));
  const caminhao = $derived(/truck|caminh/i.test(`${classe || ""} ${carro || ""}`));
  const formula = $derived(!kart && /^(f-|f\d|formula|indy)/i.test(classe || ""));

  const asaTraseira = $derived(!formula && !kart && !caminhao && asas(classe, carro).traseira);

  const prototipo = $derived(!formula && !kart && !caminhao && asas(classe, carro).prototipo);

  const lista = $derived(itensDosPneus(voltas, trechos));
  const comTempo = $derived(lista.filter((v) => !v.trecho));
  let escolhida = $state(null);
  const chave = $derived(lista.some((v) => v.chave === escolhida) ? escolhida : lista.at(-1)?.chave);
  const volta = $derived(lista.find((v) => v.chave === chave));
  const pos = $derived(lista.findIndex((v) => v.chave === chave));

  const tipoTrecho = $derived(volta?.saida ? "saida" : volta?.fim === "box" || volta?.tempo > 0 ? "pelo_box" : "sem_fechar");
  const nome = $derived(volta?.trecho ? t(`pneus.${tipoTrecho}`) : t("pneus.volta", { n: volta?.n }));
  const temTrecho = $derived(lista.some((v) => v.trecho));
  const explica = $derived(volta?.trecho ? t(`pneus.${tipoTrecho}_${volta.tempo > 0 ? "tempo" : "frase"}`)
    + (volta.depois > 0 ? ` ${t("pneus.depois_da", { n: volta.depois })}` : "") : "");

  const comBox = $derived(!!volta?.pit && !(lista[pos - 1]?.trecho && lista[pos - 1].saida));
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

  const ALTURA = $derived(kart ? 60 : formula ? 72 : 86), DY = $derived((86 - ALTURA) / 2);

  const RAIO = $derived(kart ? 13 : formula ? 8 : 11);
  const uid = Math.random().toString(36).slice(2, 8);
  const VB = $derived(kart ? "-14 -52 230 432" : caminhao ? "-14 -50 230 508" : formula ? "-8 -76 218 562" : prototipo ? "-12 -66 226 558" : "-4 -34 210 442");
  const TIPO = $derived(kart ? "kart" : caminhao ? "caminhao" : formula ? "formula" : prototipo ? "prototipo" : "turismo");
  const LARGO = $derived(kart ? 34 : prototipo ? 41 : 46);
  const largo = (i) => (formula ? (i < 2 ? 31 : 40) : LARGO);
  const cheio = (vida) => (vida == null ? ALTURA : Math.max(0, Math.min(1, vida / 100)) * ALTURA);

  const freioMax = $derived(Math.max(1, ...lista.flatMap((v) => v.pneus.map((p) => p[5] ?? 0))));
  const brilho = (fr) => (fr == null ? 0.15 : 0.2 + 0.8 * Math.max(0, Math.min(1, fr / freioMax)));

  const K = 1.35, MEIO = 101;

  const LADO = $derived(prototipo ? 5 : 0), ATRAS = $derived(formula ? 84 : prototipo ? 74 : caminhao ? 64 : kart ? -14 : 0);
  const LUGARES = $derived(kart
    ? { asas: [[MEIO, -38], [MEIO, 364]], motor: [MEIO + 20, 254], susp: [[86, 108], [116, 108], [86, 318 + ATRAS], [116, 318 + ATRAS]] }
    : caminhao
    ? { asas: [[MEIO, -33], [MEIO, 444]], motor: [MEIO + 26, 300], susp: [[86, 108], [116, 108], [86, 318 + ATRAS], [116, 318 + ATRAS]] }
    : formula
    ? { asas: [[MEIO, -62], [MEIO, 471]], motor: [MEIO, 262], susp: [[70, 112], [132, 112], [73, 401], [129, 401]] }
    : { asas: [[MEIO, prototipo ? -53 : -23], [MEIO, prototipo ? 481 : asaTraseira ? 397 : 364]], motor: [MEIO, prototipo ? 264 : 192], susp: [[86, 108], [116, 108], [86, 318 + ATRAS], [116, 318 + ATRAS]] });

  const SUSP = $derived([73, 283 + ATRAS].flatMap((y, k) => [[LADO + largo(k * 2) + 16, y, 1], [186 - LADO - largo(k * 2), y, -1]]));
  const danoSusp = (i) => Math.round(volta?.danos?.susp?.[i] || 0);
  const corSusp = (i) => (danoSusp(i) >= 1 ? corDano(danoSusp(i)) : C.muted);
  const textoSusp = (i) => t(danoSusp(i) ? "dano.dica" : "dano.dica_ok", { nome: t(`dano.susp${i}`), v: danoSusp(i) });
  const corDano = (v) => (v < 1 ? "#2fb457" : v < 10 ? "#e8c61a" : v < 40 ? "#f08a24" : C.critical);
  const pecas = (d) => (d ? [
    ...(d.asas ? [] : [{ v: d.aero, nome: t("dano.carroceria") }]),
    ...(d.asas || []).map((v, i) => ({ v, xy: LUGARES.asas[i], nome: t(formula || (i && asaTraseira) ? `dano.asa${i}` : `dano.parte${i}`) })),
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
  const POS = $derived([30 + DY, 240 + ATRAS + DY].flatMap((y, k) => [[LADO, y], [202 - LADO - largo(k * 2), y]]));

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
          lineStyle: { color: C.muted, type: "dashed" }, data: volta.trecho ? [] : [{ xAxis: volta.n }] } } : {}),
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
    {#if volta.aberta}<span class="etiqueta">{t("pneus.abandono")}</span>{/if}
  </div>

  {#if temTrecho}<p class="explica muted" data-teste="pneus-explica">{explica}</p>{/if}

  {#if volta.tempo > 0 || comb}
    <div class="topo" style="min-height: {44 + 21 * linhasComb}px">
      {#if volta.tempo > 0}
        <div class="tempo" data-teste="pneus-tempo"><small>{t("pneus.tempo")}</small><b class="digitos">{volta.trecho ? F.tempo(volta.tempo).slice(0, -2) : F.tempo(volta.tempo)}</b></div>
      {/if}
      {#if comb}
        <div class="tempo comb" data-teste="pneus-tanque"><small>{t("pneus.tanque")}</small><b class="digitos">{litros(comb.ini)} L</b>
          {#if comb.box}<span class="conta digitos">{t("pneus.tanque_box", { tinha: litros(comb.box.tinha), pos: litros(comb.box.pos), ficou: litros(comb.box.ficou) })}</span>{/if}
          {#if pos === lista.length - 1}<span class="conta digitos">{t("pneus.tanque_fim", { l: litros(comb.fim) })}</span>{/if}
        </div>
      {/if}
    </div>
  {/if}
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
      {#if formula}

        <g fill={C.axis} stroke={C.axis} stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round">

          {#each ["", "translate(202 0) scale(-1 1)"] as lado}
            <g transform={lado}>
              <path d="M101 160 H81 Q74 158 69 151 Q67.5 149 67 151.5 L66 158 Q61 158 56.5 153 Q55 151.5 54.5 154 L53.5 162 Q48.5 162.5 44 158.5 Q42.5 157 41.5 159.5 Q32 176 29 198 Q26 216 26 240 Q26 274 30 292 Q34 310 47 322 L52 328 V398 L48 414 H101 Z" fill="#1a1e24" fill-opacity="1" stroke="#474d57" stroke-width="1.1"/>
              <path d="M66 158 Q63 172 60 184 M53.5 162 Q49 178 47 196" fill="none" stroke="#454b55" stroke-width=".9"/>
              <path d="M36 184 Q32 204 31.5 226 M31.5 234 Q31 262 34.5 286 M39 299 Q43 310 52 319" fill="none" stroke="#454b55" stroke-width=".9"/>
              <path d="M26.5 230 H33 M29 288 L36 290" fill="none" stroke="#454b55" stroke-width=".9"/>
              <path d="M58 414 L61 396 M68 414 L70 398 M79 414 L80 398 M52 380 L60 372" fill="none" stroke="#454b55" stroke-width=".9"/>
              <path d="M82 170 L60 172 Q47 174 44 188 Q41 206 45 226 Q50 252 62 278 Q74 302 80 326 Q85 350 87 378 V400 H101 V170 Z" fill="#262b32" fill-opacity="1" stroke="#59606b" stroke-width="1.3"/>
              <path d="M80 173 L61 175 Q51 177 49 189 L79 186 Z" fill="#090b0e" fill-opacity="1" stroke="#59606b" stroke-width="1"/>
              <path d="M66 175 V187" fill="none" stroke="#454b55" stroke-width=".9"/>
              <path d="M50 196 Q49 214 55 234 Q62 258 74 280 Q84 304 88 332" fill="none" stroke="#454b55" stroke-width=".9"/>
              <path d="M58 206 L74 210 M59 213 L75 217 M61 220 L76 224 M63 227 L77.5 231 M65.5 234 L79 238 M68 241 L80.5 245 M71 248 L82 252" fill="none" stroke="#14171b" stroke-width="2.2"/>
              <path d="M58 207.6 L74 211.6 M59 214.6 L75 218.6 M61 221.6 L76 225.6 M63 228.6 L77.5 232.6 M65.5 235.6 L79 239.6 M68 242.6 L80.5 246.6 M71 249.6 L82 253.6" fill="none" stroke="#454b55" stroke-width=".9"/>
              <path d="M88 340 L94 342 M88.5 347 L94 349 M89 354 L94.5 356 M89.5 361 L95 363" fill="none" stroke="#454b55" stroke-width=".9"/>
              <path d="M82 151 L63 146" fill="none" stroke="#59606b" stroke-width="1.6"/><path d="M52 140 L63.5 143 V150 L53 148 Z" fill="#3a4049" fill-opacity="1" stroke="#59606b" stroke-width=".9"/>
            </g>
          {/each}
        </g>

        <g data-teste="asa-dianteira" fill={tinta(0)} stroke={tinta(0)} stroke-width="1.2"
          stroke-linejoin="round" stroke-dasharray={danoAsa(0) >= 100 ? "4 3" : null}>
          {#each ["", "translate(202 0) scale(-1 1)"] as lado}
            <g transform={lado}>
              <path d="M91 -37 Q46 -33 7 -13 V19 Q50 -6 91 -11 Z" fill-opacity=".3"/>
              <path d="M91.0 -27.6 Q47.4 -23.3 7.0 -1.5" fill="none" stroke-width="1"/>
              <path d="M91.0 -20.9 Q48.5 -16.3 7.0 6.8" fill="none" stroke-width="1"/>
              <path d="M91.0 -15.7 Q49.3 -10.9 7.0 13.2" fill="none" stroke-width="1"/>
              <path d="M3 -15 Q5 -18 8 -17 V24 H4 Q1 6 3 -15 Z" fill-opacity=".55"/>
            </g>
          {/each}
        </g>

        <g data-teste="asa-traseira" fill={tinta(1)} stroke={tinta(1)} stroke-width="1.2"
          stroke-linejoin="round" stroke-dasharray={danoAsa(1) >= 100 ? "4 3" : null}>
          <g transform="translate(0 9)"><path d="M97 388 V404 M105 388 V404" fill="none" stroke-width="2.4"/>
          <path d="M54 409 Q101 405 148 409 V425 Q101 421 54 425 Z" fill-opacity=".3"/>
          <path d="M54 427.5 Q101 423.5 148 427.5 V439 Q101 435 54 439 Z" fill-opacity=".5"/>
          <rect x="98.5" y="417" width="5" height="13" rx="1.5" fill-opacity="1" stroke="none"/>
          <path d="M49 400 Q53 399 54 402 V443 Q52 446 49 445 Z M153 400 Q149 399 148 402 V443 Q150 446 153 445 Z" fill-opacity=".55"/></g>
        </g>

        <g fill={C.axis} stroke={C.axis} stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round">
          <path d="M94 -40 Q101 -50 108 -40 Q109 -8 112 30 L119 112 Q124 150 124 182 Q122 200 113 206 H89 Q80 200 78 182 Q78 150 83 112 L90 30 Q93 -8 94 -40 Z" fill="#262b32" stroke="#59606b" stroke-width="1.3"/>
          <path d="M96 -30 Q95 40 92 118 M106 -30 Q107 40 110 118" fill="none" stroke="#3f454e" stroke-width=".9"/>
          <path d="M93 4 H109 M91 60 L101 66 L111 60" fill="none" stroke="#3f454e" stroke-width=".9"/>
          <path d="M101 136 Q115 138 116 160 Q117 184 109 193 H93 Q85 184 86 160 Q87 138 101 136 Z" fill="#0c0e12" stroke-width="1.6"/>
          <rect x="92" y="147" width="18" height="5.5" rx="2.4" fill="none" stroke={C.muted} stroke-width="1.6"/>
          <path d="M91 179 Q88 164 94 152 M111 179 Q114 164 108 152" fill="none" stroke={C.muted} stroke-opacity=".6" stroke-width="2"/>
          <path d="M90 183 Q101 176 112 183" fill="none" stroke={C.muted} stroke-opacity=".7" stroke-width="4"/>
          <circle cx="101" cy="174" r="7.6" fill={C.muted} stroke="none"/>
          <path d="M95.6 170.5 Q101 166 106.4 170.5" fill="none" stroke={C.surface} stroke-width="2.6"/>
          <path d="M90 195 H112 L110 212 Q109 300 105 388 H97 Q93 300 92 212 Z" fill="#2b3138" stroke="#59606b" stroke-width="1.1"/>
          <path d="M95 197 H107 L105.5 206 H96.5 Z" fill="#0c0e12" stroke-width="1"/>
          <path d="M101 214 V386" stroke-width="2"/>
        </g>
      {:else if kart}

        <g transform="scale({K})" fill={C.axis} stroke={C.axis} stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round">
          {#each ["", "translate(150 0) scale(-1 1)"] as lado}
            <g transform={lado}>

              <path d="M58 18 Q52 60 50 96 L48 176 L56 206" fill="none" stroke-width="2.4" />

              <path d="M30 104 Q34 98 44 98 L48 100 L48 160 Q48 166 40 166 L6 166 Q2 166 3 160 L8 132 Q12 112 30 104 Z" fill-opacity="0.45" />
              <path d="M12 150 H42 M16 138 H44" fill="none" stroke-width="1" />

              <path d="M48 120 H26 M48 150 H14" fill="none" stroke-width="1.6" />
            </g>
          {/each}
          <path d="M52 54 H98 M50 96 H100 M48 176 H102" fill="none" stroke-width="2" />

          <path d="M34 202 H116" fill="none" stroke-width="3.4" />
          <rect x="56" y="195" width="8" height="14" rx="1.5" fill-opacity="0.9" stroke="none" />

          <path d="M60 22 Q75 16 90 22 L86 52 Q75 56 64 52 Z" fill-opacity="0.5" />

          <path d="M75 52 V70" fill="none" stroke-width="2" />
          <ellipse cx="75" cy="72" rx="14" ry="5" fill="none" stroke={C.muted} stroke-width="2.4" />
          <path d="M61 72 H89" fill="none" stroke={C.muted} stroke-width="1.4" />

          <path d="M56 98 Q56 88 66 88 H84 Q94 88 94 98 L96 156 Q96 172 75 174 Q54 172 54 156 Z" fill={C.muted} fill-opacity="0.32" stroke={C.muted} stroke-opacity="0.7" />
          <path d="M62 104 Q75 98 88 104 L89 150 Q75 160 61 150 Z" fill={C.muted} fill-opacity="0.18" stroke="none" />

          <rect x="100" y="140" width="24" height="30" rx="3" fill-opacity="0.65" />
          <path d="M103 146 H121 M103 151 H121 M103 156 H121 M103 161 H121" fill="none" stroke={C.surface} stroke-width="1" />
          <circle cx="112" cy="132" r="5" fill-opacity="0.5" />
          <path d="M124 160 Q134 164 132 184 L126 196" fill="none" stroke-width="3" />
        </g>

        <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round"
          stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity="0.32">
          <path d="M8 10 Q8 -6 30 -10 Q75 -18 120 -10 Q142 -6 142 10 L136 14 Q120 4 75 2 Q30 4 14 14 Z" />
          <path d="M40 -6 Q75 -12 110 -6" fill="none" stroke-width="1" />
        </g>

        <g transform="scale({K})" data-teste="asa-traseira" fill={tinta(1)} fill-opacity="0.3" stroke={tinta(1)} stroke-width="1.4" stroke-linejoin="round"
          stroke-dasharray={danoAsa(1) >= 100 ? "5 4" : null}>
          <path d="M4 244 Q4 238 12 238 H138 Q146 238 146 244 V250 Q146 256 138 256 H12 Q4 256 4 250 Z" />
          <path d="M50 206 L42 238 M100 206 L108 238" fill="none" stroke-width="2" />
        </g>
      {:else if caminhao}

        <defs>
          <linearGradient id="sombra-cabine-{uid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color="#000" stop-opacity="0.75" /><stop offset="1" stop-color="#000" stop-opacity="0" />
          </linearGradient>
          <linearGradient id="parede-cabine-{uid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color={C.muted} stop-opacity="0.42" /><stop offset="1" stop-color={C.muted} stop-opacity="0.12" />
          </linearGradient>
          <linearGradient id="luz-cabine-{uid}" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stop-color={C.muted} stop-opacity="0.55" /><stop offset="1" stop-color={C.muted} stop-opacity="0.28" />
          </linearGradient>
        </defs>
        <g transform="scale({K})" stroke-linejoin="round" stroke-linecap="round">

          <g fill={C.axis} stroke={C.axis} stroke-width="1.2" opacity="0.75">
            {#each ["", "translate(150 0) scale(-1 1)"] as lado}
              <g transform={lado}>

                <path d="M8 158 H40 Q44 158 44 164 V214 Q44 220 38 220 H8 Z" fill-opacity="0.35" />
                <path d="M12 176 H40 M12 200 H40" fill="none" stroke-width="0.9" />

                <path d="M54 152 V312" fill="none" stroke-width="3.2" />
                <path d="M4 230 Q4 220 16 220 H40 Q48 220 48 230 L48 284 Q48 294 40 294 H16 Q4 294 4 284" fill-opacity="0.3" />
              </g>
            {/each}

            <rect x="58" y="158" width="34" height="50" rx="5" fill-opacity="0.55" />
            <path d="M62 166 H88 M62 176 H88 M62 186 H88 M62 196 H88" fill="none" stroke={C.surface} stroke-width="1.2" />
            <circle cx="104" cy="172" r="8" fill-opacity="0.45" /><path d="M96 172 H92" fill="none" stroke-width="2" />

            <path d="M54 214 H96 M54 300 H96" fill="none" stroke-width="2" />
            <path d="M30 257 H120" fill="none" stroke-width="4" />
            <rect x="66" y="248" width="18" height="18" rx="4" fill-opacity="0.8" stroke="none" />
          </g>

          <rect x="12" y="152" width="126" height="30" fill="url(#sombra-cabine-{uid})" stroke="none" />

          <path d="M8 112 H142 L138 152 H12 Z" fill="url(#parede-cabine-{uid})" stroke={C.muted} stroke-width="1.2" />
          <path d="M16 126 H134 M14 140 H136" fill="none" stroke="#000" stroke-opacity="0.35" stroke-width="1" />
          <rect x="62" y="122" width="26" height="12" rx="2" fill="#6da7ec" fill-opacity="0.2" stroke={C.muted} stroke-width="0.9" />
          {#each [34, 116] as ex}
            <path d="M{ex} 150 V118" fill="none" stroke={C.muted} stroke-width="5" />
            <path d="M{ex} 150 V118" fill="none" stroke={C.surface} stroke-width="2" />
            <ellipse cx={ex} cy="117" rx="3.6" ry="2" fill={C.surface} stroke={C.muted} stroke-width="1.2" />
          {/each}

          <g stroke={C.muted} stroke-width="1.4">
            <path d="M22 -2 H128 Q142 -2 143 12 L143 104 Q143 112 136 112 H14 Q7 112 7 104 L7 12 Q8 -2 22 -2 Z" fill="url(#luz-cabine-{uid})" />
            {#each ["", "translate(150 0) scale(-1 1)"] as lado}
              <g transform={lado}>

                <path d="M75 4 H26 Q15 5 14 14 L14 22 Q44 18 75 18 Z" fill="#6da7ec" fill-opacity="0.3" stroke-width="1" />
                <path d="M7 28 L13 30 L13 62 L7 64 Z" fill="#6da7ec" fill-opacity="0.25" stroke-width="0.9" />
                <path d="M8 20 L0 16" fill="none" stroke-width="1.6" /><path d="M-6 10 L1 12 L0 24 L-7 22 Z" fill={C.muted} fill-opacity="0.9" stroke="none" />
              </g>
            {/each}

            <path d="M32 30 Q75 22 118 30 L114 88 Q75 94 36 88 Z" fill={C.muted} fill-opacity="0.3" />
            <path d="M42 42 Q75 36 108 42 M40 58 Q75 52 110 58 M38 74 Q75 68 112 74" fill="none" stroke-width="0.9" />
            <path d="M24 92 H126 V104 H24 Z" fill={C.muted} fill-opacity="0.55" />
            <path d="M20 88 H26 V108 H20 Z M124 88 H130 V108 H124 Z" fill={C.muted} fill-opacity="0.85" stroke="none" />
          </g>
        </g>

        <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round" stroke-linecap="round"
          stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity="0.32">
          <path d="M6 0 Q6 -12 20 -13 H130 Q144 -12 144 0 L140 3 H10 Z" />
        </g>

        <g transform="scale({K})" data-teste="asa-traseira" stroke={tinta(1)} stroke-width="1.2" stroke-linejoin="round"
          stroke-dasharray={danoAsa(1) >= 100 ? "5 4" : null} fill={tinta(1)} fill-opacity="0.3">
          <path d="M20 304 H130 V312 Q130 316 124 316 H26 Q20 316 20 312 Z" />
        </g>
      {:else if prototipo}

        <g transform="scale({K})" fill={C.axis} stroke={C.axis} stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round">

          <path d="M8 112 H142 L145 214 H5 Z" fill-opacity="0.22" stroke="none" />

          {#each ["", "translate(150 0) scale(-1 1)"] as lado}
            <g transform={lado}>
              <path d="M75 -20 Q58 -20 46 -14 L44 60 Q43 96 39 112 Q33 126 20 138 Q9 148 7 176 L3 214 Q-1 226 -1 240 L0 302 Q1 319 12 322 H75" fill-opacity="0.42" />
              <path d="M46 -14 Q18 -12 6 2 Q-1 12 -1 30 L0 78 Q1 102 10 113 Q17 121 25 115 Q37 106 40 88 Q45 50 46 -14 Z" fill-opacity="0.45" />

              <path d="M13 3 Q21 -6 35 -9 L35 -5 Q24 -2 17 6 Z" fill={C.muted} fill-opacity="0.55" stroke="none" />
              <path d="M11 13 H28 M11 17 H28 M10 305 H29 M10 309.5 H29 M10 314 H29" fill="none" stroke-width="1.5" />
              <path d="M38 122 Q31 160 38 214 Q43 262 40 320" fill="none" stroke-width="1" />

              <path d="M37 118 Q32 128 22 136 L30 137 Q37 130 39 122 Z" fill-opacity="0.9" stroke="none" />
              <path d="M51 113 L45 109" fill="none" stroke-width="1.2" /><path d="M41 105 L47 107 L45.5 111 L40 109 Z" fill-opacity="0.9" stroke="none" />
            </g>
          {/each}

          <path d="M75 86 Q96 88 99 118 Q101 150 98 184 Q95 212 75 236 Q55 212 52 184 Q49 150 51 118 Q54 88 75 86 Z" fill={C.surface} />
          <path d="M75 86 Q96 88 99 118 Q101 150 98 184 Q95 212 75 236 Q55 212 52 184 Q49 150 51 118 Q54 88 75 86 Z" fill-opacity="0.3" />
          <path d="M75 89 Q93 91 96 116 Q97 126 96 135 Q87 121 75 121 Q63 121 54 135 Q53 126 54 116 Q57 91 75 89 Z" fill="#6da7ec" fill-opacity="0.22" />
          <path d="M53.5 141 Q57 132 62 128 L63 150 L54.5 162 Z M96.5 141 Q93 132 88 128 L87 150 L95.5 162 Z" fill="#6da7ec" fill-opacity="0.16" stroke-width="1" />
          <path d="M67 164 H83 L80 175 H70 Z" fill-opacity="0.9" stroke-width="1" />
          <path d="M75 222 V318" stroke-width="3" />
        </g>

        <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round"
          stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity="0.3">
          <path d="M-6 17 Q-6 -8 17 -19 Q44 -30 75 -30 Q106 -30 133 -19 Q156 -8 156 17 L149.5 17 Q149.5 8 142 0 Q130 -12 104 -14 Q92 -19 75 -19 Q58 -19 46 -14 Q20 -12 8 0 Q0.5 8 0.5 17 Z" />
        </g>

        <g transform="scale({K})" data-teste="asa-traseira" fill={C.surface} stroke={tinta(1)} stroke-width="1.4" stroke-linejoin="round"
          stroke-dasharray={danoAsa(1) >= 100 ? "5 4" : null}>
          <path d="M52 314 V328 M98 314 V328" fill="none" stroke-width="2.4" />
          <path d="M3 326 H147 V343 H3 Z" fill={tinta(1)} fill-opacity={danoAsa(1) >= 1 ? 0.24 : 0.28} />
          <path d="M3 338 H147" fill="none" stroke-width="1" />
          <path d="M-2 318 H3 V346 H-2 Z M147 318 H152 V346 H147 Z" />
        </g>
      {:else}

        <g transform="scale({K})" fill={C.axis} stroke={C.axis} stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round">
          {#each ["", "translate(150 0) scale(-1 1)"] as lado}
            <g transform={lado}>
              <path d="M75 2 Q56 2 44 6 Q28 10 25 26 Q22 56 23 88 Q26 98 26 112 L26 160 Q26 170 23 180 Q21 212 23 238 Q26 256 44 260 Q60 263 75 263" fill-opacity="0.42" />
              <path d="M29 13 Q35 6 45 5 L44.5 9.5 Q37 11 32.5 16.5 Z" fill={C.muted} fill-opacity="0.6" stroke="none" />
              <path d="M28 252 Q35 257 45 258.5 L45 254.5 Q37 253.5 31 248.5 Z" fill={C.critical} fill-opacity="0.6" stroke="none" />
              <path d="M40 106 L46 112 L46 150 L37 141 Q36 122 40 106 Z" fill="#6da7ec" fill-opacity="0.16" stroke-width="1" />
              <path d="M39 99 L30.5 95.5 L29.5 101.5 L37.5 104 Z" fill-opacity="0.95" stroke="none" />
              <path d="M27.5 112 Q35 140 29.5 168" fill="none" stroke-width="1" />
              <path d="M27.5 170 L36 171.5 L34.5 179 L26.5 177 Z" fill-opacity="0.95" stroke="none" />
              <path d="M30 246 H44 M30.5 250 H44" fill="none" stroke-width="1.2" />
            </g>
          {/each}
          <path d="M66 12 Q75 9 84 12 L82 70 Q75 72 68 70 Z" fill-opacity="0.22" stroke-width="1" />
          <path d="M40 82 Q75 70 110 82 L104 108 Q75 100 46 108 Z" fill="#6da7ec" fill-opacity="0.22" />
          <path d="M46 112 Q75 104 104 112 L104 172 Q75 178 46 172 Z" fill-opacity="0.55" stroke-width="1.1" />
          <path d="M70 113 H80 L79 122 H71 Z" fill-opacity="0.95" stroke="none" />
          <path d="M46 176 Q75 181 104 176 L105 184 Q75 191 45 184 Z" fill="#6da7ec" fill-opacity="0.16" stroke-width="1.1" />
        </g>

        <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round" stroke-linecap="round"
          stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity={danoAsa(0) >= 1 ? 0.3 : 0.32}>
          <path d="M19 20 Q22 2 45 -3 Q75 -9 105 -3 Q128 2 131 20 L125 20 Q121 9 104 5 Q75 0 46 5 Q29 9 25 20 Z" />
        </g>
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
        <rect x={x} y={y} width={L} height={ALTURA} rx={RAIO} fill="transparent" stroke={C.axis} stroke-width="1.2" class="toca"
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
    <div class="lado"><CarroDeLado tipo={TIPO} asa={asaTraseira} /></div>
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
    <Chart option={opVida} height={240} onclick={(e) => (escolhida = Array.isArray(e.value) ? `v${e.value[0]}` : escolhida)} />
  {/if}
{/if}

<style>
  .escolha { display: flex; align-items: center; gap: 10px; margin-bottom: 12px; flex-wrap: wrap; }
  .escolha strong { min-width: 70px; text-align: center; }
  .escolha input[type="range"] { flex: 1; min-width: 160px; max-width: 360px; accent-color: var(--accent, #3987e5); }
  .escolha.larga strong { width: 150px; }
  .explica { min-height: 20px; margin: -4px 0 10px; font-size: 13px; }
  .etiqueta { font-size: 12px; padding: 2px 8px; border-radius: 6px; border: 1px solid var(--border); color: var(--text2); }
  .topo { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 8px 24px; margin-bottom: 12px; }
  .comb { text-align: right; margin-left: auto; }
  .conta { display: block; font-size: 14px; color: var(--text-secondary); }
  .tempo small { display: block; font-size: 12px; color: var(--text-secondary); }
  .tempo b { font-size: 21px; font-weight: 700; }
  .carro { position: relative; display: grid; grid-template-columns: 1fr auto 1fr; grid-template-areas: "a m b" "c m d"; gap: 8px 18px;
    align-items: center; max-width: 800px; margin: 0 auto; }
  .lado { grid-area: b; align-self: start; min-width: 0; }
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
  .marca.quente { color: var(--warning, #fab219); }
  .marca.frio { color: #6da7ec; }
  .legenda-cores { display: flex; gap: 14px; flex-wrap: wrap; justify-content: center; font-size: 12px; margin-top: 12px; }
  .legenda-cores i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
  .legenda-cores .nota { flex-basis: 100%; text-align: center; }
  .sub-titulo { font-size: 14px; margin: 18px 0 4px; }
</style>
