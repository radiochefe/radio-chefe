<script>

  import { api } from "./api.svelte.js";
  import * as F from "./fmt.js";
  import Chart from "./Chart.svelte";
  import { C, eixoX, eixoY, tooltip, grade } from "./theme.js";
  import { t } from "./i18n.svelte.js";
  let { camp, classe, tab, nome, cor, pronta = null } = $props();

  let p = $state.raw(pronta), quem = $state(""), erro = $state(false);
  $effect(() => {
    const quer = [camp.id, classe || null, quem || null];
    void camp;
    let vale = true;
    api("campeonato_previsao", ...quer).then((r) => { if (vale) { p = r; erro = !r; } }).catch(() => vale && (erro = true));
    return () => (vale = false);
  });
  const pts = (x) => F.numero(Math.abs(x), { maximumFractionDigits: 1 });
  const eu = $derived(p && p.piloto === camp.chave_eu);
  const n = $derived(p?.faltam || 0);
  const nas = $derived(t(n === 1 ? "prev.na_ultima" : "prev.nas_n", { n }));

  const chegar = (x) => (x === 1 ? t("prev.vencer") : t("prev.chegar", { pos: F.pos(x) }));
  const chip = (r) => (!r.possivel ? "fora" : r.depende ? "voce" : "dois");
  function conta(r) {
    if (!r.possivel) return t("prev.r_fora");
    if (r.depende) return t(eu ? "prev.r_voce" : "prev.r_ele", { nas });
    if (r.precisa === null) return t("prev.r_ritmo_nao", { pos: F.pos(r.ritmo_pos) });
    return t("prev.r_ritmo", { pos: F.pos(r.ritmo_pos), faz: r.precisa ? chegar(r.precisa) : t("prev.nada"), nas });
  }
  const atras = (r) => (r.ele_precisa === null ? t("prev.a_seguro") : r.ele_precisa === 0 ? t("prev.a_passa") : t("prev.a_precisa", { faz: chegar(r.ele_precisa), nas }));
  const op = $derived.by(() => {
    if (!p || p.caminho.etapas.length < 2) return null;
    const quais = [p.piloto, ...[...p.frente].reverse().map((r) => r.nome), ...p.atras.map((r) => r.nome)].filter((x, i) => i < 6);
    const maior = Math.max(...quais.flatMap((x) => p.caminho[x].filter(Boolean)));
    return { grid: grade({ right: 20 }), tooltip: tooltip({ trigger: "axis", order: "valueAsc" }),
      xAxis: eixoX({ type: "category", data: p.caminho.etapas, name: t("camp.eixo"), nameLocation: "middle", nameGap: 26 }),
      yAxis: eixoY({ type: "value", inverse: true, min: 1, max: maior, minInterval: 1, axisLabel: { formatter: (v) => F.pos(v) } }),
      series: quais.map((x, i) => ({ type: "line", name: nome(x), data: p.caminho[x], symbolSize: i ? 6 : 9, z: i ? 2 : 5,
        lineStyle: { width: i ? 1.8 : 3.4, color: C.series[i % C.series.length] }, itemStyle: { color: C.series[i % C.series.length] } })) };
  });
  const lista = $derived(p ? [p.piloto, ...[...p.frente].reverse().map((r) => r.nome), ...p.atras.map((r) => r.nome)].slice(0, 6) : []);
  const estreia = $derived(p ? p.caminho[p.piloto].findIndex((x) => x) : -1);
  const historia = $derived.by(() => {
    if (!p || estreia < 0) return "";
    const de = p.caminho[p.piloto][estreia], melhor = Math.min(...p.caminho[p.piloto].filter(Boolean));
    const k = { nome: nome(p.piloto), de: F.pos(de), fim: F.pos(p.pos), etapa: p.caminho.etapas[estreia], n: Math.abs(de - p.pos), melhor: F.pos(melhor) };
    const frase = de > p.pos ? "subiu" : de < p.pos ? "caiu" : "igual";
    return t(`prev.${frase}${k.n === 1 ? "1" : ""}${eu ? "" : "_ele"}`, k);
  });
  const listar = (xs) => (xs.length < 2 ? `${xs[0]}` : `${xs.slice(0, -1).join(", ")} ${t("prev.e")} ${xs.at(-1)}`);
</script>

{#if erro}<div class="card vazio">{t("camp.erro")}</div>
{:else if !p}<div class="espera" aria-busy="true"></div>
{:else}
<div class="prev" style:--cor={cor} data-teste="previsao">
  <div class="cabeca"><label>{t(p.faltam ? "prev.de_quem" : "cor.piloto")}<select value={p.piloto} onchange={(e) => (quem = e.target.value)} data-teste="prev-quem">{#each tab.linhas as l (l.pos)}<option value={l.nome}>{nome(l.nome)}</option>{/each}</select></label></div>

  {#if n}
    <div class="numeros">
      <div class="card"><span>{t("prev.hoje")}</span><b>{F.pos(p.pos)}</b><small>{t("prev.n_pontos", { n: pts(p.pontos) })}</small></div>
      <div class="card"><span>{t("prev.no_ritmo")}</span><b>{F.pos(p.projecao)}</b><small>{t("prev.uns_pontos", { n: p.projecao_pontos })}</small></div>
      <div class="card"><span>{t("prev.melhor")}</span><b>{F.pos(p.melhor)}</b><small>{t("prev.melhor_dica")}</small></div>
      <div class="card"><span>{t(n === 1 ? "prev.falta" : "prev.faltam")}</span><b>{n}</b><small>{t(n === 1 ? "prev.corrida1" : "prev.corridas")} · {t("prev.em_jogo", { n: pts(p.em_jogo) })}</small></div>
    </div>
    <div class="duas">
      <div class="card"><h2>{t(eu ? "prev.caminho" : "prev.caminho_ele", { nome: nome(p.piloto) })}</h2>
        <div class="muted dica">{t("prev.caminho_dica")}</div>
        <table data-teste="prev-escada"><thead><tr><th>{t("prev.chegando", { nas })}</th><th class="num">{t("prev.termina")}</th></tr></thead>
          <tbody>{#each p.escada.slice(0, 7) as [ate, lugar], i (ate)}{@const de = i ? p.escada[i - 1][0] + 1 : 1}
            <tr class:bom={lugar < p.pos}><td>{ate === 1 ? t("prev.em", { a: F.pos(1) }) : de === ate ? t("prev.em", { a: F.pos(ate) }) : t("prev.entre", { a: F.pos(de), b: F.pos(ate) })}</td><td class="num"><b>{F.pos(lugar)}</b></td></tr>{/each}</tbody></table></div>
      {#if op}<div class="card"><h2>{t("prev.posicao")}</h2><Chart option={op} height={250} />{@render legenda()}</div>{/if}
    </div>
    {#if p.frente.length}<h2>{t(eu ? "prev.frente" : "prev.frente_ele")}</h2>
      <div class="rivais">{#each p.frente as r (r.pos)}
        <div class="card rival" data-teste="prev-rival"><div class="r-topo"><b class="lugar">{F.pos(r.pos)}</b><span class="r-nome">{nome(r.nome)}<small>{r.atras ? t(r.atras === 1 ? "prev.a_frente1" : "prev.a_frente", { n: pts(r.atras) }) : t("prev.empatado")}</small></span><i class={chip(r)}>{t(`prev.chip_${chip(r)}${eu || chip(r) !== "voce" ? "" : "_ele"}`)}</i></div>
          <p>{conta(r)}</p>
          {#if r.possivel && !r.depende}<table><thead><tr><th>{t("prev.se_ele", { nas })}</th><th>{t(eu ? "prev.voce_precisa" : "prev.precisa")}</th></tr></thead>
            <tbody>{#each r.se as [pos, faz]}<tr><td>{pos ? t("prev.em", { a: F.pos(pos) }) : t("prev.nao_pontuar")}</td><td>{faz === null ? t("prev.nao_da") : faz === 0 ? t("prev.nada") : faz === 1 ? t("prev.vencer") : t("prev.ou_melhor", { pos: F.pos(faz) })}</td></tr>{/each}</tbody></table>{/if}</div>
      {/each}</div>{/if}
    {#if p.atras.length}<h2>{t(eu ? "prev.atras" : "prev.atras_ele")}</h2>
      <div class="rivais">{#each p.atras as r (r.pos)}
        <div class="card rival" data-teste="prev-atras"><div class="r-topo"><b class="lugar">{F.pos(r.pos)}</b><span class="r-nome">{nome(r.nome)}<small>{r.atras ? t(r.atras === -1 ? "prev.a_menos1" : "prev.a_menos", { n: pts(r.atras) }) : t("prev.empatado")}</small></span></div>
          <p>{atras(r)}</p></div>{/each}</div>{/if}
    <div class="muted dica">{t("prev.nota")}</div>
  {:else}
    <div class="card historia"><h2>{t(p.acabou ? "camp.aba.como_foi" : "prev.ate_aqui")}</h2><p data-teste="prev-historia">{historia}</p>
      {#if !p.acabou}<p class="muted">{t("prev.sem_total")}</p>{/if}
      {#if p.antes}<p>{t(`prev.antes${eu ? "" : "_ele"}`, { pos: F.pos(p.antes.pos), melhor: F.pos(p.antes.melhor) })}</p>{/if}
      {#if p.faltou}<p data-teste="prev-faltou">{t(`prev.faltou${eu ? "" : "_ele"}`, { etapas: listar(p.faltou.etapas), media: F.numero(p.faltou.media, { maximumFractionDigits: 1 }), pontos: p.faltou.pontos, pos: F.pos(p.faltou.pos), hoje: F.pos(p.pos) })}</p>{/if}
      {#if p.frente.length}<div class="fatos">{#each p.frente as r (r.pos)}<div><span>{t("prev.para", { pos: F.pos(r.pos), nome: nome(r.nome) })}</span><b>{r.atras ? t(r.atras === 1 ? "prev.n_ponto1" : "prev.n_pontos", { n: pts(r.atras) }) : t("prev.empatado")}</b></div>{/each}</div>{/if}</div>
    {#if op}<div class="card"><h2>{t("prev.posicao")}</h2><Chart option={op} height={300} />{@render legenda()}</div>{/if}
  {/if}
</div>
{/if}
{#snippet legenda()}<div class="legenda">{#each lista as x, i (x)}<span class:forte={!i}><i style:background={C.series[i % C.series.length]}></i>{nome(x)}</span>{/each}</div>{/snippet}

<style>
  .espera { min-height: 80vh; }
  .prev { display: grid; gap: 14px; } h2 { margin: 0 0 4px; } .prev > h2 { margin: 8px 0 -4px; }
  .cabeca label { display: inline-flex; align-items: center; gap: 10px; color: var(--text-secondary); font-size: 13.5px; }
  .numeros { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 12px; }
  .numeros span { color: var(--text-secondary); font-size: 13px; } .numeros b { display: block; font-family: var(--num); font-size: 36px; line-height: 1.15; } .numeros small { color: var(--text-muted); }
  .duas { display: grid; grid-template-columns: minmax(0, 1fr) minmax(0, 1.2fr); gap: 14px; align-items: start; }
  .rivais { display: grid; grid-template-columns: repeat(auto-fill, minmax(330px, 1fr)); gap: 14px; align-items: start; }
  .r-topo { display: flex; align-items: center; gap: 12px; } .lugar { font-family: var(--num); font-size: 25px; min-width: 40px; }
  .r-nome { flex: 1; min-width: 0; font-weight: 600; overflow-wrap: anywhere; } .r-nome small { display: block; font-weight: 400; color: var(--text-secondary); }
  .r-topo i { font-style: normal; font-size: 12px; font-weight: 600; border-radius: 99px; padding: 4px 10px; border: 1px solid var(--border-strong); white-space: nowrap; color: var(--text-secondary); }
  .r-topo .voce { border-color: var(--good-text); color: var(--good-text); } .r-topo .fora { opacity: 0.75; }
  p { margin: 10px 0; line-height: 1.5; font-size: 14px; } .historia p { font-size: 15.5px; max-width: 760px; }
  td, th { padding: 6px 8px; } td { font-size: 13.5px; } .bom b { color: var(--good-text); } td b { font-family: var(--num); font-size: 17px; }
  .dica { font-size: 12.5px; margin: 2px 0 8px; }
  .fatos { display: grid; gap: 8px; max-width: 460px; margin-top: 14px; font-size: 14px; } .fatos div { display: flex; justify-content: space-between; gap: 14px; } .fatos span { color: var(--text-secondary); }
  .legenda { display: flex; flex-wrap: wrap; gap: 6px 18px; font-size: 13px; margin-top: 6px; } .legenda i { display: inline-block; width: 12px; height: 12px; border-radius: 3px; margin-right: 7px; vertical-align: -1px; } .forte { font-weight: 700; }
  @media (max-width: 1000px) { .duas { grid-template-columns: 1fr; } }
</style>
