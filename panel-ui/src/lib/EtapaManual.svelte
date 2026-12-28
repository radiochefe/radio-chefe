<script>

  import { api } from "./api.svelte.js";
  import * as F from "./fmt.js";
  import { comVagas, CORES, lerLista, marcarVolta, vespera } from "./camp.js";
  import { juntarPrints } from "./montar.js";
  import SoltarArquivo, { emTexto } from "./SoltarArquivo.svelte";
  import { t } from "./i18n.svelte.js";

  let { camp, etapa = null, fechar, local = null, titulo = "" } = $props();
  const nomeDe = (n) => (n === camp.chave_eu ? camp.eu || t("camp.voce") : n);
  let k = 0;
  const linha = (x = {}) => ({ k: ++k, nome: "", classe: camp.classes[0] || "", pole: false, volta: false, fora: false, dsq: false, melhor: null, antes: x.nome || "", ...x, pos: undefined });

  let linhas = $state(etapa?.resultado.length ? etapa.resultado.map((r) => linha({ ...r, nome: nomeDe(r.nome), antes: nomeDe(r.nome) })) : [linha(), linha(), linha()]);

  let nome = $state(etapa?.nome || ""), quando = $state((etapa ? etapa.data || "" : vespera(camp.etapas, new Date(), camp.regras?.etapas_previstas > 0 && camp.rodadas?.at(-1)?.[0] >= camp.regras.etapas_previstas)).slice(0, 10));
  let colando = $state(false), texto = $state(""), erro = $state(""), ocupado = $state(false), pistas = $state([]), corpo = $state();
  api("pistas").then((l) => (pistas = l)).catch(() => {});

  const varias = camp.por_classe && camp.classes.length > 1;

  const conhecidos = [...new Set([...(camp.eu ? [camp.eu] : []), ...camp.etapas.flatMap((e) => e.resultado.map((r) => nomeDe(r.nome)))])];
  const times = $derived([...new Set([...Object.values(camp.equipes || {}), ...linhas.map((l) => l.equipe)])].filter(Boolean).sort());

  const comEquipe = times.length > 0;
  const comTreino = $derived(camp.regras?.treino > 0);
  const usados = $derived(new Set(linhas.map((l) => l.nome.trim().toLowerCase())));
  const cheias = $derived(linhas.filter((l) => l.nome.trim()));
  const repetido = $derived(cheias.find((l, i) => cheias.findIndex((x) => x.nome.trim().toLowerCase() === l.nome.trim().toLowerCase()) !== i));
  const posicao = (l) => cheias.filter((x) => !varias || x.classe === l.classe).indexOf(l) + 1;
  const vagasAte = (l) => (varias ? 0 : cheias.slice(0, cheias.indexOf(l) + 1).reduce((n, x) => n + (x.vagas || 0), 0));

  function unico(campo, l, sim) {
    for (const x of linhas) if (x === l) { x[campo] = sim; x.auto = false; } else if (sim && (!varias || x.classe === l.classe)) x[campo] = false;
  }
  function mover(i, passo) { [linhas[i], linhas[i + passo]] = [linhas[i + passo], linhas[i]]; }
  const classeDe = (n) => camp.etapas.flatMap((e) => e.resultado).find((r) => nomeDe(r.nome).toLowerCase() === n.toLowerCase())?.classe;
  function por(nomes) {
    const novos = nomes.filter((n) => !usados.has(n.toLowerCase()));
    linhas = [...cheias, ...novos.map((n) => linha({ nome: n, classe: classeDe(n) || camp.classes[0] || "" }))];
    if (!linhas.length) linhas = [linha()];
  }
  async function colar() {

    const r = await api("ler_texto_resultado", texto).catch(() => null);
    const ls = r?.ok && !cheias.length ? comVagas(r.corridas[0]) : [];
    if (ls.length) linhas = ls.map((l) => linha({ nome: l.nome, vagas: l.vagas, equipe: l.equipe, pole: l.pole, volta: l.volta, fora: l.fora, dsq: l.dsq, classe: classeDe(l.nome) || camp.classes[0] || "" }));
    else por(r?.ok ? r.corridas[0].map((l) => l.nome) : lerLista(texto));
    texto = ""; colando = false;
  }

  let lendo = $state(false), aviso = $state("");
  async function doPrint(fs, daPole) {
    lendo = true; aviso = ""; erro = "";
    try {
      for (const f of fs) {
        const r = await api("ler_resultado", await emTexto(f), [...conhecidos, ...cheias.map((l) => l.nome.trim())]);
        if (!r.ok) { aviso = t("camp.mon_nao_leu"); continue; }
        if (daPole) {
          const l = cheias.find((x) => x.nome.trim().toLowerCase() === r.pilotos[0].nome.toLowerCase());
          if (l) unico("pole", l, true); else aviso = t("camp.man_pole_fora", { nome: r.pilotos[0].nome });
          continue;
        }
        const chave = (x) => (x || "").toLowerCase().replace(/[^a-z0-9]/g, "");
        linhas = marcarVolta(comVagas(juntarPrints($state.snapshot(cheias), r.pilotos.map((p) => ({ ...p, classe: camp.classes.find((x) => chave(x) === chave(p.classe)) || classeDe(p.nome) || camp.classes[0] || "" })))), varias)
          .map(({ k: _, ...l }) => linha(l));
        aviso = t(linhas.some((l) => l.volta) ? "camp.man_leu" : "camp.man_leu_sem_volta", { n: r.pilotos.length });
      }
    } catch { aviso = t("camp.mon_nao_leu"); }
    lendo = false;
  }
  async function enter(ev, i) {
    if (ev.key !== "Enter") return;
    ev.preventDefault();
    if (i === linhas.length - 1) linhas.push(linha());
    await Promise.resolve();
    requestAnimationFrame(() => corpo?.querySelectorAll("input[list]")[i + 1]?.focus());
  }
  async function salvar() {
    erro = "";
    if (!local && !nome.trim()) { erro = t("camp.man_sem_pista"); return; }
    if (!cheias.length) { erro = t("camp.man_sem_piloto"); return; }
    if (repetido) { erro = t("camp.man_repetido", { nome: repetido.nome.trim() }); return; }
    if (local) return local({ resultado: $state.snapshot(cheias).map(({ k: _, ...l }) => ({ ...l, nome: l.nome.trim() })) });
    ocupado = true;
    const limpo = (x) => F.pista(x || "").trim().toLowerCase();
    const p = pistas.find((x) => limpo(x.pista) === limpo(nome));
    try {
      const r = await api("campeonato_etapa_manual", camp.id, { sessao: etapa?.sessao ?? null, nome, data: quando,
        pista_id: p?.pista_id ?? (nome === etapa?.nome ? etapa.pista_id : null),
        resultado: cheias.map(({ nome, classe, equipe, vagas, pole, volta, fora, dsq }) => ({ nome, classe, equipe, vagas, pole, volta, fora, dsq })) });
      if (r.ok) return fechar(true);
      erro = t("camp.erro");
    } catch { erro = t("camp.erro"); }
    ocupado = false;
  }
</script>

<svelte:window onkeydown={(e) => e.key === "Escape" && !ocupado && fechar(false)} />
<div class="fundo" role="presentation">
  <div class="dialogo card" role="dialog" aria-modal="true" aria-labelledby="man-t" style:--cor={CORES[camp.cor]} data-teste="etapa-manual">
    <h2 id="man-t">{titulo || t(etapa ? "camp.man_editar" : "camp.man_titulo")}</h2>
    <div class="muted">{t(local ? "camp.man_sub_print" : "camp.man_sub")}</div>
    {#if !local}<div class="campos">
      <label class="cresce">{t("tab.pista")}<input type="text" bind:value={nome} maxlength="60" list="man-pistas" data-teste="man-pista" /></label>
      <label>{t("camp.man_data")}<input type="date" bind:value={quando} /></label>
    </div>{/if}
    <datalist id="man-pistas">{#each pistas as p (p.pista_id)}<option value={F.pista(p.pista)}></option>{/each}</datalist>
    <datalist id="man-equipes">{#each times as n}<option value={n}></option>{/each}</datalist>
    <datalist id="man-pilotos">{#each conhecidos.filter((n) => !usados.has(n.toLowerCase())) as n}<option value={n}></option>{/each}</datalist>
    <div class="campos">
      <SoltarArquivo pequeno varios colar={!colando} texto={t("camp.man_print")} receber={(fs) => doPrint(fs, false)} ocupado={lendo} teste="man-print" />
      {#if cheias.length}<SoltarArquivo pequeno texto={t("camp.man_print_pole")} receber={(fs) => doPrint(fs, true)} ocupado={lendo} teste="man-print-pole" />{/if}
      <button class="btn mini" onclick={() => (colando = !colando)} data-teste="man-colar">{t("camp.man_colar")}</button>
      {#if conhecidos.some((n) => !usados.has(n.toLowerCase()))}<button class="btn mini" onclick={() => por(conhecidos)} data-teste="man-todos">{t("camp.man_todos")}</button>{/if}
    </div>
    {#if lendo || aviso}<div class="muted" role="status" data-teste="man-aviso">{lendo ? t("camp.lendo") : aviso}</div>{/if}
    {#if colando}<div class="colar"><textarea bind:value={texto} onpaste={() => setTimeout(colar)} rows="6" placeholder={t("camp.man_colar_dica")} aria-label={t("camp.man_colar")} data-teste="man-texto"></textarea>
      <button class="btn primario" disabled={!lerLista(texto).length} onclick={colar} data-teste="man-usar">{t("camp.man_usar", { n: lerLista(texto).length })}</button></div>{/if}
    {#if cheias.some((l) => l.vagas)}<div class="muted">{t("camp.man_vaga")}</div>{/if}
    <div class="rolar" bind:this={corpo}><table>
      <thead><tr><th class="num">{t("camp.col.pos")}</th><th></th><th>{t("cor.piloto")}</th>{#if varias}<th>{t("tra.classe")}</th>{/if}{#if comEquipe}<th>{t("camp.eq_equipe")}</th>{/if}<th class="num">{t("camp.man_pole")}</th><th class="num">{t("camp.man_volta")}</th>{#if comTreino}<th class="num">{t("camp.man_treino")}</th>{/if}<th class="num">{t("camp.abandonou")}</th><th class="num">{t("camp.desclassificado")}</th><th></th></tr></thead>
      <tbody>{#each linhas as l, i (l.k)}
        <tr><td class="num pp">{posicao(l) ? posicao(l) + vagasAte(l) : ""}</td>
          <td class="setas"><button class="btn mini" disabled={!i} aria-label={t("camp.sobe", { nome: l.nome })} onclick={() => mover(i, -1)}>▲</button><button class="btn mini" disabled={i === linhas.length - 1} aria-label={t("camp.desce", { nome: l.nome })} onclick={() => mover(i, 1)}>▼</button></td>
          <td><input type="text" class="piloto" bind:value={l.nome} maxlength="60" list="man-pilotos" placeholder={t("camp.man_piloto")} aria-label={t("cor.piloto")} onkeydown={(ev) => enter(ev, i)} data-teste="man-piloto" /></td>
          {#if varias}<td><select bind:value={l.classe} aria-label={t("tra.classe")}>{#each camp.classes as c}<option value={c}>{c}</option>{/each}</select></td>{/if}
          {#if comEquipe}<td><input type="text" class="equipe" bind:value={l.equipe} maxlength="40" list="man-equipes" aria-label={t("camp.eq_equipe")} /></td>{/if}
          <td class="num"><input type="checkbox" checked={l.pole} aria-label={t("camp.man_pole")} onchange={(e) => unico("pole", l, e.target.checked)} data-teste="man-pole" /></td>
          <td class="num"><input type="checkbox" checked={l.volta} aria-label={t("camp.man_volta")} onchange={(e) => unico("volta", l, e.target.checked)} data-teste="man-volta" /></td>
          {#if comTreino}<td class="num"><input type="checkbox" checked={!!l.treino} aria-label={t("camp.man_treino")} onchange={(e) => unico("treino", l, e.target.checked)} data-teste="man-treino" /></td>{/if}
          <td class="num"><input type="checkbox" bind:checked={l.fora} aria-label={t("camp.abandonou")} /></td>
          <td class="num"><input type="checkbox" bind:checked={l.dsq} aria-label={t("camp.desclassificado")} /></td>
          <td><button class="btn mini" aria-label={t("camp.man_tirar", { nome: l.nome })} onclick={() => (linhas = linhas.filter((x) => x !== l))}>✕</button></td></tr>
      {/each}</tbody></table>
      <button class="btn mini" onclick={() => linhas.push(linha())} data-teste="man-mais">+ {t("camp.man_mais")}</button></div>
    {#if erro}<div class="erro" role="alert">{erro}</div>{/if}
    <div class="fim"><button class="btn" disabled={ocupado} onclick={() => fechar(false)}>{t("cmd.cancelar")}</button>
      <button class="btn primario" disabled={ocupado} onclick={salvar} data-teste="man-salvar">{t(local ? "camp.man_ok" : "camp.man_salvar")}</button></div>
  </div>
</div>

<style>
  .fundo { position: fixed; inset: 0; background: var(--overlay); display: grid; place-items: center; z-index: 60; padding: 20px; }
  .dialogo { width: min(880px, 100%); max-height: calc(100vh - 40px); display: flex; flex-direction: column; gap: 12px; box-sizing: border-box; }
  h2 { margin: 0; font-size: 20px; text-transform: none; letter-spacing: 0; color: var(--text-primary); }
  .campos { display: flex; flex-wrap: wrap; gap: 12px; align-items: center; }
  .campos label { display: flex; align-items: center; gap: 8px; color: var(--text-secondary); font-size: 13px; }
  input[type="date"] { font: inherit; padding: 9px 12px; border-radius: 10px; border: 1px solid var(--border-strong); background: var(--surface-2); color: var(--text-primary); }
  .cresce { flex: 1; } .cresce input { flex: 1; min-width: 160px; }
  .colar { display: grid; gap: 8px; justify-items: start; } textarea { width: 100%; box-sizing: border-box; resize: vertical; font: inherit; }
  .rolar { overflow: auto; min-height: 150px; }
  td, th { padding: 6px 8px; } .equipe { width: 150px; } .piloto { width: 100%; min-width: 180px; box-sizing: border-box; }
  .pp { font-family: var(--num); font-size: 17px; font-weight: 700; min-width: 24px; }
  .setas { white-space: nowrap; } .setas .btn { padding: 1px 7px; font-size: 10px; margin-right: 3px; }
  input[type="checkbox"] { accent-color: var(--cor); width: 17px; height: 17px; }
  .fim { display: flex; justify-content: flex-end; gap: 10px; }
  .erro { color: var(--critical-text); }
</style>
