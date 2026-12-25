<script>

  import CarroDeCima from "./CarroDeCima.svelte";
  import MapaMarcado from "./MapaMarcado.svelte";
  import { medidas, tipoDoCarro } from "./carro.js";
  import { asas } from "./pneus.js";
  import { nomeCurva } from "./curvas.js";
  import { voltasNoGrafico, contaTravou, pneusQueTravaram, leitura, de5, FORTE } from "./analise.js";
  import { C } from "./theme.js";
  import { t, lingua } from "./i18n.svelte.js";

  let { dados, classe = "", carro = "", inicial = null, guardar = () => {} } = $props();
  const VERMELHO = "#ef4b4b", AMARELO = "#e9a50c", SECO = "#c98a4b", MOLHADO = "#5f8fc9";
  const curvas = $derived(dados.curvas);
  const nome = (c) => (c.curva ? nomeCurva({ ns: [c.curva.n], ...c.curva }, lingua.atual === "en") : t("fre.freada"))
    + (c.vez > 1 ? ` (${t("fre.vez", { n: c.vez })})` : "");
  const pior = $derived(curvas.reduce((a, c, i) => (contaTravou(c) > contaTravou(curvas[a]) ? i : a), 0));
  let qual = $state(inicial);
  const sel = $derived(qual != null && qual < curvas.length ? qual : pior);
  const c = $derived(curvas[sel]);
  const escolher = (i) => { qual = i; volta = null; dedo = null; todas = false; guardar(i); };
  let todas = $state(false);
  const LIMITE = 18, FOLGA = 4;
  const total = $derived(curvas.reduce((a, x) => a + contaTravou(x), 0));
  const corDe = (n) => (n >= 3 ? VERMELHO : n ? AMARELO : "#199e70");
  const marcas = $derived(curvas.map((x) => ({ m: x.metro, texto: contaTravou(x), cor: corDe(contaTravou(x)), r: contaTravou(x) ? 13 : 9,
    nome: x.vez > 1 ? "" : nome(x), dica: t("fre.mapa_dica", { curva: nome(x), n: contaTravou(x) }) })));

  const W = 760, L = 76, R = 282;
  const temPerfil = $derived(c.metros && c.voltas.some((v) => v.perfil));
  const H = $derived(temPerfil ? 22 : 16), BARRA = $derived(temPerfil ? 17 : 9);
  const partes = $derived([false, true].map((m) => ({ m, vs: c.voltas.filter((v) => v.molhado === m) })).filter((x) => x.vs.length));
  const cabem = $derived(LIMITE * (partes.length === 1 ? 2 : 1));
  const sobram = $derived(partes.some((x) => voltasNoGrafico(x.vs, cabem).length < x.vs.length - FOLGA));
  const max = $derived(todas || !sobram ? Infinity : cabem);
  const longe = $derived(c.metros ? Math.max(...c.voltas.map((v) => v.de)) + 6 : 0);
  const perto = $derived(c.metros ? Math.min(-8, ...c.voltas.map((v) => v.ate)) - 3 : 0);
  const X = (m) => L + ((longe - Math.max(perto, Math.min(longe, m))) / (longe - perto || 1)) * (W - L - R);
  const passo = $derived(longe > 170 ? 50 : 25);
  const marcos = $derived(Array.from({ length: Math.floor(longe / passo) }, (_, k) => (k + 1) * passo));
  const linhas = $derived.by(() => {
    let y = 32;
    const out = [];
    for (const { m, vs } of partes) {
      if (partes.length > 1 || m) { out.push({ titulo: t(m ? "fre.molhado" : "fre.seco"), y }); y += 15; }
      for (const v of voltasNoGrafico(vs, max)) { out.push({ v, y }); y += H; }
      y += 14;
    }
    return { out, alto: y };
  });

  const pontos = (v) => v.perfil.freio.map((f, i) => ({ m: v.de - i * v.perfil.passo, f, s: v.perfil.volante[i] })).filter((x) => x.m >= perto);
  const area = (v, base, alto, a = Infinity, b = -Infinity) => {
    const ps = pontos(v).filter((x) => x.m <= a + 2.5 && x.m >= b - 2.5);
    return ps.length < 2 ? "" : `M${X(ps[0].m)},${base} ${ps.map((x) => `L${X(x.m)},${base - (alto * x.f) / 100}`).join(" ")} L${X(ps.at(-1).m)},${base}Z`;
  };
  const lado = (s) => t(s < 0 ? "fre.esquerda" : "fre.direita");

  const GIRO = 1.8;
  let volta = $state(null), dedo = $state(null);
  const aberta = $derived(temPerfil ? c.voltas.find((v) => v.n === volta && v.perfil) || c.voltas.findLast((v) => v.travou && v.perfil) || c.voltas.findLast((v) => v.perfil) : null);
  const TOPO = 30, FA = 104, VO = 178, VA = 34;
  const grade = $derived(aberta ? pontos(aberta) : []);
  const teto = $derived(Math.max(20, ...grade.map((x) => Math.abs(x.s))));
  const ponto = $derived(dedo == null || !grade.length ? null : grade.reduce((a, x) => (Math.abs(X(x.m) - dedo) < Math.abs(X(a.m) - dedo) ? x : a)));
  const andar = (e) => { const r = e.currentTarget.getBoundingClientRect(); dedo = ((e.clientX - r.left) / r.width) * W; };
  const frasePonto = (x) => t(x.m >= 0 ? "fre.ponto_antes" : "fre.ponto_depois", { m: de5(Math.abs(x.m)), f: x.f })
    + (Math.abs(x.s) < 2 ? t("fre.ponto_reto") : t("fre.ponto_vira", { v: Math.abs(x.s), lado: lado(x.s) }));
  const rotulo = (v) => {
    const [a, b] = v.trava.map(de5), q = t(v.travou ? "fre.travou" : "fre.quase");
    if (a <= 0) return t("fre.ja_na_curva", { q });
    if (b <= 0) return t("fre.ate_a_curva", { q, a });
    return a === b ? t("fre.num_ponto", { q, a }) : t("fre.de_a", { q, a, b });
  };

  const TIPO = $derived(tipoDoCarro(classe, carro));
  const med = $derived(medidas(TIPO));
  const vb = $derived(med.VB.split(" ").map(Number));
  const quantos = $derived(pneusQueTravaram(c));
  const conclusao = $derived(leitura(c));
</script>

{#snippet volanteVirado(x, y, r, pct, dica)}
  <g transform="translate({x} {y}) rotate({pct * GIRO}) scale({r / 10})" class="desenho-volante" data-teste="volante-virado" data-pct={pct}>
    {#if dica}<title>{dica}</title>{/if}
    <path d="M-8.6 -0.5 L-2.6 -1.4 H2.6 L8.6 -0.5 V1.6 L2.8 2.2 L1.4 8.8 H-1.4 L-2.8 2.2 L-8.6 1.6Z" class="raio" />
    <circle r="8.8" class="aro" /><path d="M-2.1 -8.55 A8.8 8.8 0 0 1 2.1 -8.55" class="topo" />
  </g>
{/snippet}

<div class="freadas" data-teste="freadas">
  <div class="lado">
    <h3>{t("fre.mapa")}</h3>
    {#if dados.mapa}
      <MapaMarcado pontos={dados.mapa} {marcas} escolhida={sel} onescolher={escolher} titulo={t("fre.mapa")} />
      <div class="muted dica">{t("fre.clique")}</div>
    {:else}
      <div class="lista-curvas">
        {#each curvas as x, i (i)}<button class="btn mini" class:ativa={i === sel} onclick={() => escolher(i)}>{nome(x)} · {contaTravou(x)}</button>{/each}
      </div>
    {/if}
    <h3>{t("fre.qual_pneu", { curva: nome(c) })}</h3>

    <svg class="carro" viewBox="{vb[0] - 6} {vb[1] + 20} {vb[2] + 12} {vb[3] - 30}" role="img"
      aria-label={t("fre.pneus_dica", { de: quantos[0], dd: quantos[1], te: quantos[2], td: quantos[3] })}>
      <CarroDeCima tipo={TIPO} asaTraseira={TIPO === "turismo" && asas(classe, carro).traseira} C={C.carro} />
      {#each med.POS as [x, y], i}
        <rect {x} {y} width={med.largo(i)} height={med.ALTURA} rx={med.RAIO} fill={quantos[i] ? VERMELHO : C.muted} fill-opacity={quantos[i] ? 1 : 0.55}
          data-teste="pneu-travou" data-n={quantos[i]} />
        <text x={x + med.largo(i) / 2} y={y + med.ALTURA / 2 + 7} text-anchor="middle" class="no-pneu">{quantos[i]}</text>
      {/each}
    </svg>
    <div class="muted dica centro">{t("fre.pneus_legenda")}</div>
  </div>

  <div class="principal">
    <div class="cabeca-curva"><b>{nome(c)}</b>
      <span class="secondary">{t("fre.chegando", { v: c.vel, n: contaTravou(c), total: c.voltas.length })}</span></div>
    {#if aberta}
      <div class="titulo-volta"><b>{t("fre.detalhe", { n: aberta.n })}</b><span class="secondary" data-teste="fre-ponto">{ponto ? frasePonto(ponto) : t("fre.passe")}</span></div>
      <svg viewBox="0 0 {W} 218" class="barras detalhe" role="img" aria-label={t("fre.detalhe", { n: aberta.n })} data-teste="fre-detalhe" onpointermove={andar} onpointerleave={() => (dedo = null)}>
        {#each [0, 50, 100] as q (q)}<line x1={L} x2={W - R} y1={FA - ((FA - TOPO) * q) / 100} y2={FA - ((FA - TOPO) * q) / 100} class="marco" /><text x={L - 6} y={FA - ((FA - TOPO) * q) / 100 + 4} text-anchor="end" class="peq">{q}%</text>{/each}
        {#each marcos as m (m)}<line x1={X(m)} x2={X(m)} y1="22" y2="212" class="marco" /><text x={X(m)} y="14" text-anchor="middle" class="forte">{m} m</text>{/each}
        <line x1={X(0)} x2={X(0)} y1="22" y2="212" class="zero" /><text x={X(0)} y="14" text-anchor="middle" class="forte">{t("fre.voce_vira")}</text>
        <path d={area(aberta, FA, FA - TOPO)} fill={aberta.molhado ? MOLHADO : SECO} fill-opacity="0.85" />
        {#if aberta.trava}<path d={area(aberta, FA, FA - TOPO, ...aberta.trava)} fill={aberta.travou ? VERMELHO : AMARELO} />{/if}
        <line x1={L} x2={W - R} y1={VO} y2={VO} class="zero" />
        <polyline points={grade.map((x) => `${X(x.m)},${VO + (VA * x.s) / teto}`).join(" ")} class="volante" />
        <text x={L - 6} y={VO - VA + 6} text-anchor="end" class="peq">{t("fre.esq")}</text><text x={L - 6} y={VO + VA} text-anchor="end" class="peq">{t("fre.dir")}</text>
        <text x={W - R + 14} y={(TOPO + FA) / 2 + 4} class="forte">{t("fre.leg.freio")}</text><text x={W - R + 14} y={VO - 3} class="forte">{t("fre.leg.volante")}</text>
        <text x={W - R + 14} y={VO + 13} class="peq">{aberta.volante ? t("fre.maximo", { v: aberta.volante, lado: lado(aberta.lado) }) : t("fre.reto")}</text>
        {@render volanteVirado(W - 32, VO, 27, ponto ? ponto.s : aberta.volante * aberta.lado, "")}
        {#if ponto}<line x1={X(ponto.m)} x2={X(ponto.m)} y1="22" y2="212" class="virou" /><circle cx={X(ponto.m)} cy={FA - ((FA - TOPO) * ponto.f) / 100} r="4" class="bola" /><circle cx={X(ponto.m)} cy={VO + (VA * ponto.s) / teto} r="4" class="bola" />{/if}
      </svg>
      <div class="titulo-volta"><b>{t("fre.cada_volta")}</b><span class="secondary">{t("fre.clique_volta")}</span></div>
    {/if}
    {#if c.metros}
      <svg viewBox="0 0 {W} {linhas.alto}" class="barras" role="img" aria-label={t("fre.barras")}>
        {#each marcos as m (m)}
          <line x1={X(m)} x2={X(m)} y1="22" y2={linhas.alto - 14} class="marco" /><text x={X(m)} y="14" text-anchor="middle" class="forte">{m} m</text>
        {/each}
        <line x1={X(0)} x2={X(0)} y1="22" y2={linhas.alto - 14} class="zero" /><text x={X(0)} y="14" text-anchor="middle" class="forte">{t("fre.voce_vira")}</text>
        <text x={W - R + 40} y="14" text-anchor="middle" class="forte">{t("fre.freio")}</text>
        <text x={W - R + 96} y="14" text-anchor="middle" class="forte">{t("fre.volante")}</text>
        {#each linhas.out as l, i (i)}
          {#if l.titulo}<text x="0" y={l.y + 3} class="forte">{l.titulo}</text>
          {:else}
            {@const v = l.v}{@const ruim = v.travou || v.quase}
            {#if v.perfil}<rect x="0" y={l.y - 2} width={W} height={H} rx="4" class="linha" class:sel={v === aberta} role="button" tabindex="0" aria-label={t("fre.detalhe", { n: v.n })} data-teste="fre-volta"
                onclick={() => (volta = v.n)} onkeydown={(e) => e.key === "Enter" && (volta = v.n)} />{/if}
            <text x={L - 34} y={l.y + 10} text-anchor="end" class="peq">{t("fre.volta", { n: v.n })}</text>
            <text x={X(v.de) - 5} y={l.y + 10} text-anchor="end" class="peq claro">{de5(v.de)}</text>
            {#if v.perfil}<path d={area(v, l.y + BARRA, BARRA)} fill={v.molhado ? MOLHADO : SECO} fill-opacity={ruim ? 0.6 : 0.85} class="passa" />
            {:else}<rect x={X(v.de)} y={l.y + 2} width={Math.max(1, X(v.ate) - X(v.de))} height="9" rx="2" fill={v.molhado ? MOLHADO : SECO} fill-opacity={ruim ? 0.5 : 0.85} />{/if}
            {#if ruim}
              {#if v.perfil}<path d={area(v, l.y + BARRA, BARRA, ...v.trava)} fill={v.travou ? VERMELHO : AMARELO} class="passa" />
              {:else}<rect x={X(v.trava[0])} y={l.y} width={Math.max(5, X(v.trava[1]) - X(v.trava[0]))} height="13" rx="2" fill={v.travou ? VERMELHO : AMARELO} />{/if}
              <text x={W - R + 128} y={l.y + 10} class="peq" style:fill={v.travou ? VERMELHO : AMARELO}>{rotulo(v)}</text>
            {/if}
            {#if v.vira != null}<line x1={X(v.vira)} x2={X(v.vira)} y1={l.y - 1} y2={l.y + BARRA + 1} class="virou" />{/if}
            <text x={W - R + 40} y={l.y + 10} text-anchor="middle" class="peq" class:cheio={v.freio >= FORTE}>{v.freio == null ? "—" : `${v.freio}%`}</text>
            {#if v.perfil}
              {@render volanteVirado(W - R + 82, l.y + 7, 8.5, v.volante * v.lado, v.lado ? `${v.volante}% ${lado(v.lado)}` : t("fre.reto"))}
              <text x={W - R + 97} y={l.y + 11} class="peq">{v.volante}%</text>
            {:else}<text x={W - R + 96} y={l.y + 10} text-anchor="middle" class="peq">{v.volante}%</text>{/if}
          {/if}
        {/each}
      </svg>
      {#if sobram}<button class="btn mini" onclick={() => (todas = !todas)}>{t(todas ? "fre.menos" : "fre.todas", { n: c.voltas.length })}</button>{/if}
      <div class="muted dica">{t("fre.ajuda")}{temPerfil ? ` ${t("fre.ajuda_pedal")}` : ""}</div>
      <div class="legenda">
        {#if partes.some((x) => !x.m)}<span><i style:background={SECO}></i>{t("fre.leg.seco")}</span>{/if}
        {#if partes.some((x) => x.m)}<span><i style:background={MOLHADO}></i>{t("fre.leg.molhado")}</span>{/if}
        <span><i style:background={VERMELHO}></i>{t("fre.leg.travou")}</span><span><i style:background={AMARELO}></i>{t("fre.leg.quase")}</span>
        <span><i class="risco"></i>{t("fre.leg.virou")}</span>
      </div>
    {:else}

      <div class="sem-metros">{t("fre.sem_metros")}</div>
      <div class="simples">
        {#each c.voltas as v (v.n)}
          <span class="chip" class:travou={v.travou} class:quase={v.quase} title={t(v.travou ? "fre.leg.travou" : v.quase ? "fre.leg.quase" : "fre.limpa")}>{v.n}</span>
        {/each}
      </div>
      <div class="legenda"><span><i style:background={VERMELHO}></i>{t("fre.leg.travou")}</span><span><i style:background={AMARELO}></i>{t("fre.leg.quase")}</span></div>
    {/if}
    {#if conclusao}<div class="conclusao"><b>{t("fre.tirar")}</b> {t(conclusao.chave, conclusao.vars)}</div>
    {:else if !total}<div class="conclusao">{t("fre.nenhuma")}</div>{/if}
    {#if c.metros}<div class="muted dica">{t("fre.precisao")}</div>{/if}
  </div>
</div>

<style>
  .freadas { display: grid; grid-template-columns: minmax(260px, 350px) minmax(0, 1fr); gap: 26px; margin-top: 6px; }
  @media (max-width: 1050px) { .freadas { grid-template-columns: 1fr; } }
  h3 { font-size: 13px; margin: 0 0 6px; }
  .carro { display: block; width: 150px; margin: 4px auto; }
  .no-pneu { fill: #fff; font-size: 21px; font-weight: 700; }
  .dica { font-size: 12px; margin: 6px 0 14px; }
  .dica.centro { text-align: center; }
  .cabeca-curva { display: flex; justify-content: space-between; align-items: baseline; gap: 14px; flex-wrap: wrap; margin-bottom: 8px; }
  .cabeca-curva b { font-size: 19px; }
  .barras { display: block; width: 100%; height: auto; }
  .barras text { fill: var(--text-secondary); font-size: 12px; }
  .barras .peq { font-size: 11px; }
  .barras .forte { fill: var(--text-primary); font-weight: 600; }
  .barras .claro { fill: var(--text-primary); }
  .barras .cheio { fill: var(--text-primary); font-weight: 700; }
  .marco { stroke: var(--border-strong); stroke-dasharray: 3 4; }
  .zero { stroke: var(--text-muted); stroke-opacity: 0.6; }
  .titulo-volta { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 14px; font-size: 13px; margin-top: 6px; font-variant-numeric: tabular-nums; }
  .detalhe { margin-bottom: 8px; cursor: crosshair; }
  .barras .peq, .passa { pointer-events: none; }
  .linha { fill: transparent; cursor: pointer; outline: none; } .linha:hover, .linha:focus-visible, .linha.sel { fill: var(--surface-3); }
  .volante { fill: none; stroke: var(--text-primary); stroke-width: 2.2; stroke-linejoin: round; }
  .desenho-volante .aro { fill: none; stroke: var(--text-secondary); stroke-width: 2.4; } .desenho-volante .raio { fill: var(--text-muted); }
  .desenho-volante .topo { fill: none; stroke: #ef4b4b; stroke-width: 3; }
  .bola { fill: var(--surface-1); stroke: var(--text-primary); stroke-width: 2; }
  .virou { stroke: var(--text-primary); stroke-width: 2.5; }
  .legenda { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 12.5px; color: var(--text-secondary); }
  .legenda i { display: inline-block; width: 11px; height: 11px; border-radius: 3px; margin-right: 6px; vertical-align: -1px; }
  .legenda i.risco { width: 3px; height: 13px; border-radius: 1px; background: var(--text-primary); }
  .conclusao { border-left: 3px solid var(--brand); background: var(--surface-2); border-radius: 0 10px 10px 0; padding: 11px 16px;
               margin-top: 14px; line-height: 1.5; }
  .sem-metros { color: var(--text-secondary); margin: 6px 0 12px; line-height: 1.5; }
  .simples { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 12px; }
  .chip { min-width: 30px; text-align: center; padding: 5px 7px; border-radius: 7px; background: var(--surface-2); font-size: 12.5px;
          font-variant-numeric: tabular-nums; }
  .chip.travou { background: #ef4b4b; color: #fff; font-weight: 700; }
  .chip.quase { background: #e9a50c; color: #16120a; font-weight: 700; }
  .lista-curvas { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
  .lista-curvas .ativa { border-color: var(--brand); color: var(--brand); }
</style>
