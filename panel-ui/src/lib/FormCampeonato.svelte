<script>

  import { CORES, MODELOS, modeloDe, pontuamAte } from "./camp.js";
  import { t } from "./i18n.svelte.js";
  import EscolheFoto from "./EscolheFoto.svelte";
  import FundoFoto from "./FundoFoto.svelte";
  import EscolheCor from "./EscolheCor.svelte";
  import MaisMenos from "./MaisMenos.svelte";
  import EtapasEspeciais from "./EtapasEspeciais.svelte";
  import LerRegulamento from "./LerRegulamento.svelte";

  let { dados, ligas = [], botao, salvar, regulamento = true } = $props();

  let d = $state({ nome: dados.nome || "", cor: dados.cor || "vermelho", liga: dados.liga || "" }), foto = $state.raw(dados.foto || null);

  let r = $state({ pole: 0, melhor_volta: 0, treino: 0, descartes: 0, etapas_previstas: 8, corridas_por_etapa: 1, abandono_pontua: false, descarte_corrida: false, dsq_descarta: false, pole_primeira: true, falta_descarta: true, descarte_bonus: true, equipes: false, presenca: 0, equipe_carros: 0, calendario: [], ...dados.regras, pontos: [...(dados.regras?.pontos || MODELOS.f1)], pontos_2: [...(dados.regras?.pontos_2 || [])] });

  let livre = $state(!modeloDe(r.pontos)), ocupado = $state(false);
  const modelo = $derived(livre ? null : modeloDe(r.pontos));
  const maximo = $derived((r.pontos[0] || 0) + r.pole + r.melhor_volta + r.treino);
  const num = (x) => String(x).replace(".", ",");
  const resumo = $derived([r.etapas_previstas && t(r.etapas_previstas === 1 ? "camp.etapa1" : "camp.etapas", { n: r.etapas_previstas }),
    r.descartes && t(r.descartes === 1 ? "camp.n_descarte1" : "camp.n_descartes", { n: r.descartes }), t("camp.ate_pontos", { n: num(maximo) })].filter(Boolean).join(" · "));

  const temOutra = $derived(r.corridas_por_etapa > 1 || r.pontos_2.length > 0 || r.calendario.some((e) => e.corridas > 1));
  const lista = (x) => (x.match(/\d+(?:[.,]\d+)?/g) || []).map((v) => +v.replace(",", ".")).slice(0, 60);
  function usar(lido) { Object.assign(r, lido.pontos ? { pontos_2: [], equipes: "equipe_carros" in lido } : {}, lido); livre = !modeloDe(r.pontos); }
  async function enviar(e) {
    e.preventDefault();
    if (!d.nome.trim() || ocupado) return;
    ocupado = true;
    try { await salvar({ ...$state.snapshot(d), foto, liga: d.liga || null, regras: $state.snapshot(r) }); } finally { ocupado = false; }
  }

  function enter(e) {
    if (e.key !== "Enter" || !["INPUT", "SELECT"].includes(e.target.tagName)) return;
    e.preventDefault();
    const campos = [...e.currentTarget.querySelectorAll("input, select")].filter((x) => !x.disabled && x.offsetParent);
    (campos[campos.indexOf(e.target) + 1] || e.currentTarget.querySelector("[data-teste=camp-salvar]")).focus();
  }
  const REGRAS = [["etapas_previstas", 100], ["corridas_por_etapa", 5, 1], ["pole", 99], ["melhor_volta", 99], ["treino", 99], ["descartes", 20]];
  const MARCAS = $derived([["falta_descarta", !!r.descartes], ["dsq_descarta", !!r.descartes], ["descarte_bonus", !!r.descartes && !!(r.pole || r.melhor_volta || r.treino)], ["descarte_corrida", !!r.descartes && r.corridas_por_etapa > 1], ["pole_primeira", r.corridas_por_etapa > 1 && !!r.pole]].filter(([, sim]) => sim));
  const especiais = $derived(r.calendario.some((e) => e.nome || e.corridas || e.pontos !== 1 || e.bonus !== 1 || !e.descarta));
  const LARGURAS = [62, 48, 70, 55, 44, 66, 52, 60, 46, 58, 50, 64];
</script>

<form class="cria" style:--cor={CORES[d.cor]} onsubmit={enviar} onkeydown={enter}>
  <div class="passos">
    <div class="card"><h3>{t("camp.nome_cor")}</h3>
      <input type="text" class="nome" bind:value={d.nome} maxlength="60" placeholder={t("camp.nome_novo")} aria-label={t("camp.nome_novo")} data-teste="camp-nome" />
      <EscolheCor bind:cor={d.cor} />
      <EscolheFoto bind:foto sortear={!dados.id} />
      {#if ligas.length}<label class="liga">{t("camp.liga")}<select bind:value={d.liga} data-teste="camp-liga"><option value="">{t("camp.sem_liga")}</option>{#each ligas as l (l.id)}<option value={l.id}>{l.nome}</option>{/each}</select></label>{/if}
    </div>
    {#if regulamento}<div class="card"><h3>{t("camp.reg_titulo")}</h3><LerRegulamento {usar} /></div>{/if}
    <div class="card"><h3>{t("camp.pontuacao")}</h3>
      <div class="estilos">
        {#each Object.entries(MODELOS) as [k, lista] (k)}
          <button type="button" class:s={modelo === k} aria-pressed={modelo === k} onclick={() => { livre = false; r.pontos = [...lista]; }}><b>{t(`camp.modelo.${k}`)}</b><span>{lista.slice(0, 5).join(" · ")}</span></button>
        {/each}
        <button type="button" class:s={!modelo} aria-pressed={!modelo} onclick={() => (livre = true)} data-teste="camp-livre"><b>{t("camp.modelo.livre")}</b><span>{t("camp.modelo.livre_dica")}</span></button>
      </div>
      {#if temOutra}<label class="outra">{t("camp.pontos_2")}<input type="text" value={r.pontos_2.map((x) => String(x)).join(" - ")} placeholder={t("camp.pontos_2_dica")} onchange={(e) => { r.pontos_2 = lista(e.target.value); e.target.value = r.pontos_2.join(" - "); }} data-teste="camp-pontos-2" /></label>{/if}
    </div>
    <div class="card"><h3>{t("camp.regras")}</h3>
      {#each REGRAS as [k, max, min = 0] (k)}
        <div class="regua"><div>{t(`camp.r.${k}`)}<small>{t(`camp.r.${k}_dica`)}</small></div>
          <MaisMenos valor={r[k]} {min} {max} nome={t(`camp.r.${k}`)} vazio={k === "etapas_previstas" ? "—" : ""} teste="camp-r-{k}" mudar={(v) => (r[k] = v)} /></div>
      {/each}
      <label class="regua marca"><div>{t("camp.abandono_pontua")}<small>{t("camp.abandono_dica")}</small></div><input type="checkbox" bind:checked={r.abandono_pontua} /></label>
      {#each MARCAS as [k] (k)}<label class="regua marca"><div>{t(`camp.${k}`)}<small>{t(`camp.${k}_dica`)}</small></div><input type="checkbox" bind:checked={r[k]} data-teste="camp-{k}" /></label>{/each}
      <label class="regua marca"><div>{t("camp.tem_equipes")}<small>{t("camp.tem_equipes_dica")}</small></div><input type="checkbox" bind:checked={r.equipes} data-teste="camp-equipes" /></label>
      {#each [["presenca", 100, "%"], ...(r.equipes ? [["equipe_carros", 20, ""]] : [])] as [k, max, sufixo] (k)}<div class="regua"><div>{t(`camp.r.${k}`)}<small>{t(`camp.r.${k}_dica`)}</small></div>
        <MaisMenos valor={r[k]} {max} {sufixo} nome={t(`camp.r.${k}`)} vazio={t(k === "presenca" ? "camp.nenhuma" : "camp.todos")} teste="camp-r-{k}" mudar={(v) => (r[k] = Math.round(v))} /></div>{/each}
    </div>
    {#if r.etapas_previstas}<details class="card" open={especiais}><summary><h3>{t("camp.calendario")}</h3><small>{t("camp.calendario_dica")}</small></summary>
      <EtapasEspeciais regras={r} mudar={(c) => (r.calendario = c)} /></details>{/if}
  </div>
  <div class="previa">
    <div class="faixa"><FundoFoto {foto} /><b>{d.nome.trim() || t("camp.nome_novo")}</b>
      <span>{resumo}</span></div>
    {#each r.pontos as p, i (i)}
      <div class="lp p{i + 1}"><span class="n">{t("camp.ord", { n: i + 1 })}</span><span class="fant" style:width="{LARGURAS[i % 12]}%"></span>
        {#if modelo}<b class="pt">{num(p)}</b>{:else}<MaisMenos valor={p} nome={t("camp.pontos_de", { n: i + 1 })} mudar={(v) => (r.pontos[i] = v)} />{/if}</div>
    {/each}
    <div class="fim">{t("camp.pontuam")}<MaisMenos valor={r.pontos.length} min={1} max={60} nome={t("camp.pontuam")} teste="camp-ate" mudar={(v) => { r.pontos = pontuamAte(r.pontos, Math.round(v)); livre = !modeloDe(r.pontos); }} /></div>
    <div class="enviar"><button class="btn primario" disabled={!d.nome.trim() || ocupado} data-teste="camp-salvar">{botao}</button></div>
  </div>
</form>

<style>
  .cria { display: grid; grid-template-columns: 1.05fr 0.95fr; gap: 18px; align-items: start; }
  .passos { display: grid; gap: 14px; }
  h3 { margin: 0 0 14px; font-size: 15px; }
  .nome { width: 100%; margin-bottom: 14px; box-sizing: border-box; }
  .liga { display: flex; align-items: center; gap: 12px; margin-top: 16px; color: var(--text-secondary); font-size: 14px; }
  .liga select { flex: 1; min-width: 0; }
  .estilos { display: grid; grid-template-columns: 1fr 1fr; gap: 10px; }
  .estilos button { text-align: left; border: 1.5px solid var(--border-strong); border-radius: 12px; padding: 12px 14px; cursor: pointer; background: none; color: inherit; font: inherit; }
  .estilos button:hover { border-color: var(--cor); }
  .estilos .s { border-color: var(--cor); background: color-mix(in srgb, var(--cor) 13%, transparent); }
  .estilos b { display: block; font-size: 14.5px; }
  .estilos span { color: var(--text-muted); font-size: 12.5px; }
  .outra { display: grid; gap: 6px; margin-top: 14px; color: var(--text-secondary); font-size: 13.5px; }
  .regua { display: flex; justify-content: space-between; align-items: center; gap: 14px; padding: 10px 0; border-top: 1px solid var(--border); }
  h3 + .regua { border-top: 0; padding-top: 0; }
  .regua small { display: block; color: var(--text-muted); font-size: 12.5px; }
  input[type="checkbox"] { accent-color: var(--cor); }
  summary { cursor: pointer; } summary h3 { display: inline; margin: 0; } summary small { display: block; color: var(--text-muted); font-size: 12.5px; margin: 4px 0 8px; }
  .marca { cursor: pointer; }
  .previa { border: 1px solid var(--border); border-radius: 16px; overflow: hidden; background: var(--surface-1); }
  .faixa { position: relative; background: var(--cor); color: #fff; padding: 18px 22px; }
  .faixa b { position: relative; font-size: 20px; display: block; overflow-wrap: anywhere; }
  .faixa > span:last-child { position: relative; font-size: 13px; }
  .lp { display: grid; grid-template-columns: 44px 1fr auto; align-items: center; gap: 12px; padding: 6px 22px; border-top: 1px solid var(--border); min-height: 36px; }
  .n { font-family: var(--num); font-size: 19px; font-weight: 700; }
  .p1 .n { color: var(--ouro); } .p2 .n { color: var(--prata); } .p3 .n { color: var(--bronze); }
  .previa { --ouro: #c99410; --prata: #8b97a5; --bronze: #bd7a45; }
  .fant { height: 9px; border-radius: 5px; background: var(--surface-3); }
  .pt { font-family: var(--num); font-size: 18px; }
  .fim, .enviar { display: flex; justify-content: space-between; align-items: center; padding: 12px 22px; border-top: 1px solid var(--border); color: var(--text-secondary); font-size: 14px; }
  .enviar { justify-content: flex-end; position: sticky; bottom: 0; background: var(--surface-1); }
</style>
