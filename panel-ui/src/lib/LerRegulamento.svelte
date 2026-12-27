<script>

  import { api } from "./api.svelte.js";
  import { t } from "./i18n.svelte.js";
  import SoltarArquivo, { emTexto, IMAGENS } from "./SoltarArquivo.svelte";
  let { usar } = $props();
  let texto = $state(""), lido = $state.raw(null), ocupado = $state(false), erro = $state(false), arquivo = $state("");
  const num = (x) => String(x).replace(".", ",");
  const CHAVES = ["pontos", "pole", "melhor_volta", "descartes", "etapas_previstas", "abandono_pontua"];
  const NOMES = { pontos: "camp.pontuacao", abandono_pontua: "camp.abandono_pontua" };
  const nome = (k) => t(NOMES[k] || `camp.r.${k}`);
  const valor = (k) => (k === "pontos" ? lido.pontos.map(num).join(" - ") : k === "abandono_pontua" ? t(lido[k] ? "camp.sim" : "camp.nao") : num(lido[k]));
  const especial = (e) => [e.corridas ? t(e.corridas === 1 ? "camp.n_corrida1" : "camp.n_corridas", { n: e.corridas }) : "", e.pontos !== 1 ? t("camp.vale_pontos", { n: num(e.pontos) }) : "", e.bonus !== 1 ? t("camp.vale_bonus", { n: num(e.bonus) }) : "", e.descarta ? "" : t("camp.sem_descartar")].filter(Boolean).join(", ");
  const mais = $derived(!lido ? [] : [
    lido.pontos_2 && [t("camp.pontos_2"), lido.pontos_2.map(num).join(" - ")],
    lido.corridas_por_etapa && [t("camp.r.corridas_por_etapa"), lido.corridas_por_etapa],
    lido.presenca && [t("camp.r.presenca"), `${lido.presenca}%`],
    ...["falta_descarta", "descarte_bonus"].map((k) => k in lido && [t(`camp.${k}`), t(lido[k] ? "camp.sim" : "camp.nao")]),
    lido.pontos && !("equipe_carros" in lido) && [t("camp.aba.equipes"), t("camp.sem_equipes")],
    "equipe_carros" in lido && [t("camp.aba.equipes"), t(lido.equipe_carros ? "camp.eq_n_carros" : "camp.eq_todos_carros", { n: lido.equipe_carros })],
    lido.calendario?.some((e) => e.nome) && [t("camp.calendario"), lido.calendario.map((e) => e.nome).join(", ")],
    ...(lido.calendario || []).map((e, i) => [e.nome || t("camp.etapa_n", { n: i + 1 }), especial(e)]).filter(([, x]) => x)].filter(Boolean));
  const achou = $derived(lido ? CHAVES.filter((k) => k in lido) : []);
  async function ler(...pedido) {
    ocupado = true; erro = false; lido = null;
    try {
      const r = await api("ler_regulamento", ...pedido);
      erro = !r.leu;
      if (r.leu) { lido = r.regras; const { percentual: _, ...regras } = r.regras; usar(regras); }
    } catch { erro = true; }
    ocupado = false;
  }
  async function receber([f]) { arquivo = f.name; await ler("", f.name, await emTexto(f)); }
</script>

<SoltarArquivo aceita={`${IMAGENS},.pdf,.docx,.xlsx,.csv,.txt,.md,.jpg,.jpeg,.png,.webp,.bmp`} texto={t("camp.reg_arquivo")} dica={t("camp.reg_dica")} {receber} {ocupado} teste="reg-arquivo" />
<textarea bind:value={texto} rows="3" placeholder={t("camp.colar_exemplo")} aria-label={t("camp.colar")} data-teste="camp-colar"></textarea>
{#if texto.trim()}<button type="button" class="btn" disabled={ocupado} onclick={() => { arquivo = ""; ler(texto); }} data-teste="camp-ler">{t("camp.ler")}</button>{/if}
{#if ocupado}<div class="muted" role="status">{t("camp.lendo")}</div>
{:else if erro}<div class="erro" role="alert">{t("camp.reg_erro")}</div>
{:else if lido}<div class="lido" data-teste="reg-lido" role="status">
    {#if arquivo}<div class="muted">{arquivo}</div>{/if}
    {#each achou as k (k)}<div><span class="ok">✓</span><span>{nome(k)}</span><b>{valor(k)}</b></div>{:else}<div class="erro">{t("camp.nao_achei")}</div>{/each}
    {#each mais as [k, v], i (i)}<div><span class="ok">✓</span><span>{k}</span><b>{v}</b></div>{/each}
    {#if achou.length && achou.length < CHAVES.length}<div class="falta">{t("camp.reg_falta", { lista: CHAVES.filter((k) => !achou.includes(k)).map((k) => nome(k).toLowerCase()).join(", ") })}</div>{/if}
    {#if lido.percentual}<div class="falta">{t("camp.reg_percentual", { n: lido.percentual })}</div>{/if}
  </div>{/if}

<style>
  textarea { width: 100%; box-sizing: border-box; margin: 10px 0 0; min-height: 66px; height: 66px; resize: vertical; font: inherit; font-size: 13.5px; }
  .btn { margin-top: 10px; } .muted { margin-top: 10px; font-size: 13px; }
  .lido { display: grid; gap: 7px; margin-top: 12px; font-size: 13.5px; } .lido .muted { margin: 0; }
  .lido > div:has(.ok) { display: grid; grid-template-columns: 18px minmax(130px, auto) 1fr; gap: 8px; } .lido b { text-align: right; overflow-wrap: anywhere; }
  .ok { color: var(--good-text); } .falta { color: var(--text-secondary); } .erro { color: var(--critical-text); margin-top: 10px; }
</style>
