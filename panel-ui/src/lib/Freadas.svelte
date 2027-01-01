<script>

  import CarroDeCima from "./CarroDeCima.svelte";
  import MapaMarcado from "./MapaMarcado.svelte";
  import { medidas, tipoDoCarro } from "./carro.js";
  import { asas } from "./pneus.js";
  import { nomeCurva } from "./curvas.js";
  import { voltasDaLista, ORDENS_DA_LISTA, contaTravou, pneusQueTravaram, leitura, pontosDaFreada, degrausDoVolante, de5, FORTE } from "./analise.js";
  import { C } from "./theme.js";
  import { api } from "./api.svelte.js";
  import { t, lingua } from "./i18n.svelte.js";

  let { dados, sid = "", classe = "", carro = "", inicial = null, guardar = () => {} } = $props();
  const VERMELHO = "#ef4b4b", AMARELO = "#e9a50c", ROXO = "#b47bff";
  const corTrava = (v) => (v.leve ? AMARELO : ROXO);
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

  let ordem = $state("volta"), quais = $state("");

  let largura = $state(760);
  const W = $derived(Math.max(620, Math.round(largura))), L = 76, R = 262;
  const temPerfil = $derived(c.metros && c.voltas.some((v) => v.perfil));
  const H = $derived(temPerfil ? 34 : 16), BARRA = $derived(temPerfil ? 25 : 9);
  const MEIO = $derived(temPerfil ? 17 : 10);
  const lista = $derived(voltasDaLista(c.voltas, ordem, quais));
  const partes = $derived([false, true].map((m) => ({ m, vs: lista.filter((v) => v.molhado === m) })).filter((x) => x.vs.length));
  const cabem = $derived(LIMITE * (partes.length === 1 ? 2 : 1));
  const sobram = $derived(partes.some((x) => x.vs.length > cabem + FOLGA));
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
      for (const v of vs.slice(0, max)) { out.push({ v, y }); y += H; }
      y += 14;
    }
    return { out, alto: y };
  });

  const pontos = (v) => v.perfil.freio.map((f, i) => ({ m: v.de - i * v.perfil.passo, f, s: v.perfil.volante[i] })).filter((x) => x.m >= perto);
  const linha = (ps, x, base, alto, k = "f") => ps.map((q, i) => `${i ? "L" : "M"}${x(q.m).toFixed(1)},${(base - (alto * q[k]) / 100).toFixed(1)}`).join(" ");
  const area = (ps, x, base, alto, k = "f") => (ps.length < 2 ? "" : `${linha(ps, x, base, alto, k)} L${x(ps.at(-1).m)},${base} L${x(ps[0].m)},${base}Z`);

  const virando = (v) => pontos(v).filter((x) => v.vira != null && x.m <= v.vira + 2.5 && x.m >= v.ate - 2.5);
  const lado = (s) => t(s < 0 ? "fre.esquerda" : "fre.direita");

  const GIRO = 1.8;
  let volta = $state(null), dedo = $state(null);

  const abre = (vs) => vs.find((v) => v.n === volta && v.perfil) || vs.find((v) => v.travou && v.perfil) || vs.find((v) => v.perfil);
  const aberta = $derived(temPerfil ? abre(lista) || abre(c.voltas) : null);

  let telemetria = $state.raw({ n: null, tr: null });
  $effect(() => {
    const n = aberta?.n, s = sid;
    if (n == null || !s || telemetria.n === n) return;
    let vale = true;
    api("tracado", s, n).then((tr) => { if (vale) telemetria = { n, tr }; }).catch(() => {});
    return () => (vale = false);
  });
  const TOPO = 44, FA = 214, VT = 262, VO = 372, FIM = 384, DR = 18;
  const grade = $derived(aberta ? pontosDaFreada(aberta, c.zero, telemetria.n === aberta.n ? telemetria.tr : null) : []);
  const DE = $derived(grade.length ? grade[0].m : 0), ATE = $derived(grade.length ? grade.at(-1).m : 0);
  const XD = (m) => L + ((DE - m) / (DE - ATE || 1)) * (W - L - DR);
  const passoD = $derived(DE > 130 ? 50 : 25);
  const marcosD = $derived(Array.from({ length: Math.floor(Math.max(0, DE) / passoD) }, (_, k) => (k + 1) * passoD));
  const trail = $derived(aberta?.vira == null ? [] : grade.filter((x) => x.m <= aberta.vira + 2.5 && x.m >= aberta.ate - 2.5));
  const temAcel = $derived(grade.some((x) => x.a != null));

  const mao = $derived(aberta?.lado || 1);
  const virado = $derived(grade.filter((x) => x.s != null));
  const altoV = $derived(Math.max(20, ...virado.map((x) => x.s * mao))), baixoV = $derived(Math.min(0, ...virado.map((x) => x.s * mao)));
  const YV = (s) => VT + ((altoV - s * mao) / (altoV - baixoV)) * (VO - VT);
  const degraus = $derived.by(() => {
    const ds = degrausDoVolante(grade, mao, aberta?.vira ?? Infinity), out = [];
    ds.forEach((d, i) => { if (!i || i === ds.length - 1 || XD(d.m) - XD(out.at(-1).m) > 44 && XD(ds.at(-1).m) - XD(d.m) > 44) out.push(d); });
    return out;
  });
  const areaV = $derived(virado.length < 2 ? "" : `M${XD(virado[0].m)},${YV(0)} ${virado.map((x) => `L${XD(x.m)},${YV(x.s)}`).join(" ")} L${XD(virado.at(-1).m)},${YV(0)}Z`);
  const ponto = $derived(dedo == null || !grade.length ? null : grade.reduce((a, x) => (Math.abs(XD(x.m) - dedo) < Math.abs(XD(a.m) - dedo) ? x : a)));
  const andar = (e) => { const r = e.currentTarget.getBoundingClientRect(); dedo = ((e.clientX - r.left) / r.width) * W; };
  const fraseVolante = (s) => (Math.abs(s) < 2 ? t("fre.volante_reto") : `${Math.abs(s)}% ${lado(s)}`);
  const rotulo = (v) => t(v.leve ? "fre.leve" : "fre.travou");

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

  <div class="principal" bind:clientWidth={largura}>
    <div class="cabeca-curva"><b>{nome(c)}</b>
      <span class="secondary">{t("fre.chegando", { v: c.vel, n: contaTravou(c), total: c.voltas.length })}</span></div>
    {#if aberta}
      <div class="titulo-volta"><b>{t("fre.detalhe", { n: aberta.n })}</b><span class="secondary">{t("fre.passe")}</span></div>
      <div class="legenda">
        {#if temAcel}<span><i class="traco" style:background={C.good}></i>{t("fre.leg.acel")}</span>{/if}
        <span><i class="traco" style:background={C.freio}></i>{t("fre.leg.freio")}</span>
        {#if trail.length > 1}<span><i style:background={C.freio} style:opacity="0.45"></i>{t("fre.leg.trail")}</span>{/if}
        <span><i class="cinza"></i>{t("fre.leg.volante")}</span>
      </div>
      <div class="quadro">
      <svg viewBox="0 0 {W} {FIM}" class="barras detalhe" role="img" aria-label={t("fre.detalhe", { n: aberta.n })} data-teste="fre-detalhe" onpointermove={andar} onpointerleave={() => (dedo = null)}>
        {#each [0, 50, 100] as q (q)}<line x1={L} x2={W - DR} y1={FA - ((FA - TOPO) * q) / 100} y2={FA - ((FA - TOPO) * q) / 100} class="marco" /><text x={L - 6} y={FA - ((FA - TOPO) * q) / 100 + 4} text-anchor="end" class="peq">{q}%</text>{/each}
        {#each marcosD as m (m)}<line x1={XD(m)} x2={XD(m)} y1="20" y2={VO} class="marco" /><text x={XD(m)} y="14" text-anchor="middle" class="forte">{m} m</text>{/each}
        <line x1={XD(0)} x2={XD(0)} y1="20" y2={VO} class="zero" /><text x={XD(0)} y="14" text-anchor="middle" class="forte">{t("fre.voce_vira")}</text>
        {#if aberta.trava}
          {@const x0 = XD(aberta.trava[0])}{@const lt = Math.max(8, XD(aberta.trava[1]) - x0)}
          <rect x={x0} y={TOPO - 8} width={lt} height={FA - TOPO + 8} fill={corTrava(aberta)} fill-opacity={aberta.leve ? 0.28 : 0.42} data-teste="fre-trava" />
          <rect x={x0} y={TOPO - 8} width={lt} height="5" fill={corTrava(aberta)} />
          <text x={x0 + lt / 2} y={TOPO - 13} text-anchor="middle" class="trava" style:fill={corTrava(aberta)}>{rotulo(aberta)}</text>
        {/if}
        <path d={area(trail, XD, FA, FA - TOPO)} fill={C.freio} fill-opacity="0.32" data-teste="fre-trail" />
        {#if temAcel}<path d={linha(grade, XD, FA, FA - TOPO, "a")} class="pedal acel" stroke={C.good} data-teste="fre-acel" />{/if}
        <path d={area(grade, XD, FA, FA - TOPO)} fill={C.freio} fill-opacity="0.16" /><path d={linha(grade, XD, FA, FA - TOPO)} class="pedal" stroke={C.freio} data-teste="fre-linha" />
        <text x={L} y={VT - 22} class="forte">{t(aberta.lado ? "fre.volante_lado" : "fre.leg.volante", { lado: lado(mao) })}</text>
        <path d={areaV} class="area-volante" /><polyline points={virado.map((x) => `${XD(x.m)},${YV(x.s)}`).join(" ")} class="volante" />
        <line x1={L} x2={W - DR} y1={YV(0)} y2={YV(0)} class="zero" />
        {#each degraus as d, i (d.m)}
          <line x1={XD(d.m)} x2={XD(d.m)} y1={YV(d.v * mao)} y2={YV(0)} class="degrau" /><circle cx={XD(d.m)} cy={YV(d.v * mao)} r="3.5" class="bola" />
          <text x={XD(d.m) - 6} y={YV(d.v * mao) - 7} text-anchor="end" class="degrau-texto" data-teste="fre-degrau">{i ? "" : `${t("fre.comecou_virar")} `}{d.v}%</text>
        {/each}
        {#if ponto}<line x1={XD(ponto.m)} x2={XD(ponto.m)} y1="20" y2={VO} class="virou" />
          {#if ponto.a != null}<circle cx={XD(ponto.m)} cy={FA - ((FA - TOPO) * ponto.a) / 100} r="4" class="bola" style:stroke={C.good} />{/if}
          <circle cx={XD(ponto.m)} cy={FA - ((FA - TOPO) * ponto.f) / 100} r="4" class="bola" style:stroke={C.freio} />
          {#if ponto.s != null}<circle cx={XD(ponto.m)} cy={YV(ponto.s)} r="4" class="bola" />{/if}{/if}
      </svg>
      {#if ponto}
        <div class="balao" data-teste="fre-ponto" style:left="{(100 * XD(ponto.m)) / W}%" class:antes={XD(ponto.m) > W * 0.6}>
          <b>{t(ponto.m >= 0 ? "fre.ponto_antes" : "fre.ponto_depois", { m: Math.round(Math.abs(ponto.m)) })}</b>
          {#if ponto.a != null}<span style:color={C.good}>{t("fre.leg.acel")}</span><em>{ponto.a}%</em>{/if}
          <span style:color={C.freio}>{t("fre.leg.freio")}</span><em>{ponto.f}%</em>
          {#if ponto.s != null}<span>{t("fre.leg.volante")}</span><em class="com-volante"><svg viewBox="-13 -13 26 26" width="26" height="26" aria-hidden="true">{@render volanteVirado(0, 0, 11, ponto.s, "")}</svg>{fraseVolante(ponto.s)}</em>{/if}
        </div>
      {/if}
      </div>
    {/if}
    <div class="titulo-volta"><b>{t("fre.cada_volta")}</b>{#if aberta}<span class="secondary">{t("fre.clique_volta")}</span>{/if}</div>
    <div class="filtros-volta">
      <div class="escolha" role="group" aria-label={t("fre.quais")}>
        {#each [["", c.voltas.length], ["travou", contaTravou(c)], ["limpa", c.voltas.length - contaTravou(c)]] as [k, n] (k)}
          <button type="button" class:s={quais === k} aria-pressed={quais === k} onclick={() => (quais = k)} data-teste="fre-quais-{k || "todas"}">{t(`fre.quais.${k || "todas"}`)} <em>{n}</em></button>
        {/each}
      </div>
      {#if c.metros}<label>{t("fre.ordem")}<select bind:value={ordem} data-teste="fre-ordem">{#each ORDENS_DA_LISTA as o (o)}<option value={o}>{t(`fre.ordem.${o}`)}</option>{/each}</select></label>{/if}
    </div>
    {#if !lista.length}<div class="muted vazia">{t(quais === "travou" ? "fre.vazia_travou" : "fre.vazia_limpa")}</div>
    {:else if c.metros}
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
            {@const v = l.v}{@const ruim = v.travou}{@const ps = v.perfil ? pontos(v).filter((x) => x.m >= v.ate - 5) : []}
            {#if v.perfil}<rect x="0" y={l.y - 3} width={W} height={H} rx="4" class="linha" class:sel={v === aberta} role="button" tabindex="0" aria-label={t("fre.detalhe", { n: v.n })} data-teste="fre-volta"
                onclick={() => (volta = v.n)} onkeydown={(e) => e.key === "Enter" && (volta = v.n)} />{/if}
            <text x={L - 34} y={l.y + MEIO} text-anchor="end" class="peq">{t("fre.volta", { n: v.n })}</text>
            <text x={X(v.de) - 5} y={l.y + MEIO} text-anchor="end" class="peq claro">{de5(v.de)}</text>
            {#if v.perfil}
              <line x1={L} x2={W - R} y1={l.y + BARRA} y2={l.y + BARRA} class="chao" />
              <path d={area(ps, X, l.y + BARRA, BARRA)} fill={C.freio} fill-opacity="0.12" class="passa" />
              <path d={area(virando(v), X, l.y + BARRA, BARRA)} fill={C.freio} fill-opacity="0.4" class="passa" />
              <path d={linha(ps, X, l.y + BARRA, BARRA)} class="pedal fino passa" stroke={C.freio} />
            {:else}<rect x={X(v.de)} y={l.y + 2} width={Math.max(1, X(v.ate) - X(v.de))} height="9" rx="2" fill={C.freio} fill-opacity={ruim ? 0.45 : 0.7} />{/if}
            {#if ruim}
              <rect x={X(v.trava[0])} y={v.perfil ? l.y + BARRA : l.y} width={Math.max(5, X(v.trava[1]) - X(v.trava[0]))} height={v.perfil ? 5 : 13} rx="2" fill={corTrava(v)} class="passa" />
              <text x={W - R + 124} y={l.y + MEIO} class="peq trava-peq" style:fill={corTrava(v)}>{rotulo(v)}</text>
            {/if}
            {#if v.vira != null}<line x1={X(v.vira)} x2={X(v.vira)} y1={l.y + 1} y2={l.y + BARRA + 1} class="virou" />{/if}
            <text x={W - R + 40} y={l.y + MEIO} text-anchor="middle" class="peq" class:cheio={v.freio >= FORTE}>{v.freio == null ? "—" : `${v.freio}%`}</text>
            {#if v.perfil}
              {@render volanteVirado(W - R + 82, l.y + MEIO - 4, 9.5, v.volante * v.lado, v.lado ? `${v.volante}% ${lado(v.lado)}` : t("fre.reto"))}
              <text x={W - R + 97} y={l.y + MEIO} class="peq">{v.volante}%</text>
            {:else}<text x={W - R + 96} y={l.y + MEIO} text-anchor="middle" class="peq">{v.volante}%</text>{/if}
          {/if}
        {/each}
      </svg>
      {#if sobram}<button class="btn mini" onclick={() => (todas = !todas)}>{t(todas ? "fre.menos" : "fre.todas", { n: lista.length })}</button>{/if}
      <div class="muted dica">{t("fre.ajuda")}{temPerfil ? ` ${t("fre.ajuda_pedal")}` : ""}</div>
      <div class="legenda">
        <span><i class="traco" style:background={C.freio}></i>{t("fre.leg.freio")}</span>
        {#if temPerfil}<span><i style:background={C.freio} style:opacity="0.45"></i>{t("fre.leg.trail")}</span>{/if}
        <span><i style:background={ROXO}></i>{t("fre.leg.travou")}</span><span><i style:background={AMARELO}></i>{t("fre.leg.leve")}</span>
        <span><i class="risco"></i>{t("fre.leg.virou")}</span>
      </div>
    {:else}

      <div class="sem-metros">{t("fre.sem_metros")}</div>
      <div class="simples">
        {#each lista as v (v.n)}
          <span class="chip" class:travou={v.travou && !v.leve} class:leve={v.leve} title={t(v.leve ? "fre.leg.leve" : v.travou ? "fre.leg.travou" : "fre.limpa")}>{v.n}</span>
        {/each}
      </div>
      <div class="legenda"><span><i style:background={ROXO}></i>{t("fre.leg.travou")}</span><span><i style:background={AMARELO}></i>{t("fre.leg.leve")}</span></div>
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
  .filtros-volta { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 14px; margin: 8px 0 10px; }
  .escolha { display: inline-flex; background: var(--surface-2); border-radius: 9px; padding: 3px; }
  .escolha button { border: 0; background: none; color: var(--text-secondary); font: inherit; font-size: 13px; padding: 5px 12px; border-radius: 7px; cursor: pointer; }
  .escolha button:hover { color: var(--text-primary); } .escolha .s { background: var(--surface-1); color: var(--text-primary); font-weight: 600; box-shadow: 0 0 0 1px var(--border-strong); }
  .escolha em { font-style: normal; color: var(--text-muted); font-variant-numeric: tabular-nums; margin-left: 3px; }
  .filtros-volta label { display: flex; align-items: center; gap: 8px; font-size: 13px; color: var(--text-secondary); } .filtros-volta select { font-size: 13px; padding: 5px 9px; }
  .vazia { padding: 18px 0; }
  .detalhe { margin-bottom: 8px; cursor: pointer; }
  .barras .peq, .passa { pointer-events: none; }
  .linha { fill: transparent; cursor: pointer; outline: none; } .linha:hover, .linha:focus-visible, .linha.sel { fill: var(--surface-3); }
  .volante { fill: none; stroke: var(--text-primary); stroke-width: 2.2; stroke-linejoin: round; }
  .desenho-volante .aro { fill: none; stroke: var(--text-secondary); stroke-width: 2.4; } .desenho-volante .raio { fill: var(--text-muted); }
  .desenho-volante .topo { fill: none; stroke: #ef4b4b; stroke-width: 3; }
  .bola { fill: var(--surface-1); stroke: var(--text-primary); stroke-width: 2; }
  .pedal { fill: none; stroke-width: 2.6; stroke-linejoin: round; stroke-linecap: round; } .pedal.fino { stroke-width: 1.8; }
  .detalhe .pedal { stroke-width: 3; } .detalhe .pedal.acel { stroke-width: 1.6; stroke-opacity: 0.8; }
  .chao { stroke: var(--border); }
  .area-volante { fill: var(--text-muted); fill-opacity: 0.32; } .degrau { stroke: var(--text-muted); stroke-opacity: 0.7; }
  .barras .degrau-texto { fill: var(--text-primary); font-size: 12px; font-weight: 600;
                          paint-order: stroke; stroke: var(--surface-1); stroke-width: 4px; stroke-linejoin: round; }
  .barras .trava { font-size: 13px; font-weight: 700; }
  :global(:root[data-theme="light"]) .barras .trava, :global(:root[data-theme="light"]) .barras .trava-peq { filter: brightness(0.62); }
  .barras text { pointer-events: none; } .legenda i.cinza { background: var(--text-muted); opacity: 0.6; }
  .quadro { position: relative; }
  .balao { position: absolute; top: 58px; margin-left: 14px; display: grid; grid-template-columns: auto auto; gap: 3px 14px; align-items: center; padding: 9px 13px;
           border-radius: 9px; background: var(--surface-1); border: 1px solid var(--border-strong); font-size: 12.5px; pointer-events: none; white-space: nowrap;
           font-variant-numeric: tabular-nums; box-shadow: 0 6px 18px rgb(0 0 0 / 0.35); }
  .balao.antes { transform: translateX(calc(-100% - 28px)); } .balao b { grid-column: 1 / -1; } .balao em { font-style: normal; font-weight: 700; text-align: right; }
  .balao .com-volante { display: flex; align-items: center; justify-content: flex-end; gap: 7px; }
  .legenda i.traco { width: 16px; height: 3px; vertical-align: 3px; }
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
  .chip.travou { background: #b47bff; color: #16120a; font-weight: 700; }
  .chip.leve { background: #e9a50c; color: #16120a; font-weight: 700; }
  .lista-curvas { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 14px; }
  .lista-curvas .ativa { border-color: var(--brand); color: var(--brand); }
</style>
