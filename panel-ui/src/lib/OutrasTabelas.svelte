<script>

  import { semTabela } from "./camp.js";
  import { t } from "./i18n.svelte.js";
  let { regras = $bindable() } = $props();
  const num = (x) => String(x).replace(".", ",");
  const ler = (s) => (s.replace(/,(?=\d(?!\d))/g, ".").match(/\d+(?:\.\d+)?/g) || []).map(Number).slice(0, 60);
  const tirar = (i) => Object.assign(regras, semTabela(regras, i));
</script>

{#if regras.tabelas.length}<h4>{t("camp.outras_tabelas")}<small>{t("camp.outras_tabelas_dica")}</small></h4>{/if}
{#each regras.tabelas as x, i (i)}<div class="outra" data-teste="outra-tabela">
    <input type="text" bind:value={x.nome} maxlength="40" placeholder={t("camp.tabela_n", { n: i + 2 })} aria-label={t("camp.nome_da_tabela")} />
    <button type="button" class="btn mini" onclick={() => tirar(i)} aria-label={`${t("camp.tirar_tabela")}: ${x.nome || i + 2}`}>{t("camp.tirar_tabela")}</button>
    <input type="text" class="pts" value={x.pontos.map(num).join(" - ")} aria-label={t("camp.pontuacao")} onchange={(ev) => { x.pontos = ler(ev.target.value); ev.target.value = x.pontos.map(num).join(" - "); }} data-teste="outra-pontos" />
  </div>{/each}
<button type="button" class="btn mini mais" disabled={regras.tabelas.length >= 12} onclick={() => (regras.tabelas = [...regras.tabelas, { nome: "", pontos: [...regras.pontos] }])} data-teste="mais-tabela">{t("camp.mais_tabela")}</button>

<style>
  h4 { margin: 32px 0 4px; font-size: 14px; } h4 small { display: block; font-weight: 400; color: var(--text-muted); font-size: 12.5px; }
  .outra { display: grid; grid-template-columns: 1fr auto; gap: 6px 8px; padding: 9px 0; border-top: 1px solid var(--border); }
  input { min-width: 0; padding: 6px 9px; box-sizing: border-box; font-size: 13.5px; } .pts { grid-column: 1 / -1; font-family: var(--num); }
  .mais { margin-top: 28px; } .outra + .mais { margin-top: 4px; }
</style>
