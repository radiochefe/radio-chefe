<script>

  import { maisRegras, trocaDesempate } from "./camp.js";
  import { t } from "./i18n.svelte.js";
  import MaisMenos from "./MaisMenos.svelte";
  let { regras = $bindable() } = $props();
  const num = (x) => String(x).replace(".", ",");
  const ler = (s) => (s.replace(/,(?=\d(?!\d))/g, ".").match(/\d+(?:\.\d+)?/g) || []).map(Number).slice(0, 20);
  const quali = $derived([regras.pole, ...regras.quali_mais].filter((x, i) => i || x || regras.quali_mais.length).map(num).join(" - "));
  const mudaQuali = (ev) => { const [um = 0, ...mais] = ler(ev.target.value); regras.pole = um; regras.quali_mais = mais; ev.target.value = quali; };
  const contam = (v) => { if (v && !regras.contam) regras.dsq_descarta = true; regras.contam = Math.round(v); if (v) { regras.descartes = 0; regras.descartes_classe = {}; } };
  const OPCOES = ["posicoes", "vitorias", "podios", "ultima", "poles", "voltas", "etapas"];
  const vagas = $derived(Math.min(4, regras.desempate.length + 1));
  const usadas = $derived(maisRegras(regras));
</script>

<details open={usadas > 0} data-teste="mais-regras"><summary><b>{t("camp.mais_regras")}</b><small>{t("camp.mais_regras_dica")}</small></summary>
  <div class="regua"><div>{t("camp.r.contam")}<small>{t("camp.r.contam_dica")}</small></div>
    <MaisMenos valor={regras.contam} max={60} nome={t("camp.r.contam")} vazio={t("camp.todos")} teste="camp-r-contam" mudar={contam} /></div>
  <label class="regua"><div>{t("camp.r.quali")}<small>{t("camp.r.quali_dica")}</small></div>
    <input type="text" class="pts" value={quali} placeholder="3 - 2 - 1" onchange={mudaQuali} data-teste="camp-r-quali" /></label>
  {#if regras.melhor_volta}<div class="regua"><div>{t("camp.r.volta_top")}<small>{t("camp.r.volta_top_dica")}</small></div>
    <MaisMenos valor={regras.volta_top} max={60} nome={t("camp.r.volta_top")} vazio={t("camp.todos")} teste="camp-r-volta_top" mudar={(v) => (regras.volta_top = Math.round(v))} /></div>{/if}
  <div class="regua"><div>{t("camp.r.participacao")}<small>{t("camp.r.participacao_dica")}</small></div>
    <MaisMenos valor={regras.participacao} max={99} nome={t("camp.r.participacao")} teste="camp-r-participacao" mudar={(v) => (regras.participacao = v)} /></div>
  {#if regras.participacao}<label class="regua ordem"><div>{t("camp.participa_quem")}</div><select bind:value={regras.participacao_quem} data-teste="camp-participa-quem">{#each ["todos", "completou", "resto"] as k (k)}<option value={k}>{t(`camp.participa.${k}`)}</option>{/each}</select></label>{/if}
  <label class="regua marca"><div>{t("camp.convidado_passa")}<small>{t("camp.convidado_passa_dica")}</small></div><input type="checkbox" bind:checked={regras.convidado_passa} data-teste="camp-convidado_passa" /></label>
  <div class="regua ordem"><div>{t("camp.desempate")}<small>{t("camp.desempate_dica")}</small></div>
    <div class="fila">{#each { length: vagas } as _, i (i)}<select value={regras.desempate[i] || ""} onchange={(ev) => { regras.desempate = trocaDesempate(regras.desempate, i, ev.target.value); ev.target.value = regras.desempate[i] || ""; }} aria-label={t("camp.desempate_n", { n: i + 1 })} data-teste="camp-desempate-{i + 1}">
        {#if i || !regras.desempate[i]}<option value="">—</option>{/if}{#each OPCOES.filter((k) => k === regras.desempate[i] || !regras.desempate.includes(k)) as k (k)}<option value={k}>{t(`camp.emp.${k}`)}</option>{/each}</select>{/each}</div></div>
</details>

<style>
  details { border-top: 1px solid var(--border); margin-top: 4px; padding-top: 10px; }
  summary { cursor: pointer; font-size: 14px; } summary small, .regua small { display: block; color: var(--text-muted); font-size: 12px; line-height: 1.35; font-weight: 400; }
  .regua { display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 7px 0; border-top: 1px solid var(--border); font-size: 14px; }
  summary + .regua { margin-top: 10px; }
  .pts { width: 128px; flex: none; box-sizing: border-box; padding: 7px 9px; font-family: var(--num); text-align: center; }
  select { min-width: 0; max-width: 190px; padding: 6px 8px; }
  input[type="checkbox"] { accent-color: var(--cor); flex: none; } .marca { cursor: pointer; }
  .ordem { flex-wrap: wrap; gap: 6px; } .ordem > select, .fila { flex: 1 1 100%; max-width: none; } .fila { display: grid; gap: 6px; } .fila select { max-width: none; width: 100%; }
</style>
