<script>

  import * as F from "./fmt.js";
  import { t } from "./i18n.svelte.js";
  import { api } from "./api.svelte.js";
  import Icon from "./Icon.svelte";
  let { s, onclick } = $props();
  const p = $derived(s.chegada_classe || s.chegada);
  const largou = $derived(s.largada_classe || s.largada);
  const ganho = $derived(s.tipo === "corrida" && !s.abandono && largou && p ? largou - p : null);

  const sessoes = $derived(s.grupo?.filter((x) => !x.parte) || [{ id: s.id, tipo: s.tipo, chegada: p }]);

  const COL = { treino: 1, classificacao: 2, corrida: 3 };
  const emColunas = $derived(new Set(sessoes.map((x) => COL[x.tipo] || 0)).size === sessoes.length && sessoes.every((x) => COL[x.tipo]));

  const temQuali = $derived(sessoes.some((x) => x.tipo === "classificacao" && x.chegada));
  const curto = (tp) => (tp === "classificacao" ? t("sl.quali") : F.tipo(tp));

  let mudou = $state(null);
  const favorita = $derived(mudou ?? !!s.favorita);
  async function estrela(e) {
    e.stopPropagation();
    const nova = !favorita;
    mudou = nova;
    const r = await api("favoritar", s.id, nova);
    if (!r?.ok) mudou = !nova;
  }
</script>

<tr class="clicavel" {onclick}>
  <td class="muted nowrap">{F.data(s.inicio_grupo || s.inicio)}</td>
  <td>{F.pista(s.pista)}</td>
  <td><div class="carro">{F.carroCurto(s.carro)}</div><div class="classe muted">{s.classe}</div></td>
  <td class="das-sessoes">
    <span class="sessoes" class:colunas={emColunas}>
      {#each sessoes as x}
        <span class="sessao" style:grid-column={emColunas ? COL[x.tipo] : null}>
          <span class="chip" class:principal={x.tipo === "corrida"}>{curto(x.tipo)}</span>
          {#if F.soTempo(x.tipo)}
          {:else if x.tipo === "corrida" && s.abandono && x.id === s.id}<span class="pos aband">{t("sl.aband")}</span>
          {:else if x.chegada}<span class="pos digitos" class:forte={x.tipo === "corrida"}>{F.pos(x.chegada)}</span>
          {:else if x.tipo === "classificacao"}<span class="pos sem">{t("sl.sem_tempo")}</span>
          {:else}<span class="pos muted">—</span>{/if}
        </span>
      {/each}
    </span>
  </td>
  <td class="centro">
    <span class="resultado">
      {#if s.tipo === "corrida" && s.abandono}<span class="badge critical">{t("sl.abandono")}</span>
      {:else if ganho > 0}<span class="badge good">▲ {ganho}</span>
      {:else if ganho < 0}<span class="badge warning">▼ {-ganho}</span>
      {:else if ganho === 0}<span class="badge">= 0</span>
      {:else}<span class="muted">—</span>{/if}
    </span>
    {#if s.tipo === "corrida" && !temQuali && largou && p && !s.abandono}<div class="largou">{t("sl.largou", { pos: F.pos(largou) })}</div>{/if}
  </td>
  <td class="num">{F.tempo(s.melhor_grupo ?? s.melhor_volta)}</td>
  <td class="fav"><button class="estrela" class:favorita aria-pressed={favorita} onclick={estrela}
    title={t(favorita ? "sl.desfavoritar" : "sl.favoritar")} aria-label={t(favorita ? "sl.desfavoritar" : "sl.favoritar")}>
    <Icon nome="estrela" tamanho={17} /></button></td>
</tr>

<style>
  .fav { width: 34px; padding-left: 0; padding-right: 4px; text-align: center; }
  .estrela { background: none; border: 0; padding: 6px; border-radius: 6px; cursor: pointer; color: var(--text-muted);
             display: inline-flex; opacity: 0.55; }
  .estrela:hover, .estrela:focus-visible { opacity: 1; color: var(--brand); }
  .estrela.favorita { opacity: 1; color: #f2b705; }
  .estrela.favorita :global(svg) { fill: currentColor; }
  .nowrap { white-space: nowrap; }

  .carro { white-space: nowrap; }
  .classe { font-size: 12px; }
  .sessoes { display: inline-flex; gap: 6px; flex-wrap: nowrap; }
  .sessao { display: inline-flex; flex-direction: column; align-items: center; gap: 3px; min-width: 52px; }
  .das-sessoes { text-align: center; }
  .sessoes.colunas { display: inline-grid; grid-template-columns: repeat(3, 66px); }
  .chip { font-size: 11px; padding: 1px 7px; border-radius: 6px; background: var(--surface-2); border: 1px solid var(--border);
          color: var(--text-secondary); white-space: nowrap; }
  .chip.principal { color: var(--text-primary); border-color: color-mix(in srgb, var(--brand) 45%, transparent);
                    background: color-mix(in srgb, var(--brand) 12%, var(--surface-2)); }
  .pos { font-size: 13px; line-height: 18px; color: var(--text-secondary); }
  .pos.forte { color: var(--text-primary); font-weight: 700; }
  .pos.sem { font-size: 11.5px; color: var(--text-muted); white-space: nowrap; }
  .pos.aband { font-size: 11px; color: var(--critical-text); }
  .largou { font-size: 11px; color: var(--text-muted); white-space: nowrap; margin-top: 3px; }
  .centro { text-align: center; padding-left: clamp(10px, 3vw - 8px, 40px); padding-right: clamp(10px, 3vw - 8px, 40px); }

  .resultado { position: relative; display: inline-flex; align-items: center; }
</style>
