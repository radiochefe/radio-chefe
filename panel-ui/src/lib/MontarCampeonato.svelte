<script>

  import { api } from "./api.svelte.js";
  import * as F from "./fmt.js";
  import { CORES, acertarClasses, agendaDe, comVagas, marcarVolta, pistaPeloNome } from "./camp.js";
  import { acertarNomes, buracos, corridaDoPrint, encaixarCorridas, etapaDoDocumento, etapasFaltando, juntarPrints, quantasPorEtapa } from "./montar.js";
  import { t } from "./i18n.svelte.js";
  import Icon from "./Icon.svelte";
  import EtapaManual from "./EtapaManual.svelte";
  import LerRegulamento from "./LerRegulamento.svelte";
  import SoltarArquivo, { DOCUMENTOS, ehDoc, emTexto, IMAGENS } from "./SoltarArquivo.svelte";
  let { eu = "", escondido = false, pronto, camp = null, botao = "", rascunho = null, mexeu = () => {} } = $props();

  const antes = rascunho || {};
  let k = antes.k || 0;
  const corrida = () => ({ k: ++k, linhas: [], prints: 0, lendo: false, erro: false });

  let por = $state(antes.por || camp?.regras.corridas_por_etapa || 1), regras = $state.raw(antes.regras || camp?.regras || {}), souEu = $state(antes.souEu || ""), meus = $state.raw(antes.meus || []), etapas = $state(antes.etapas || []), pistas = $state([]), conferindo = $state(null), separar = $state(antes.separar ?? true);

  const base = camp?.rodadas.at(-1)?.[0] || 0;

  const jaTem = camp ? [...new Set(camp.etapas.flatMap((e) => e.resultado.map((r) => (r.nome === camp.chave_eu ? camp.eu : r.nome))))].filter(Boolean) : [];
  const daAgenda = (n) => agendaDe(regras)[n - 1];
  function novaEtapa(n = (etapas.at(-1)?.n ?? base) + 1) {
    const e = daAgenda(n);
    etapas.push({ k: ++k, n, nome: e?.nome || "", data: e?.data || "", corridas: Array.from({ length: e?.corridas || por }, corrida) });
    etapas.sort((a, b) => a.n - b.n);
    return etapas.find((x) => x.n === n);
  }
  if (!etapas.length) novaEtapa();
  const numeros = $derived(Array.from({ length: Math.max(...etapas.map((e) => e.n), regras.etapas_previstas || 0) - base }, (_, i) => base + i + 1));
  const temAgenda = $derived(!!regras.calendario?.length);
  function usarRegras(r) {
    regras = r; regulamento = true;
    if (r.corridas_por_etapa) por = r.corridas_por_etapa;
    escolheu = r.corridas_por_etapa > 1;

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

  const puladas = $derived(temAgenda || camp ? [] : etapasFaltando(etapas.filter((e) => e.corridas.some((c) => c.linhas.length)).map((e) => e.n), base));
  let seguidas = $state(antes.seguidas ?? true);
  const falha = $derived(todas.some((c) => c.erro));

  let escolheu = $state(antes.escolheu || false);
  function quantas(n) {
    por = n;
    for (const e of etapas) if (!e.doc) {
      while (e.corridas.length < n) e.corridas.push(corrida());
      while (e.corridas.length > n && !e.corridas.at(-1).linhas.length && !e.corridas.at(-1).lendo) e.corridas.pop();
    }
  }
  const vazia = () => todas.find((c) => !c.linhas.length && !c.lendo && !c.erro);

  let lendoArq = $state(""), ruins = $state(antes.ruins || []), faltaLer = $state.raw(antes.faltaLer || []);
  async function receber(todos, alvo) {
    if (alvo) alvo.lendo = true;
    const nomesArq = todos.map((f) => f.name);
    for (const [i, f] of todos.entries()) {
      faltaLer = [...faltaLer.filter((x) => !nomesArq.includes(x)), ...nomesArq.slice(i)];
      lendoArq = f.name; ruins = ruins.filter((x) => x !== f.name);
      try {
        if (ehDoc(f)) por_documento(await api("ler_documento", await emTexto(f), f.name), alvo);
        else por_print(await api("ler_resultado", await emTexto(f), [...jaTem, ...nomes]), alvo);
      } catch {
        if (ehDoc(f)) ruins = [...ruins, f.name];
        else { const c = alvo || vazia() || (novaEtapa(), vazia()); c.erro = !c.linhas.length || !!alvo; }
      }
    }
    const deDocs = etapas.filter((e) => e.doc).flatMap((e) => e.corridas.map((c) => c.linhas)), dePrints = etapas.filter((e) => !e.doc).flatMap((e) => e.corridas.map((c) => c.linhas)).filter((l) => l.length);

    const certos = [...new Set([...jaTem, ...[...deDocs, ...dePrints].flat().filter((l) => !l.lido).map((l) => l.nome)])];
    if (certos.length && dePrints.length) {
      const novos = await api("casar_nomes", dePrints.map((ls) => ls.map((l) => l.nome)), certos).catch(() => []);
      novos.forEach((ns, i) => { if (new Set(ns).size === ns.length) ns.forEach((n, j) => (dePrints[i][j].nome = n)); });
    }
    const nDocs = quantasPorEtapa(etapas);
    if (!camp && !escolheu && nDocs) quantas(nDocs);
    acertarNomes([...dePrints, ...deDocs], [eu, ...meus, ...jaTem]);
    if (alvo) alvo.lendo = false;
    faltaLer = faltaLer.filter((x) => !nomesArq.includes(x));
    lendoArq = "";
  }
  function por_print(r, alvo) {
    if (!r.ok) throw new Error("sem tabela");
    meus = r.eu || meus;
    const c = alvo || corridaDoPrint(etapas.filter((e) => !e.doc).flatMap((e) => e.corridas), r.pilotos) || vazia() || (novaEtapa(), vazia());
    c.erro = false;
    c.linhas = marcarVolta(comVagas(juntarPrints($state.snapshot(c.linhas), r.pilotos)));
    c.prints++;
  }

  function por_documento(doc, alvo) {
    if (!doc.ok) throw new Error("sem tabela");
    meus = doc.eu;
    for (const r of [doc, ...(doc.mais || [])]) {

      const metade = r.corridas.length === 1 && !r.etapa && !r.data && r.corridas[0].map((l) => ({ ...l, lida: true }));
      const dela = alvo || (metade && metade[0].pos > 1 && corridaDoPrint(todas, metade));
      if (dela) { dela.linhas = comVagas(juntarPrints($state.snapshot(dela.linhas), r.corridas[0].map((l) => ({ ...l, lida: true })))); dela.prints++; dela.erro = false; continue; }
      const { n, quais } = etapaDoDocumento(etapas, r, por);
      const e = etapas.find((x) => x.n === n) || novaEtapa(n ?? undefined);
      const novas = r.corridas.map((c, i) => ({ ...corrida(), linhas: comVagas(c), prints: 1, ausentes: r.nao_largou[i] }));
      Object.assign(e, { doc: true, nome: r.nome || e.nome, data: r.data || e.data, corridas: encaixarCorridas(e.corridas, novas, quais, corrida) });
      if (r.etapa) etapas = etapas.filter((x) => x.n === e.n || (temAgenda && !camp) || x.corridas.some((c) => c.linhas.length || c.lendo));
    }
  }
  let colando = $state(antes.colando || false), texto = $state(antes.texto || "");
  async function doTexto(tx) {
    ruins = ruins.filter((x) => x !== t("camp.mon_texto"));
    lendoArq = t("camp.mon_texto");
    try { por_documento(await api("ler_texto_resultado", tx)); texto = ""; colando = false; }
    catch { ruins = [...ruins, t("camp.mon_texto")]; if (!colando) { texto = tx; colando = true; } }
    lendoArq = "";
  }

  function avisos(e, c) {
    if (e.doc) return "";
    const ruins = c.linhas.filter((l) => l.duvida).map((l) => F.ordinal(l.pos)).join(", ");
    return [buracos(c.linhas).length && t("camp.mon_falta_pos", { lista: faltam(c) }), ruins && t("camp.mon_nome_ruim", { lista: ruins }),
      regras.melhor_volta > 0 && !c.linhas.some((l) => l.volta) && t("camp.mon_sem_volta")].filter(Boolean).join(" ");
  }
  const faltam = (c) => buracos(c.linhas).map(([a, b]) => (a === b ? F.ordinal(a) : t("camp.mon_de_ate", { a: F.ordinal(a), b: F.ordinal(b) }))).join(", ");

  function conferida(d) {
    const c = conferindo.c, novos = d.resultado, troca = {};
    for (const r of novos) if (r.antes && r.antes !== r.nome) troca[r.antes] = r.nome;

    let pos = 0;
    c.linhas = novos.map(({ antes: _, lido: _l, duvida: _d, ...r }) => ({ ...r, pos: (pos += 1 + (r.vagas || 0)) }));
    for (const x of cheias) if (x !== c) for (const l of x.linhas) if (troca[l.nome] && !x.linhas.some((y) => y.nome === troca[l.nome])) l.nome = troca[l.nome];
    conferindo = null;
  }
  let regulamento = $state(antes.regulamento || false), doRegulamento = $state(antes.doRegulamento || ""), leitura = $state.raw(antes.leitura || null);
  $effect(() => mexeu({ k, por, regras, souEu, meus, separar, seguidas, escolheu, ruins: $state.snapshot(ruins), faltaLer, colando, texto, regulamento, doRegulamento, leitura,
    etapas: $state.snapshot(etapas).map((e) => ({ ...e, corridas: e.corridas.map((c) => ({ ...c, lendo: false })) })) }));
  async function continuar() {
    const usadas = etapas.map((e) => ({ ...$state.snapshot(e), corridas: $state.snapshot(e.corridas).filter((c) => c.linhas.length) })).filter((e) => e.corridas.length);
    if (puladas.length && seguidas) usadas.forEach((e, i) => (e.n = base + i + 1));
    const cs = acertarClasses(usadas.flatMap((e) => e.corridas.map((c) => c.linhas)));
    const limpo = (x) => F.pista(x || "").trim().toLowerCase();
    const corridas = usadas.flatMap((e) => e.corridas.map((c) => ({ nome: e.nome.trim() || t("camp.etapa_n", { n: e.n }), data: e.data, rodada: e.n,
      pista_id: pistaPeloNome(pistas, e.nome, limpo)?.pista_id ?? null,
      resultado: marcarVolta(c.linhas.map((l) => ({ ...l })), cs.length > 1 && separar)
        .map(({ nome, classe, equipe, vagas: v, pole, volta, fora, dsq, pontos, ajuste, treino, quali, mais_rapida, quali_pos, carro }) => ({ nome, classe, equipe, vagas: e.doc || cs.length < 2 ? v : 0, pole: !!pole, volta: !!volta, fora, dsq, ...(c.ausentes ? { pontos, ajuste, treino, quali, mais_rapida, quali_pos, carro } : {}) })), ...(c.ausentes ? { nao_largou: c.ausentes } : {}) })));

    const diferentes = usadas.filter((e) => e.doc && e.corridas.length !== (daAgenda(e.n)?.corridas || por));
    const ate = Math.max(regras.etapas_previstas || 0, ...usadas.map((e) => e.n));
    const calendario = temAgenda || diferentes.length ? agendaDe({ ...regras, etapas_previstas: ate }) : [];
    for (const e of diferentes) calendario[e.n - 1].corridas = e.corridas.length;
    for (const e of usadas) if (calendario[e.n - 1] && !calendario[e.n - 1].nome) calendario[e.n - 1].nome = e.nome.trim();

    const achou = camp || regras.pontos ? {} : await api("regras_dos_pdfs", corridas, cs.length > 1 && separar).catch(() => ({}));
    pronto({ achou: !!achou.pontos, regras: { ...achou, equipes: camp ? camp.regras.equipes : "equipe_carros" in regras, ...regras, texto: doRegulamento, corridas_por_etapa: por, calendario, etapas_previstas: camp && !regras.etapas_previstas ? 0 : ate }, corridas, eu: quemSou, por_classe: cs.length > 1 && separar });
  }
  const pseudo = $derived({ cor: "vermelho", classes, por_classe: false, eu, chave_eu: null, regras,
    etapas: [{ resultado: nomes.map((nome) => ({ nome, classe: "" })) }] });
</script>

<div class="monta" hidden={escondido} style:--brand={camp ? CORES[camp.cor] : null} data-teste="montar">
  {#if !camp}<div class="card"><h3><i>1</i>{t("camp.reg_titulo")}</h3><p>{t("camp.reg_sub")}</p>
    <LerRegulamento usar={usarRegras} inicial={doRegulamento} {leitura} reler={!!rascunho} leu={(x) => (leitura = x)} guardar={(x) => (doRegulamento = x)} /></div>

  <div class="card"><h3><i>2</i>{t("camp.mon_quantas")}</h3><p>{t("camp.mon_quantas_sub")}</p>
    <div class="seletor">{#each [1, 2, 3] as n}<button type="button" class:ativo={por === n} aria-pressed={por === n} onclick={() => { escolheu = true; quantas(n); }} data-teste="mon-por-{n}">{t(n === 1 ? "camp.n_corrida1" : "camp.n_corridas", { n })}</button>{/each}</div></div>{/if}

  <div class="card"><h3>{#if !camp}<i>3</i>{/if}{t("camp.mon_prints")}</h3><p>{t("camp.mon_prints_sub")}</p>
    <SoltarArquivo varios aceita={`${IMAGENS},${DOCUMENTOS}`} colar={!escondido && !conferindo} texto_colado={doTexto} ocupado={!!lendoArq} texto={t("camp.mon_soltar")} dica={t("camp.mon_soltar_dica")} receber={(fs) => receber(fs)} teste="mon-prints" />
    <div class="texto"><button type="button" class="btn mini" onclick={() => (colando = !colando)} aria-expanded={colando} data-teste="mon-colar">{t("camp.mon_colar")}</button>
      {#if colando}<textarea bind:value={texto} onpaste={() => setTimeout(() => doTexto(texto))} rows="7" placeholder={t("camp.mon_colar_dica")} aria-label={t("camp.mon_colar")} data-teste="mon-texto"></textarea>
        <button type="button" class="btn primario" disabled={!texto.trim() || !!lendoArq} onclick={() => doTexto(texto)} data-teste="mon-texto-ok">{t("camp.mon_ler_texto")}</button>{/if}</div>
    <datalist id="mon-pistas">{#each pistas as p (p.pista_id)}<option value={F.pista(p.pista)}></option>{/each}</datalist>
    {#if lendoArq}<div class="aviso muted" role="status">{t("camp.lendo")} {lendoArq}</div>{/if}
    {#if ruins.length}<div class="aviso erro" role="alert">{t("camp.pdf_erro", { lista: ruins.join(", ") })}</div>{/if}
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
              {:else if c.linhas.length}<span class="lida"><span class="ok">✓</span> {t(c.linhas.length === 1 ? "camp.n_piloto1" : "camp.n_pilotos", { n: c.linhas.length })} <small>{c.linhas.slice(0, 3).map((l) => l.nome).join(", ")}</small>
                {#if avisos(e, c)}<span class="falta" data-teste="mon-buraco">{avisos(e, c)}</span>{/if}</span>
              {:else}<span class={c.erro ? "erro" : "muted"}>{t(c.erro ? "camp.mon_nao_leu" : "camp.mon_falta")}</span>{/if}
              <span class="botoes">
                {#if c.linhas.length || c.erro}<button type="button" class="btn mini" onclick={() => (conferindo = { c, e, j })} data-teste="mon-conferir"><Icon nome="lapis" tamanho={13} />{t(c.linhas.length ? "camp.mon_conferir" : "camp.mon_a_mao")}</button>{/if}
                <SoltarArquivo pequeno varios texto={t(c.linhas.length ? "camp.mon_mais_print" : "camp.mon_print")} aceita={`${IMAGENS},${DOCUMENTOS}`} receber={(fs) => receber(fs, c)} ocupado={c.lendo || !!lendoArq} teste="mon-print" />
                {#if j}<button type="button" class="btn mini" aria-label={t("camp.mon_antes")} title={t("camp.mon_antes")} disabled={c.lendo || e.corridas[j - 1].lendo} onclick={() => ([e.corridas[j - 1], e.corridas[j]] = [e.corridas[j], e.corridas[j - 1]])}>▲</button>{/if}
                {#if c.linhas.length || c.erro}<button type="button" class="btn mini" aria-label={t("camp.mon_limpar")} title={t("camp.mon_limpar")} onclick={() => Object.assign(c, { linhas: [], prints: 0, erro: false })}>✕</button>{/if}</span>
            </div>
          {/each}
        </div>
      {/each}
    </div>
    <button type="button" class="btn mini" onclick={() => novaEtapa()} data-teste="mon-mais-etapa">+ {t("camp.mon_mais_etapa")}</button>
    {#if puladas.length}<label class="marca" data-teste="mon-puladas"><input type="checkbox" bind:checked={seguidas} />{t(puladas.length > 1 ? "camp.mon_puladas" : "camp.mon_pulada", { lista: puladas.join(", ") })}</label>{/if}
    {#if classes.length > 1}<label class="marca"><input type="checkbox" bind:checked={separar} />{t("camp.por_classe")} ({classes.join(", ")})</label>{/if}
    {#if nomes.length && !camp}<label class="marca eu">{t("camp.quem_sou")}<select value={quemSou} onchange={(e) => (souEu = e.target.value)} data-teste="mon-eu"><option value="">{t("camp.nao_estou")}</option>{#each [...nomes].sort((a, b) => a.localeCompare(b)) as n (n)}<option value={n}>{n}</option>{/each}</select></label>{/if}
  </div>

  <div class="fim"><span class="muted">{#if faltaLer.length && !lendoArq}<span class="falta" role="status" data-teste="mon-parou">{t("camp.mon_parou", { lista: faltaLer.join(", ") })}</span>{:else if falha}{t("camp.mon_aviso_falha")}{:else if cheias.length}{t(etapas.every((e) => e.doc || !e.corridas.some((c) => c.linhas.length)) ? "camp.mon_confira_doc" : "camp.mon_confira")}{/if}</span>
    <button class="btn primario" disabled={lendo || !!lendoArq || (!!camp && !cheias.length)} onclick={continuar} data-teste="mon-continuar">{botao || t("camp.mon_continuar")}</button></div>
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
  .falta { display: block; color: var(--warning-text, var(--text-secondary)); font-size: 13px; } .texto { display: grid; justify-items: start; gap: 8px; margin-top: 10px; } textarea { width: 100%; box-sizing: border-box; font: inherit; font-size: 14px; }
  .aviso { margin-top: 10px; font-size: 13.5px; } .eu select { min-width: 220px; cursor: pointer; }
  .marca { display: flex; align-items: center; gap: 10px; margin-top: 14px; font-size: 14px; cursor: pointer; }
  .fim { display: flex; justify-content: space-between; align-items: center; gap: 14px; position: sticky; bottom: 0; padding: 12px 0; background: var(--page, var(--surface-0)); }
</style>
