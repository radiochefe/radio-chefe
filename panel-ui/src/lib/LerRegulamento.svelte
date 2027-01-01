<script>

  import { api } from "./api.svelte.js";
  import { lingua, t } from "./i18n.svelte.js";
  import SoltarArquivo, { emTexto, IMAGENS } from "./SoltarArquivo.svelte";
  let { usar, inicial = "", guardar = null, leitura = null, leu = () => {}, reler = false } = $props();

  let texto = $state(inicial), lido = $state.raw(leitura), ocupado = $state(false), erro = $state(false), arquivo = $state("");
  const num = (x) => String(x).replace(".", ",");
  const CHAVES = ["pontos", "pole", "melhor_volta", "treino", "descartes", "etapas_previstas", "abandono_pontua"];
  const dizMes = (d) => new Date(`${d}-15T12:00`).toLocaleDateString(lingua.atual === "en" ? "en-US" : "pt-BR", { month: "long" });
  const NOMES = { pontos: "camp.pontuacao", abandono_pontua: "camp.abandono_pontua" };
  const curta = (d) => (d.length === 7 ? dizMes(d) : lingua.atual === "en" ? `${d.slice(5, 7)}/${d.slice(8, 10)}` : `${d.slice(8, 10)}/${d.slice(5, 7)}`);
  const nome = (k) => t((k === "pontos" && lido.sprint && (lido.sprint === 1 ? "camp.pontos_sprint" : "camp.pontos_principal")) || (k === "pontos" && lido.pontos_2 && "camp.pontos_1") || NOMES[k] || `camp.r.${k}`);
  const valor = (k) => (k === "pontos" ? lido.pontos.map(num).join(" - ") : k === "abandono_pontua" ? t(lido[k] ? "camp.sim" : "camp.nao") : ["pole", "melhor_volta", "treino"].includes(k) ? t(lido[k] === 1 ? "camp.n_ponto1" : "camp.n_ponto", { n: num(lido[k]) }) : num(lido[k]));
  const nomeTabela = (x, i) => (x.nome ? t("camp.pontos_da_tabela", { nome: x.nome }) : t("camp.tabela_n", { n: i + 2 }));
  const especial = (e) => [e.tabela && lido.tabelas?.[e.tabela - 1] ? t("camp.usa_tabela", { nome: lido.tabelas[e.tabela - 1].nome || t("camp.tabela_n", { n: e.tabela + 1 }) }) : "", e.corridas ? t(e.corridas === 1 ? "camp.n_corrida1" : "camp.n_corridas", { n: e.corridas }) : "", e.pontos !== 1 ? t("camp.vale_pontos", { n: num(e.pontos) }) : "", e.bonus !== 1 ? t("camp.vale_bonus", { n: num(e.bonus) }) : "", e.descarta ? "" : t("camp.sem_descartar")].filter(Boolean).join(", ");
  const mais = $derived(!lido ? [] : [
    ...(lido.tabelas || []).map((x, i) => [nomeTabela(x, i), x.pontos.map(num).join(" - ")]),
    lido.tabelas?.length && !lido.calendario?.some((e) => e.tabela) && [t("camp.r.pontos_variam"), t("camp.r.pontos_variam_dica")],
    lido.contam && [t("camp.r.contam"), num(lido.contam)],
    lido.quali_mais && [t("camp.r.quali"), [lido.pole, ...lido.quali_mais].map(num).join(" - ")],
    lido.volta_top && [t("camp.r.volta_top"), t("camp.top_n", { n: lido.volta_top })],
    lido.participacao && [t("camp.r.participacao"), `${num(lido.participacao)} (${t(`camp.participa.${lido.participacao_quem}`).toLowerCase()})`],
    "convidado_passa" in lido && [t("camp.convidados"), t(lido.convidado_passa ? "camp.convidado_sim" : "camp.convidado_nao")],
    lido.desempate && [t("camp.desempate"), lido.desempate.map((k) => t(`camp.emp.${k}`).toLowerCase()).join(", ")],
    ...Object.entries(lido.descartes_classe || {}).map(([c, n]) => [t("camp.descartes_da", { c }), num(n)]),
    lido.corridas_por_etapa && [t("camp.r.corridas_por_etapa"), lido.corridas_por_etapa],
    lido.percentual && lido.abandono_pontua && [t("camp.r.percentual"), `${lido.percentual}%`],
    lido.presenca && [t("camp.r.presenca"), `${lido.presenca}%`],
    lido.descarte_corrida && !!lido.descartes && lido.corridas_por_etapa > 1 && [t("camp.descarte_corrida"), t("camp.sim")],
    ...["falta_descarta", "descarte_bonus"].map((k) => k in lido && [t(`camp.${k}`), t(lido[k] ? "camp.sim" : "camp.nao")]),
    lido.pontos && !("equipe_carros" in lido) && [t("camp.aba.equipes"), t("camp.sem_equipes")],
    "equipe_carros" in lido && [t("camp.aba.equipes"), t(lido.equipe_carros ? "camp.eq_n_carros" : "camp.eq_todos_carros", { n: lido.equipe_carros })],
    lido.calendario?.some((e) => e.nome) && [t("camp.calendario"), lido.calendario.filter((e) => e.nome).map((e) => (e.data ? `${e.nome} (${curta(e.data)})` : e.nome)).join(", ")],
    ...(lido.calendario || []).map((e, i) => [e.nome || t("camp.etapa_n", { n: i + 1 }), especial(e)]).filter(([, x]) => x)].filter(Boolean));
  const achou = $derived(lido ? CHAVES.filter((k) => k in lido) : []);
  let vez = 0, espera;
  async function ler(...pedido) {
    const minha = ++vez;
    ocupado = true; erro = false;
    let r = null;
    try { r = await api("ler_regulamento", ...pedido); } catch {  }
    if (minha !== vez) return;
    ocupado = false; erro = !r?.leu; lido = r?.leu ? r.regras : null; leu(lido);
    if (lido && Object.keys(lido).length) usar({ ...lido });
    if (r?.leu && r.texto) { if (pedido.length > 1) texto = r.texto; guardar?.(r.texto); }
  }
  async function receber([f]) { clearTimeout(espera); texto = ""; arquivo = f.name; await ler("", f.name, await emTexto(f)); }

  function mudou(ev) {
    clearTimeout(espera); arquivo = "";
    guardar?.(texto); leu(null);
    if (!texto.trim()) { vez++; lido = null; erro = ocupado = false; return; }
    espera = setTimeout(() => ler(texto), ev.inputType === "insertFromPaste" ? 0 : 700);
  }

  if (reler && texto.trim() && !leitura) ler(texto);
  $effect(() => () => clearTimeout(espera));
</script>

<SoltarArquivo aceita={`${IMAGENS},.pdf,.docx,.xlsx,.csv,.txt,.md,.jpg,.jpeg,.png,.webp,.bmp`} texto={t("camp.reg_arquivo")} dica={t("camp.reg_dica")} {receber} {ocupado} teste="reg-arquivo" />
<textarea bind:value={texto} oninput={mudou} rows={texto ? 9 : 3} placeholder={t("camp.colar_exemplo")} aria-label={t("camp.colar")} class:cheio={!!texto} data-teste="camp-colar"></textarea>
{#if inicial && texto.trim() && !lido && !ocupado}<button type="button" class="btn mini denovo" onclick={() => ler(texto)} data-teste="reg-de-novo">{t("camp.ler_de_novo")}</button>{/if}
{#if ocupado && !lido}<div class="muted" role="status">{t("camp.lendo")}</div>
{:else if erro}<div class="erro" role="alert">{t("camp.reg_erro")}</div>
{:else if lido}<div class="lido" data-teste="reg-lido" role="status">
    {#if achou.length || mais.length}<h4>{t("camp.reg_achei")}{#if arquivo}<small>{arquivo}</small>{/if}</h4>{/if}
    {#each achou as k (k)}<div><span class="ok">✓</span><span>{nome(k)}</span><b>{valor(k)}</b></div>{#if k === "pontos" && lido.pontos_2}<div data-teste="reg-pontos-2"><span class="ok">✓</span><span>{t(lido.sprint === 2 ? "camp.pontos_sprint" : lido.sprint ? "camp.pontos_principal" : "camp.pontos_2")}</span><b>{lido.pontos_2.map(num).join(" - ")}</b></div>{/if}{:else}<div class={mais.length ? "falta" : "erro"}>{t("camp.nao_achei")}</div>{/each}
    {#each mais as [k, v], i (i)}<div><span class="ok">✓</span><span>{k}</span><b>{v}</b></div>{/each}
    {#each lido.avisos || [] as k (k)}<div class="falta aviso" data-teste="reg-aviso">{t(`camp.aviso.${k}`)}</div>{/each}
    {#if achou.length && achou.length < CHAVES.length}<div class="falta">{t("camp.reg_falta", { lista: CHAVES.filter((k) => !achou.includes(k) && !(k === "descartes" && lido.contam)).map((k) => nome(k).toLowerCase()).join(", ") })}</div>{/if}
  </div>{/if}

<style>
  textarea { width: 100%; box-sizing: border-box; margin: 10px 0 0; min-height: 66px; height: 66px; resize: vertical; font: inherit; font-size: 13.5px; }
  textarea.cheio { height: 190px; }
  .denovo { margin-top: 8px; } .aviso { border-left: 3px solid var(--warning, #c99410); padding-left: 9px; }
  .muted { margin-top: 10px; font-size: 13px; }
  .lido { display: grid; gap: 7px; margin-top: 12px; font-size: 13.5px; }
  .lido h4 { margin: 0 0 2px; font-size: 14px; } .lido small { margin-left: 8px; font-weight: 400; color: var(--text-secondary); }
  .lido > div:has(.ok) { display: grid; grid-template-columns: 18px minmax(130px, auto) 1fr; gap: 8px; } .lido b { text-align: right; overflow-wrap: anywhere; }
  .ok { color: var(--good-text); } .falta { color: var(--text-secondary); } .erro { color: var(--critical-text); margin-top: 10px; }
</style>
