<script>

  import { api } from "./api.svelte.js";
  import * as F from "./fmt.js";
  import { CORES, acertarClasses, agendaDe, comVagas, juntarPrints, marcarVolta, pistaPeloNome } from "./camp.js";
  import { t } from "./i18n.svelte.js";
  import Icon from "./Icon.svelte";
  import EtapaManual from "./EtapaManual.svelte";
  import LerRegulamento from "./LerRegulamento.svelte";
  import SoltarArquivo, { ehPdf, emTexto, IMAGENS } from "./SoltarArquivo.svelte";
  let { eu = "", escondido = false, pronto, camp = null, botao = "" } = $props();
  let k = 0;
  const corrida = () => ({ k: ++k, linhas: [], prints: 0, lendo: false, erro: false });

  let por = $state(camp?.regras.corridas_por_etapa || 1), regras = $state.raw(camp?.regras || {}), souEu = $state(""), meus = $state.raw([]), etapas = $state([]), pistas = $state([]), conferindo = $state(null), separar = $state(true);

  const base = camp?.rodadas.at(-1)?.[0] || 0;
  const daAgenda = (n) => agendaDe(regras)[n - 1];
  function novaEtapa(n = (etapas.at(-1)?.n ?? base) + 1) {
    const e = daAgenda(n);
    etapas.push({ k: ++k, n, nome: e?.nome || "", data: e?.data || "", corridas: Array.from({ length: e?.corridas || por }, corrida) });
    etapas.sort((a, b) => a.n - b.n);
    return etapas.find((x) => x.n === n);
  }
  novaEtapa();
  const numeros = $derived(Array.from({ length: Math.max(...etapas.map((e) => e.n), regras.etapas_previstas || 0) - base }, (_, i) => base + i + 1));
  const temAgenda = $derived(!!regras.calendario?.length);
  function usarRegras(r) {
    regras = r;
    if (r.corridas_por_etapa) por = r.corridas_por_etapa;

    etapas = etapas.filter((e) => e.corridas.some((c) => c.linhas.length || c.lendo));
    for (let n = 1; n <= (r.calendario?.length || 0); n++) if (!etapas.some((e) => e.n === n)) novaEtapa(n);
    if (!etapas.length) novaEtapa();
  }

  function mudarNumero(e, n) {
    const outra = etapas.find((x) => x.n === n);
    if (outra) outra.n = e.n;
    e.n = n;
    etapas.sort((a, b) => a.n - b.n);
  }
  function tirarEtapa(e) {
    etapas = etapas.filter((x) => x !== e);
    if (!temAgenda && !etapas.some((x) => x.doc)) etapas.forEach((x, i) => (x.n = base + i + 1));
  }
  api("pistas").then((l) => (pistas = l)).catch(() => {});
  const todas = $derived(etapas.flatMap((e) => e.corridas));
  const cheias = $derived(todas.filter((c) => c.linhas.length));
  const lendo = $derived(todas.some((c) => c.lendo));
  const nomes = $derived([...new Set(cheias.flatMap((c) => c.linhas.map((l) => l.nome)))]);
  const classes = $derived(acertarClasses(cheias.map((c) => c.linhas.map((l) => ({ classe: l.classe })))));
  const quemSou = $derived(souEu || nomes.find((n) => [eu, ...meus].some((x) => x && x.toLowerCase() === n.toLowerCase())) || "");
  const falha = $derived(todas.some((c) => c.erro));

  function quantas(n) {
    por = n;
    for (const e of etapas) {
      while (e.corridas.length < n) e.corridas.push(corrida());
      while (e.corridas.length > n && !e.corridas.at(-1).linhas.length && !e.corridas.at(-1).lendo) e.corridas.pop();
    }
  }
  const vazia = () => todas.find((c) => !c.linhas.length && !c.lendo && !c.erro);

  async function receber(todos, alvo) {
    const fs = todos.filter((f) => !ehPdf(f)), docs = todos.filter(ehPdf);
    for (const f of docs) await umPdf(f);
    const fila = fs.map((f) => { const c = alvo || vazia() || (novaEtapa(), vazia()); c.lendo = true; c.erro = false; return [f, c]; });
    for (const [f, c] of fila) {
      try {
        const r = await api("ler_resultado", await emTexto(f), nomes);
        if (r.ok) { c.linhas = marcarVolta(juntarPrints(c.linhas, r.pilotos)); c.prints++; }
        else c.erro = !c.linhas.length || !!alvo;
      } catch { c.erro = true; }
      if (fila.findLast(([, x]) => x === c)[0] === f) c.lendo = false;
    }
  }

  let lendoPdf = $state(""), pdfRuim = $state([]);
  async function umPdf(f) {
    lendoPdf = f.name; pdfRuim = pdfRuim.filter((x) => x !== f.name);
    try {
      const r = await api("ler_documento", await emTexto(f));
      if (!r.ok) throw new Error("sem tabela");
      meus = r.eu;
      const n = r.etapa || etapas.find((e) => !e.corridas.some((c) => c.linhas.length))?.n;
      const e = etapas.find((x) => x.n === n) || novaEtapa(n);
      Object.assign(e, { doc: true, nome: r.nome || e.nome, data: r.data || e.data, corridas: r.corridas.map((c, i) => ({ ...corrida(), linhas: comVagas(c), prints: 1, ausentes: r.nao_largou[i] })) });
      if (r.etapa) etapas = etapas.filter((x) => x === e || (temAgenda && !camp) || x.corridas.some((c) => c.linhas.length || c.lendo));
    } catch { pdfRuim = [...pdfRuim, f.name]; }
    lendoPdf = "";
  }

  function conferida(d) {
    const c = conferindo.c, novos = d.resultado, troca = {};
    for (const r of novos) if (r.antes && r.antes !== r.nome) troca[r.antes] = r.nome;
    c.linhas = novos.map(({ antes: _, ...r }) => r);
    for (const x of cheias) if (x !== c) for (const l of x.linhas) if (troca[l.nome] && !x.linhas.some((y) => y.nome === troca[l.nome])) l.nome = troca[l.nome];
    conferindo = null;
  }
  function continuar() {
    const usadas = etapas.map((e) => ({ ...$state.snapshot(e), corridas: $state.snapshot(e.corridas).filter((c) => c.linhas.length) })).filter((e) => e.corridas.length);
    const cs = acertarClasses(usadas.flatMap((e) => e.corridas.map((c) => c.linhas)));
    const limpo = (x) => F.pista(x || "").trim().toLowerCase();
    const corridas = usadas.flatMap((e) => e.corridas.map((c) => ({ nome: e.nome.trim() || t("camp.etapa_n", { n: e.n }), data: e.data, rodada: e.n,
      pista_id: pistaPeloNome(pistas, e.nome, limpo)?.pista_id ?? null,
      resultado: marcarVolta(c.linhas.map((l) => ({ ...l })), cs.length > 1 && separar)
        .map(({ nome, classe, equipe, vagas, pole, volta, fora, dsq, pontos, ajuste }) => ({ nome, classe, equipe, vagas, pole: !!pole, volta: !!volta, fora, dsq, ...(c.ausentes ? { pontos, ajuste } : {}) })), ...(c.ausentes ? { nao_largou: c.ausentes } : {}) })));

    const diferentes = usadas.filter((e) => e.doc && e.corridas.length !== (daAgenda(e.n)?.corridas || por));
    const ate = Math.max(regras.etapas_previstas || 0, ...usadas.map((e) => e.n));
    const calendario = temAgenda || diferentes.length ? agendaDe({ ...regras, etapas_previstas: ate }) : [];
    for (const e of diferentes) calendario[e.n - 1].corridas = e.corridas.length;
    for (const e of usadas) if (calendario[e.n - 1] && !calendario[e.n - 1].nome) calendario[e.n - 1].nome = e.nome.trim();
    pronto({ regras: { equipes: camp ? camp.regras.equipes : "equipe_carros" in regras, ...regras, corridas_por_etapa: por, calendario, etapas_previstas: camp && !regras.etapas_previstas ? 0 : ate }, corridas, eu: quemSou, por_classe: cs.length > 1 && separar });
  }
  const pseudo = $derived({ cor: "vermelho", classes, por_classe: false, eu, chave_eu: null,
    etapas: [{ resultado: nomes.map((nome) => ({ nome, classe: "" })) }] });
</script>

<div class="monta" hidden={escondido} style:--brand={camp ? CORES[camp.cor] : null} data-teste="montar">
  {#if !camp}<div class="card"><h3><i>1</i>{t("camp.reg_titulo")}</h3><p>{t("camp.reg_sub")}</p>
    <LerRegulamento usar={usarRegras} /></div>

  <div class="card"><h3><i>2</i>{t("camp.mon_quantas")}</h3><p>{t("camp.mon_quantas_sub")}</p>
    <div class="seletor">{#each [1, 2, 3] as n}<button type="button" class:ativo={por === n} aria-pressed={por === n} onclick={() => quantas(n)} data-teste="mon-por-{n}">{t(n === 1 ? "camp.n_corrida1" : "camp.n_corridas", { n })}</button>{/each}</div></div>{/if}

  <div class="card"><h3>{#if !camp}<i>3</i>{/if}{t("camp.mon_prints")}</h3><p>{t("camp.mon_prints_sub")}</p>
    <SoltarArquivo varios aceita={`${IMAGENS},.pdf,application/pdf`} colar={!escondido && !conferindo} ocupado={!!lendoPdf} texto={t("camp.mon_soltar")} dica={t("camp.mon_soltar_dica")} receber={(fs) => receber(fs)} teste="mon-prints" />
    <datalist id="mon-pistas">{#each pistas as p (p.pista_id)}<option value={F.pista(p.pista)}></option>{/each}</datalist>
    {#if lendoPdf}<div class="aviso muted" role="status">{t("camp.lendo")} {lendoPdf}</div>{/if}
    {#if pdfRuim.length}<div class="aviso erro" role="alert">{t("camp.pdf_erro", { lista: pdfRuim.join(", ") })}</div>{/if}
    <div class="etapas">
      {#each etapas as e (e.k)}
        <div class="etapa" data-teste="mon-etapa">
          <div class="linha"><select value={e.n} onchange={(ev) => mudarNumero(e, +ev.target.value)} aria-label={t("camp.mudar_numero")} title={t("camp.mudar_numero")} data-teste="mon-numero">{#each numeros as n (n)}<option value={n}>{t("camp.etapa_n", { n })}</option>{/each}</select>
            <input type="text" bind:value={e.nome} maxlength="60" list="mon-pistas" placeholder={t("camp.mon_pista")} aria-label={t("camp.mon_pista")} />
            <button type="button" class="btn mini" onclick={() => e.corridas.push(corrida())} disabled={e.corridas.length >= 5}>+ {t("camp.mon_mais_corrida")}</button>
            <button type="button" class="btn mini" aria-label={t("camp.mon_tirar_etapa", { n: e.n })} title={t("camp.mon_tirar_etapa", { n: e.n })} disabled={etapas.length < 2 || e.corridas.some((c) => c.lendo)} onclick={() => tirarEtapa(e)}><Icon nome="lixeira" tamanho={14} /></button></div>
          {#each e.corridas as c, j (c.k)}
            <div class="corrida" data-teste="mon-corrida">
              <span class="qual">{e.corridas.length > 1 ? t("camp.corrida_n", { n: j + 1 }) : t("camp.resultado")}</span>
              {#if c.lendo}<span class="muted" role="status">{t("camp.lendo")}</span>
              {:else if c.linhas.length}<span class="lida"><span class="ok">✓</span> {t(c.linhas.length === 1 ? "camp.n_piloto1" : "camp.n_pilotos", { n: c.linhas.length })} <small>{c.linhas.slice(0, 3).map((l) => l.nome).join(", ")}</small></span>
              {:else}<span class={c.erro ? "erro" : "muted"}>{t(c.erro ? "camp.mon_nao_leu" : "camp.mon_falta")}</span>{/if}
              <span class="botoes">
                {#if c.linhas.length || c.erro}<button type="button" class="btn mini" onclick={() => (conferindo = { c, e, j })} data-teste="mon-conferir"><Icon nome="lapis" tamanho={13} />{t(c.linhas.length ? "camp.mon_conferir" : "camp.mon_a_mao")}</button>{/if}
                <SoltarArquivo pequeno varios texto={t(c.linhas.length ? "camp.mon_mais_print" : "camp.mon_print")} receber={(fs) => receber(fs, c)} ocupado={c.lendo} teste="mon-print" />
                {#if j}<button type="button" class="btn mini" aria-label={t("camp.mon_antes")} title={t("camp.mon_antes")} disabled={c.lendo || e.corridas[j - 1].lendo} onclick={() => ([e.corridas[j - 1], e.corridas[j]] = [e.corridas[j], e.corridas[j - 1]])}>▲</button>{/if}
                {#if c.linhas.length || c.erro}<button type="button" class="btn mini" aria-label={t("camp.mon_limpar")} title={t("camp.mon_limpar")} onclick={() => Object.assign(c, { linhas: [], prints: 0, erro: false })}>✕</button>{/if}</span>
            </div>
          {/each}
        </div>
      {/each}
    </div>
    <button type="button" class="btn mini" onclick={() => novaEtapa()} data-teste="mon-mais-etapa">+ {t("camp.mon_mais_etapa")}</button>
    {#if classes.length > 1}<label class="marca"><input type="checkbox" bind:checked={separar} />{t("camp.por_classe")} ({classes.join(", ")})</label>{/if}
    {#if nomes.length && !camp}<label class="marca eu">{t("camp.quem_sou")}<select value={quemSou} onchange={(e) => (souEu = e.target.value)} data-teste="mon-eu"><option value="">{t("camp.nao_estou")}</option>{#each [...nomes].sort((a, b) => a.localeCompare(b)) as n (n)}<option value={n}>{n}</option>{/each}</select></label>{/if}
  </div>

  <div class="fim"><span class="muted">{#if falha}{t("camp.mon_aviso_falha")}{:else if cheias.length}{t(etapas.every((e) => e.doc || !e.corridas.some((c) => c.linhas.length)) ? "camp.mon_confira_doc" : "camp.mon_confira")}{/if}</span>
    <button class="btn primario" disabled={lendo || !!lendoPdf || (!!camp && !cheias.length)} onclick={continuar} data-teste="mon-continuar">{botao || t("camp.mon_continuar")}</button></div>
</div>
{#if conferindo}<EtapaManual camp={pseudo} etapa={{ nome: conferindo.e.nome, resultado: $state.snapshot(conferindo.c.linhas) }}
    titulo={`${conferindo.e.nome.trim() || t("camp.etapa_n", { n: conferindo.e.n })}${conferindo.e.corridas.length > 1 ? ` · ${t("camp.corrida_n", { n: conferindo.j + 1 })}` : ""}`}
    local={conferida} fechar={() => (conferindo = null)} />{/if}

<style>
  .monta { display: grid; gap: 14px; max-width: 980px; } .monta[hidden] { display: none; }
  h3 { display: flex; align-items: center; gap: 12px; margin: 0 0 4px; font-size: 16px; }
  h3 i { display: grid; place-items: center; width: 26px; height: 26px; border-radius: 50%; background: var(--surface-3); font-style: normal; font-family: var(--num); font-size: 15px; }
  p { margin: 0 0 14px 38px; color: var(--text-secondary); font-size: 13.5px; }
  .seletor { display: inline-flex; gap: 4px; margin-left: 38px; background: var(--surface-2); border: 1px solid var(--border); border-radius: 10px; padding: 4px; }
  .seletor button { border: 0; background: none; border-radius: 7px; padding: 8px 18px; cursor: pointer; color: var(--text-secondary); font: inherit; font-size: 14px; font-weight: 600; }
  .seletor .ativo { background: var(--brand); color: #fff; }
  .etapas { display: grid; gap: 10px; margin: 14px 0 10px; }
  .etapa { border: 1px solid var(--border); border-radius: 13px; padding: 12px 14px; }
  .linha { display: flex; align-items: center; gap: 10px; } .linha select { font-weight: 700; } .linha input { flex: 1; min-width: 120px; }
  .corrida { display: grid; grid-template-columns: 90px 1fr auto; gap: 12px; align-items: center; border-top: 1px solid var(--border); margin-top: 11px; padding-top: 11px; font-size: 14px; }
  .qual { color: var(--text-secondary); } .lida { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; } small { color: var(--text-muted); margin-left: 6px; }
  .botoes { display: flex; gap: 6px; } .ok { color: var(--good-text); } .erro { color: var(--critical-text); }
  .aviso { margin-top: 10px; font-size: 13.5px; } .eu select { min-width: 220px; cursor: pointer; }
  .marca { display: flex; align-items: center; gap: 10px; margin-top: 14px; font-size: 14px; cursor: pointer; }
  .fim { display: flex; justify-content: space-between; align-items: center; gap: 14px; position: sticky; bottom: 0; padding: 12px 0; background: var(--page, var(--surface-0)); }
</style>
