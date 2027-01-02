<script>

  import * as F from "./fmt.js";
  import { t } from "./i18n.svelte.js";
  import { ganho, maisRapidaNaChuva, melhoresSetores as calcMelhoresSetores, voltaIdeal as calcVoltaIdeal } from "./calculos.js";

  let { linhas = [], multiclasse = false, modo = "corrida", selecionado = null, onescolher = null, punicao = 0, voltas = null } = $props();

  const punicaoDe = (l) => Math.round((l.voce ? punicao : l.punicao_s) || 0);

  const corrida = $derived(modo === "corrida");
  const fantasmas = $derived(modo === "fantasmas");

  const LIMITE = 20;
  let aberto = $state(false);
  $effect(() => { aberto = false; });
  const linhasMostradas = $derived(aberto || linhas.length <= LIMITE ? linhas : linhas.slice(0, LIMITE));

  let escolha = $state({});
  $effect(() => { linhas; escolha = {}; });
  const classes = $derived(multiclasse ? Object.keys(corDaClasse).filter((c) => c && c !== "null" && c !== "undefined") : []);

  function quadro(nome, conta) {
    const opcoes = classes.filter((c) => conta(linhas.filter((l) => l.classe === c)));
    const minha = linhas.find((l) => l.voce)?.classe;
    const quer = escolha[nome] === undefined ? minha : escolha[nome];
    const qual = opcoes.includes(quer) ? quer : null;
    return { nome, opcoes: classes.length > 1 && opcoes.length ? [...opcoes, null] : [], qual,
      valor: conta(qual ? linhas.filter((l) => l.classe === qual) : linhas) };
  }
  const ideal = $derived(quadro("ideal", (ls) => { const s = calcMelhoresSetores(ls), total = calcVoltaIdeal(s); return total ? { total, setores: s } : null; }));
  const naChuva = $derived(quadro("chuva", (ls) => (voltas ? maisRapidaNaChuva(ls, voltas) : null)));
  const voltaIdeal = $derived(ideal.valor?.total);
  const melhoresSetores = $derived(ideal.valor?.setores || []);
  const chuva = $derived(naChuva.valor);

  const CORES = ["var(--critical)", "#4da3ff", "#3ddc97", "#ffb547", "#c08cff", "#2fd4c4", "#ff8fd1", "#b4e34a", "#ff9a52",
    "#9fb8ff"].map((c) => `color-mix(in srgb, ${c} var(--forca-classe), #0f172a)`);

  const melhorDaClasse = $derived.by(() => {
    const m = {};
    for (const l of linhas) if (l.melhor && (!m[l.classe] || l.melhor < m[l.classe])) m[l.classe] = l.melhor;
    return m;
  });
  const corDaClasse = $derived.by(() => {
    const ordem = Object.keys(melhorDaClasse).sort((a, b) => melhorDaClasse[a] - melhorDaClasse[b]);
    for (const l of linhas) if (!ordem.includes(l.classe)) ordem.push(l.classe);
    return Object.fromEntries(ordem.map((c, i) => [c, CORES[i % CORES.length]]));
  });
  const roxo = (l) => l.melhor && l.melhor === melhorDaClasse[l.classe];

  const comSetores = $derived(!corrida && linhas.some((l) => l.setores_melhor?.length === 3));
  const melhorSetorDaClasse = $derived.by(() => {
    const m = {};
    for (const l of linhas) {
      if (l.setores_melhor?.length !== 3) continue;
      const x = (m[l.classe] ||= [null, null, null]);
      l.setores_melhor.forEach((v, i) => { if (v && (x[i] == null || v < x[i])) x[i] = v; });
    }
    return m;
  });
  const setorRoxo = (l, i) => l.setores_melhor?.[i] && l.setores_melhor[i] === melhorSetorDaClasse[l.classe]?.[i];

  const total = $derived(Math.max(1, ...linhas.map((l) => l.voltas || 0)));
  const marcas = $derived.by(() => {
    const passo = total > 40 ? 10 : 5;
    const m = [];
    for (let v = 0; v <= total; v += passo) m.push(v);
    return m;
  });

  function dif(s, voltas) {
    if (voltas) return t(voltas === 1 ? "cl.mais_volta" : "cl.mais_voltas", { n: voltas });
    return s == null ? "—" : `+${s.toFixed(3)}`;
  }
  const pct = (v) => `${(100 * v) / total}%`;
</script>

{#snippet filtro(q)}
  {#if q.opcoes.length}
    <div class="filtro" role="group" aria-label={t("cl.classe")} data-teste="filtro-{q.nome}">
      {#each q.opcoes as c (c)}
        <button class:ativo={q.qual === c} aria-pressed={q.qual === c} onclick={() => (escolha = { ...escolha, [q.nome]: c })}>{c ?? t("cor.todas")}</button>
      {/each}
    </div>
  {/if}
{/snippet}
{#if voltaIdeal}

  <div class="ideal">
    <div class="ideal-topo"><span class="ideal-rotulo">{t("cl.ideal")}</span> <span class="ideal-total">{F.tempo(voltaIdeal)}</span>{@render filtro(ideal)}</div>
    <div class="ideal-setores">
      {#each melhoresSetores as s, i}
        <span class="ideal-setor"><span class="s-roxo">S{i + 1}</span> <span class="ideal-piloto">{s.nome}</span> {F.tempo(s.tempo)}</span>
      {/each}
    </div>
  </div>
{/if}
{#if chuva}

  <div class="ideal na-chuva" data-teste="mais-rapida-chuva">
    <div class="ideal-topo"><span class="ideal-rotulo">{t("cl.na_chuva")}</span> <span class="ideal-total">{F.tempo(chuva.tempo)}</span>{@render filtro(naChuva)}</div>

    <div class="ideal-setores">
      <span class="ideal-setor"><span class="ideal-piloto">{chuva.nome}</span> {t("cor.volta_n", { n: chuva.n })}</span>
      {#each chuva.setores || [] as s, i}<span class="ideal-setor" data-teste="chuva-setor"><span class="s-roxo">S{i + 1}</span> {F.tempo(s)}</span>{/each}
    </div>
  </div>
{/if}

<div class="tabela" class:tempo={!corrida}>
  <table>
    <thead>
      <tr>
        <th class="num c-pos">{t("cl.pos")}</th>
        {#if corrida}<th class="num c-ganho">+/−</th>{/if}
        <th class="c-nome">{t("cl.piloto")}</th>
        {#if multiclasse}<th class="classe c-classe">{t("cl.classe")}</th>{/if}
        {#if corrida}
          <th class="num paradas c-paradas">{t("cl.paradas")}</th><th class="num c-dif">{t("cl.diferenca")}</th>
          <th class="num int c-int">{t("cl.intervalo")}</th>
        {/if}
        {#if fantasmas}<th class="c-carro">{t("cl.carro")}</th>{/if}
        {#if comSetores}{#each [1, 2, 3] as n}<th class="num c-setor setor">S{n}</th>{/each}{/if}
        <th class="num c-melhor">{t("cl.melhor")}</th>
        {#if fantasmas}<th class="num c-dif">{t("cl.diferenca")}</th>{/if}
        {#if corrida}
          <th class="c-stints"><div class="trilha regua">{#each marcas as v}<span style="left: {pct(v)}">{v}</span>{/each}</div></th>
        {/if}
      </tr>
    </thead>
    <tbody>
      {#each linhasMostradas as l, i (l.nome + i)}
        {@const g = ganho(l)}
        <tr class:voce={l.voce} class:fora={l.fora} class:sel={onescolher && !l.voce && selecionado === l.nome}
          class:clicavel={!!onescolher} onclick={() => onescolher?.(l.voce ? null : l.nome)}
          title={onescolher ? t("cl.ver_graficos", { nome: l.nome }) : undefined}>
          <td class="num pos">{l.pos}</td>
          {#if corrida}
            <td class="num">
              {#if g > 0}<span class="sobe">▲{g}</span>{:else if g < 0}<span class="desce">▼{-g}</span>{:else if g === 0}<span class="muted">–</span>{:else}<span class="muted">—</span>{/if}
            </td>
          {/if}
          <td class="nome" title={l.nome}><div class="nome-linha"><span class="nome-texto">{l.nome}</span>{#if corrida && punicaoDe(l) > 0}<span class="punicao" title={t("cl.punicao", { n: punicaoDe(l) })}>+{punicaoDe(l)}s</span>{/if}</div></td>
          {#if multiclasse}<td class="classe" style="color: {corDaClasse[l.classe]}">{l.classe}</td>{/if}
          {#if corrida}
            <td class="num paradas">{l.paradas.length}</td>
            <td class="num">{#if l.fora}<span title={l.saiu ? t("cl.saiu_na", { n: (l.voltas || 0) + 1 }) : t("cl.abandonou_na", { n: (l.voltas || 0) + 1 })}>{l.desclassificado ? "DSQ" : t("cl.abandonou")}</span>{:else if i === 0}{t("cl.lider")}{:else}<span title={l.previsto ? t("cl.previsto") : undefined}>{l.previsto && l.gap_s != null ? "~" : ""}{dif(l.gap_s, l.gap_voltas)}</span>{/if}</td>
            <td class="num muted int">{i === 0 || l.fora ? "" : `${l.previsto && l.int_s != null ? "~" : ""}${dif(l.int_s, l.int_voltas)}`}</td>
          {/if}
          {#if fantasmas}<td class="muted carro" title={l.carro}>{l.carro || "—"}</td>{/if}
          {#if comSetores}
            {#each [0, 1, 2] as i}
              <td class="num setor muted" class:roxo={setorRoxo(l, i)}>{l.setores_melhor?.[i] ? F.tempo(l.setores_melhor[i]) : "—"}</td>
            {/each}
          {/if}
          <td class="num" class:roxo={roxo(l)}>{F.tempo(l.melhor)}</td>
          {#if fantasmas}<td class="num muted">{i === 0 || !l.melhor ? "" : dif(l.melhor - linhas[0].melhor)}</td>{/if}
          {#if corrida}
            <td class="stints">
              <div class="trilha">
                <div class="barra" style="width: {pct(l.voltas || 0)}"></div>
                {#each l.paradas as p}

                  <span class="parada" style="left: {pct(p)}" role="img" aria-label={t("cl.parada_na", { n: p })} title="">
                    <svg class="pneu" viewBox="0 0 16 16" aria-hidden="true">
                      <circle cx="8" cy="8" r="7" class="borracha" />
                      <circle cx="8" cy="8" r="4.2" class="faixa" />
                      <circle cx="8" cy="8" r="2" class="aro" />
                    </svg>
                    <span class="dica" aria-hidden="true">{t("cl.parada_na", { n: p })}</span>
                  </span>
                {/each}
                <span class="fim" style="left: {pct(l.voltas || 0)}">{l.voltas}</span>
              </div>
            </td>
          {/if}
        </tr>
      {/each}
    </tbody>
  </table>
  {#if linhas.length > LIMITE}
    <button class="btn mini expandir" onclick={() => (aberto = !aberto)}>
      {aberto ? `${t("comum.menos")} ▲` : `${t("comum.mais", { n: linhas.length - LIMITE })} ▼`}
    </button>
  {/if}
</div>

<style>

  .ideal { display: inline-flex; flex-direction: column; gap: 6px; font-size: 12px; padding: 8px 12px;
           margin-bottom: 10px; border-radius: var(--radius-sm); background: var(--surface-2); border: 1px solid var(--border); }
  .na-chuva { vertical-align: top; }
  .ideal + .na-chuva { margin-left: 10px; }
  .filtro { display: flex; flex-wrap: wrap; gap: 4px; margin-left: auto; padding-left: 18px; }
  .filtro button { padding: 3px 8px 2px; border: 1px solid var(--border-strong); border-radius: 6px; background: none; cursor: pointer;
                   color: var(--text-secondary); font: inherit; font-size: 11px; font-weight: 600; }
  .filtro button:hover { color: var(--text-primary); }
  .filtro button.ativo { background: var(--brand); border-color: var(--brand); color: #fff; }
  .ideal-rotulo { font-weight: 700; color: var(--text-secondary); }
  .ideal-setor { font-family: var(--num); font-variant-numeric: tabular-nums; }
  .s-roxo { display: inline-block; background: var(--best); color: #fff; font-weight: 700; border-radius: 4px;
            line-height: 1; padding: 4px 5px 2px; margin-right: 4px; font-size: 13px; }
  @supports (text-box: trim-both cap alphabetic) { .s-roxo { text-box: trim-both cap alphabetic; padding: 4px 5px; } }
  .ideal-topo { font-size: 13px; display: flex; align-items: baseline; gap: 5px; }
  .ideal-total { font-weight: 700; font-family: var(--num); }
  .ideal-setores { display: flex; flex-wrap: wrap; gap: 16px; }
  .ideal-piloto { font-weight: 600; margin-right: 2px; }
  .expandir { display: block; margin: 10px auto 2px; }

  .tabela { container-type: inline-size; }
  .tabela.tempo { max-width: 860px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; table-layout: fixed; }
  .c-pos { width: 34px; } .c-ganho { width: 40px; } .c-nome { width: 18%; } .c-classe { width: 80px; }
  .c-paradas { width: 62px; } .c-dif { width: 80px; } .c-int { width: 76px; } .c-melhor { width: 72px; }
  .c-stints { width: auto; } .c-carro { width: 26%; } .tempo .c-dif { width: 96px; }
  .c-setor { width: 72px; }
  .tempo .c-nome { width: auto; } .tempo .c-classe { width: 110px; } .tempo .c-melhor { width: 90px; }
  th { text-align: left; font-weight: 600; color: var(--text-muted); font-size: 11px; text-transform: uppercase;
       letter-spacing: .04em; padding: 6px 6px; border-bottom: 1px solid var(--border); white-space: nowrap; overflow: hidden; }
  td { padding: 6px 6px; border-bottom: 1px solid var(--border); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
  .num { text-align: center; font-family: var(--num); font-variant-numeric: tabular-nums; }
  .pos { font-weight: 700; color: var(--text-primary); }
  .nome { font-weight: 600; }
  .nome-linha { display: flex; align-items: center; gap: 6px; min-width: 0; }
  .nome-texto { overflow: hidden; text-overflow: ellipsis; }
  .punicao { flex: none; background: var(--critical); color: #fff; font-family: var(--num); font-size: 13.5px; font-weight: 700;
             line-height: 1; padding: 4px 5px 2px; border-radius: 4px; }

  @supports (text-box: trim-both cap alphabetic) { .punicao { text-box: trim-both cap alphabetic; padding: 5px; } }
  td.classe { font-weight: 700; }
  tr.voce td { background: color-mix(in srgb, var(--text-primary) 9%, transparent); }
  tr.clicavel { cursor: pointer; }
  tr.clicavel:hover td { background: color-mix(in srgb, var(--text-primary) 6%, transparent); }
  tr.sel { outline: 1px solid var(--text-primary); outline-offset: -1px; }
  tr.sel td { background: color-mix(in srgb, var(--text-primary) 6%, transparent); }
  tr.fora td { opacity: .55; }
  .sobe { color: var(--good-text); font-weight: 600; }
  .desce { color: var(--critical-text); font-weight: 600; }
  .roxo { color: var(--best); font-weight: 700; }

  .trilha { position: relative; height: 16px; margin: 0 30px 0 10px; min-width: 60px; }
  .regua span { position: absolute; top: 2px; transform: translateX(-50%); font-size: 10px; letter-spacing: 0; }
  .barra { position: absolute; top: 5px; left: 0; height: 6px; border-radius: 3px; background: var(--text-muted); opacity: .7; }
  tr.voce .barra { background: var(--text-primary); opacity: .9; }
  td.stints { overflow: visible; }
  .parada { position: absolute; top: -5px; width: 26px; height: 26px; transform: translateX(-50%); display: grid; place-items: center; z-index: 1; }
  .parada:hover { z-index: 3; }
  .pneu { width: 16px; height: 16px; overflow: visible; }
  .dica { display: none; position: absolute; bottom: calc(100% + 1px); left: 50%; transform: translateX(-50%); padding: 4px 8px;
          border-radius: 6px; background: var(--surface-2); border: 1px solid var(--border); color: var(--text-primary);
          font-size: 12px; font-weight: 600; white-space: nowrap; pointer-events: none; }
  .parada:hover .dica { display: block; }
  .borracha { fill: #1b1d22; stroke: var(--text-primary); stroke-width: 1; }
  .faixa { fill: none; stroke: var(--text-secondary); stroke-width: 1.4; }
  .aro { fill: var(--text-muted); }
  .fim { position: absolute; top: 0; margin-left: 11px; font-size: 11px; line-height: 16px; color: var(--text-muted);
         font-family: var(--num); }

  @container (max-width: 640px) { .int { display: none; } .regua span:nth-child(even) { display: none; } }
  @container (max-width: 520px) { .paradas { display: none; } .c-nome { width: 26%; } .setor { display: none; } }
</style>
