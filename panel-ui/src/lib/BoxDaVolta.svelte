<script>

  import CarroDeCima from "./CarroDeCima.svelte";
  import ServicosDoBox from "./ServicosDoBox.svelte";
  import { BASE, PRATA, medidas, pintar } from "./carro.js";
  import * as F from "./fmt.js";
  import { t } from "./i18n.svelte.js";

  let { box, tipo, asaTraseira = false } = $props();

  const LARG = 268, TOPO = 14, BASE_Y = 532, H = BASE_Y - TOPO;
  const GAR = 20, FILA = 21, PISTA = 19, XG = 2, XV = XG + GAR, XP = XV + FILA, XM = XP + PISTA, CX = XP + PISTA / 2, CV = XV + FILA / 2;

  const XR = XM + 4, RETA = 26, XF = XR + RETA;
  const LX = 106, LL = 162, LA = 230, X = LX + LL / 2, Y = 113;
  const uid = Math.random().toString(36).slice(2, 8);

  const y = (m) => BASE_Y - (H * m) / box.total;
  const ini = $derived(box.total * 0.1), fim = $derived(box.total * 0.87);
  const n = $derived(Math.max(16, Math.min(30, Math.round((fim - ini) / 12))));
  const dm = $derived((fim - ini) / n), h = $derived((H * dm) / box.total);
  const minha = $derived(box.vaga == null ? -1 : Math.max(0, Math.min(n - 1, Math.floor((box.vaga - ini) / dm))));
  const centro = (i) => y(ini + dm * (i + 0.5));
  const yv = $derived(minha < 0 ? 0 : centro(minha)), yl = $derived(box.linha == null ? null : y(box.linha));
  const parou = $derived(box.fase === "parou");

  const ty = $derived.by(() => {
    const livre = (v) => Math.max(TOPO + 14, Math.min(BASE_Y - LA - 34, v));
    const v = livre(yv - 115);
    if (yl == null || yl < v - 8 || yl > v + LA + 26) return v;
    const cima = yl - LA - 30, baixo = yl + 14;
    return yv < yl ? (cima >= TOPO + 14 ? cima : livre(baixo)) : (baixo <= BASE_Y - LA - 34 ? baixo : livre(cima));
  });

  const med = $derived(medidas(tipo)), vb = $derived(med.VB.split(" ").map(Number));
  const alto = $derived({ formula: 190, prototipo: 182, kart: 118, caminhao: 185 }[tipo] || 175), E = $derived(alto / vb[3]);
  const aberto = $derived(tipo === "formula" || tipo === "kart");
  const fora = (i) => (aberto ? 0 : i % 2 ? 7 : -7);
  const rodas = $derived(med.POS.map(([px, py], i) => ({ i, x: px + fora(i), y: py, l: med.largo(i), lado: i % 2 ? 1 : -1 })));
  const naTela = (r) => [X + (r.x + (r.lado > 0 ? r.l : 0) - 101) * E + r.lado * 17, Y + (r.y + med.ALTURA / 2 - vb[1] - vb[3] / 2) * E];

  const litros = $derived(F.numero(box.litros, { maximumFractionDigits: 1 }));
  const seg = $derived(F.numero(box.parado, { minimumFractionDigits: 1, maximumFractionDigits: 1 }));
  const titulo = $derived(parou ? t("pit.parou", { s: seg }) : t(`pit.${box.fase}`));
  const sub = $derived(parou ? [box.pneus.length ? t(box.pneus.length === 1 ? "pit.pneu" : "pit.pneus", { n: box.pneus.length }) : t("pit.sem_pneus"),
    box.litros ? t("pit.litros", { l: litros }) : t("pit.sem_litros")].join(" · ")
    : box.fase === "entrou" ? t("pit.entrou_sub") : box.fase === "saiu" ? t("pit.saiu_sub") : t(box.fase === "abandonou" ? "pit.abandonou_sub" : box.pagou ? "pit.pagou" : "pit.passou_sub"));
</script>

{#snippet mecanico(mx, my, gira, k = 1)}

  <g transform="translate({mx} {my}) rotate({gira}) scale({k})" stroke-linecap="round" stroke-linejoin="round" fill="none">
    <path d="M-3.4 5 L-7 12 L-4.6 17 M3.4 5 L7.4 11 L6.4 17" stroke="#1f4f9c" stroke-width="4.6" />
    <path d="M-4.8 17 L-4 19.6 M6.4 17 L6 19.6" stroke="#0d1014" stroke-width="4.4" />
    <path d="M-8 -1 Q0 -6.5 8 -1 L5.4 8 Q0 10.5 -5.4 8Z" fill="#2f6fd0" stroke="#fff" stroke-opacity=".45" stroke-width=".7" />
    <path d="M-5.9 3 Q0 6 5.9 3" stroke="#f3f4f6" stroke-width="1.6" />
    <path d="M-7 -1 Q-10 -7 -5.4 -11 M7 -1 Q10 -7 5.4 -11" stroke="#2f6fd0" stroke-width="4" />
    <circle cx="-5" cy="-12" r="2.1" fill="#0d1014" /><circle cx="5" cy="-12" r="2.1" fill="#0d1014" />
    <circle cy="-3.4" r="5.3" fill="#f3f4f6" stroke="#9aa3ae" stroke-width=".7" />
    <path d="M0 -8.6 V1.6" stroke="#e5484d" stroke-width="2.4" /><path d="M-4 -5.6 Q0 -9.4 4 -5.6" stroke="#14181d" stroke-width="2.2" />
  </g>
{/snippet}

{#snippet pneuNoChao(px, py)}
  <g transform="translate({px} {py})">
    <circle r="8" fill="#0b0d10" stroke="#59606b" stroke-width=".9" /><circle r="4.5" fill="#8b939e" /><circle r="3.4" fill="#23282f" />
    {#each [0, 72, 144, 216, 288] as a (a)}<path d="M0 0 V-4" transform="rotate({a})" stroke="#c3cad3" stroke-width="1.3" />{/each}
  </g>
{/snippet}

{#snippet carrinho(px, py, k = 1)}
  <g transform="translate({px} {py}) scale({k})" data-teste="pit-carrinho">
    <rect x="-4.6" y="-10" width="9.2" height="20" rx="3.4" fill={PRATA[1]} stroke={PRATA[5]} stroke-width=".9" />
    <path d="M-3 -4 H3 L2.4 -1 H-2.4Z M-2.6 5 H2.6" fill="#14181d" stroke="#14181d" stroke-width="1" />
  </g>
{/snippet}

{#snippet seta(de, ate)}
  {#if de - ate > 14}<path d="M{CX} {de} V{ate + 3} M{CX - 4} {ate + 7} L{CX} {ate + 1} L{CX + 4} {ate + 7}" class="rota" />{/if}
{/snippet}

<div class="pit" data-teste="pit-lane" data-fase={box.fase}>
  {#if (parou && box.servicos) || (box.fase === "passou" && box.pista) || box.fase === "abandonou"}
    <ServicosDoBox {box} />
  {:else}
    <strong data-teste="pit-titulo">{titulo}</strong>
    <small>{sub}</small>
  {/if}
  {#if box.total}
  <svg viewBox="0 0 {LARG} 546" width={LARG} height="546" role="img" aria-label="{titulo}. {sub}">
    <defs>
      <pattern id="xadrez-{uid}" width="6" height="6" patternUnits="userSpaceOnUse" patternTransform="translate({XR + 3} {yl == null ? 0 : yl - 4.5})">
        <rect width="6" height="6" fill="#e9ecef" /><path d="M0 0h3v3H0zM3 3h3v3H3z" fill="#15181c" />
      </pattern>
      <clipPath id="lupa-{uid}"><rect x={LX} y="0" width={LL} height={LA} rx="10" /></clipPath>
    </defs>

    <path d="M{XV} {y(fim) - 4} L{XP} {y(fim) - 32} V{TOPO} H{XM} V{BASE_Y} H{XP} V{y(ini) + 32} L{XV} {y(ini) + 4}Z" fill="#23272d" />
    <g data-teste="pit-reta">
      <rect x={XR} y={TOPO} width={RETA} height={H} fill="#2f343b" />
      <path d="M{XR + 2.5} {TOPO} V{BASE_Y} M{XF - 2.5} {TOPO} V{BASE_Y}" stroke="#f3f4f6" stroke-width="1.2" opacity=".75" />
    </g>
    <path d="M{XM + 2} {TOPO} V{BASE_Y}" stroke="#7d8590" stroke-width="4" />
    <path d="M{XP} {y(fim)} V{y(ini)}" stroke="#f3f4f6" stroke-width="1" stroke-dasharray="6 5" opacity=".5" />
    {#each { length: n } as _, i (i)}
      {@const c = centro(i)}
      <rect x={XG} y={c - h / 2 + 1} width={GAR - 2} height={h - 2} rx="2" fill={i === minha ? "#e5484d" : "#2b3037"}
        stroke={i === minha ? "#ff9a9d" : "#454c56"} stroke-width=".8" />
      <path d="M{XV + 3} {c - h / 2 + 1.5} H{XP - 3}" stroke="#59606b" stroke-width="1" />
    {/each}
    {#if minha >= 0}<rect x={XV + 1.5} y={yv - h / 2 + 1.5} width={FILA - 3} height={h - 2} fill="#e5484d" fill-opacity=".18" stroke="#e5484d" stroke-width="1.2" data-teste="pit-vaga" />{/if}
    {#if yl != null}
      <rect x={XR + 3} y={yl - 4.5} width={RETA - 6} height="9" fill="url(#xadrez-{uid})" data-teste="pit-linha" />
      <path d="M{XF + 2} {yl} H{XF + 7}" stroke="#8b939e" /><text x={XF + 10} y={yl + 4}>{t("pit.linha")}</text>
    {/if}
    {#if yl == null || yl > TOPO + 24}<text x={XF + 10} y={TOPO + 9} class="fraco">{t("pit.saida")}</text>{/if}
    {#if yl == null || yl < BASE_Y - 14}<text x={XF + 10} y={BASE_Y} class="fraco">{t("pit.entrada")}</text>{/if}

    {#if parou}
      <path d="M{CX} {yl != null && yl > yv + 24 ? yl - 5 : BASE_Y - 4} V{yv + 22} Q{CX} {yv + 14} {CV + 2} {yv + 12}" class="rota" />
      {@render carrinho(CV, yv, 0.86)}

      <path d="M{XP - 2} {yv - h / 2} L{LX} {ty + 26} V{ty + LA - 26} L{XP - 2} {yv + h / 2}Z" fill="#e5484d" fill-opacity=".1" />
      <path d="M{XP - 2} {yv - h / 2} L{LX} {ty + 26} M{XP - 2} {yv + h / 2} L{LX} {ty + LA - 26}" stroke="#e5484d" stroke-opacity=".6" />
      <g transform="translate(0 {ty})" data-teste="pit-lupa">
        <g clip-path="url(#lupa-{uid})">
          <rect x={LX} width={LL} height={LA} fill="#262a31" />
          <path d="M{X - 57} 22 h18 M{X - 57} 208 h18 M{X + 39} 22 h18 M{X + 39} 208 h18 M{X - 57} 22 V208 M{X + 57} 22 V208" stroke="#e8b321" stroke-width="2.6" fill="none" />
          <svg x={X - (101 - vb[0]) * E} y={Y - alto / 2} width={vb[2] * E} height={alto} viewBox={med.VB}>
            {#if aberto}
              {#each rodas as r (r.i)}
                {@const dentro = r.lado > 0 ? r.x : r.x + r.l}
                <path d="M{dentro} {r.y + med.ALTURA * 0.3} L101 {r.y + med.ALTURA * 0.2} M{dentro} {r.y + med.ALTURA * 0.65} L101 {r.y + med.ALTURA * 0.8}" stroke="#8b939e" stroke-width="3.4" />
              {/each}
            {/if}
            {#each rodas as r (r.i)}
              <rect x={r.x} y={r.y} width={r.l} height={med.ALTURA} rx={med.RAIO} fill="#0b0d10" stroke={box.pneus.includes(r.i) ? "#35c46a" : "#9aa3ae"} stroke-width={box.pneus.includes(r.i) ? 5 : 3} />
              <path d="M{r.x + r.l / 3} {r.y + 8} v{med.ALTURA - 16} M{r.x + (r.l * 2) / 3} {r.y + 8} v{med.ALTURA - 16}" stroke="#3a4048" stroke-width="3" />
            {/each}
            {#key tipo}<g use:pintar><CarroDeCima {tipo} {asaTraseira} C={BASE} /></g>{/key}
          </svg>
          {#each rodas.filter((r) => box.pneus.includes(r.i)) as r (r.i)}
            {@const m = naTela(r)}
            <g data-teste="pit-mecanico">{@render mecanico(m[0], m[1], r.lado * -90)}</g>
            {@render pneuNoChao(X + r.lado * 67, m[1] + (r.i < 2 ? -27 : 27))}
          {/each}
          {#if box.litros}

            <g data-teste="pit-mangueira">
              <path d="M{LX} {Y + 24} Q{LX + 14} {Y + 24} {LX + 20} {Y + 4} T{X - 24} {Y + 6}" stroke="#0b0d10" stroke-width="6" fill="none" stroke-linecap="round" />
              <path d="M{LX} {Y + 24} Q{LX + 14} {Y + 24} {LX + 20} {Y + 4} T{X - 24} {Y + 6}" stroke="#e8872e" stroke-width="3" fill="none" stroke-linecap="round" />
              {@render mecanico(X - 46, Y + 4, 90)}
            </g>
          {/if}
          {@render mecanico(X, Y - alto / 2 - 9, 180, 0.92)}
          <path d="M{X - 5} {Y - alto / 2 + 4} h10" stroke="#e8b321" stroke-width="3" />
        </g>
        <rect x={LX} width={LL} height={LA} rx="10" fill="none" stroke="#e5484d" stroke-width="1.6" />
        <text x={X} y={LA + 17} text-anchor="middle" class="vaga">{t("pit.vaga")}</text>
      </g>
    {:else}
      {#if box.fase === "abandonou"}
        {@render carrinho(CX, BASE_Y - 12)}
      {:else if box.fase === "saiu" || box.corta === "desde"}
        {@render seta(yl == null ? BASE_Y - 24 : yl - 6, TOPO + 26)}{@render carrinho(CX, TOPO + 14)}
      {:else}
        {@render seta(BASE_Y - 24, (box.fase === "entrou" || box.corta === "ate") && yl != null ? yl + 6 : TOPO + 6)}{@render carrinho(CX, BASE_Y - 12)}
      {/if}
      {#if minha >= 0 && (yl == null || Math.abs(yl - yv) > 13)}
        <path d="M{XP + 2} {yv} H{XF + 7}" stroke="#e5484d" /><text x={XF + 10} y={yv + 4} class="vaga">{t("pit.vaga")}</text>
      {/if}
    {/if}
  </svg>
  {/if}
</div>

<style>
  .pit { width: 268px; flex: none; }
  .pit strong { display: block; font-size: 15px; }
  .pit small { display: block; font-size: 12px; min-height: 32px; margin-top: 2px; color: var(--text-secondary); }
  .pit svg { display: block; }
  text { font-size: 11px; fill: var(--text-secondary); }
  .fraco { opacity: 0.8; }
  .vaga { fill: #e5484d; font-weight: 600; }
  .rota { stroke: #ff7277; stroke-width: 1.6; stroke-dasharray: 4 3; fill: none; }
</style>
