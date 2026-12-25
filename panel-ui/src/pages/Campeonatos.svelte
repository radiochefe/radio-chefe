<script>

  import { api } from "../lib/api.svelte.js";
  import * as F from "../lib/fmt.js";
  import { CORES, iniciais } from "../lib/camp.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import FormLiga from "../lib/FormLiga.svelte";
  import { t } from "../lib/i18n.svelte.js";

  let { ir } = $props();
  let camps = $state(null), ligas = $state([]), editando = $state(undefined);
  const carregar = () => Promise.all([api("campeonatos"), api("ligas")]).then(([c, l]) => { ligas = l; camps = c; }).catch(() => (camps = []));
  carregar();
  const grupos = $derived([...ligas.map((l) => ({ ...l, camps: camps.filter((c) => c.liga === l.id) })),
    { id: "", nome: "", camps: (camps || []).filter((c) => !ligas.some((l) => l.id === c.liga)) }].filter((g) => g.id || g.camps.length));
  const novo = (liga) => ir("novocampeonato", { liga });
  const n = (k, x) => t(x === 1 ? `${k}1` : `${k}s`, { n: x });
</script>

<div class="tela">
  {#if camps === null}<Esqueleto tipo="tabela" />
  {:else if !camps.length && !ligas.length}
    <div class="cabeca"><div><h1>{t("camp.titulo")}</h1><div class="sub">{t("camp.sub")}</div></div></div>
    <div class="escolha">
      <div class="card"><svg viewBox="0 0 260 150" aria-hidden="true"><rect x="20" y="12" width="220" height="126" rx="12" fill="none" stroke="var(--border-strong)" stroke-width="2" />
          {#each ["#c99410", "#8b97a5", "#bd7a45", "var(--surface-3)"] as c, i}<rect x="36" y={28 + i * 27} width="18" height="14" rx="4" fill={c} /><rect x="64" y={31 + i * 27} width={78 - i * 10} height="8" rx="4" fill="var(--surface-3)" /><rect x={146 + i * 15} y={31 + i * 27} width={76 - i * 15} height="8" rx="4" fill={CORES.vermelho} />{/each}</svg>
        <h3>{t("camp.criar_camp")}</h3><p>{t("camp.o_que_camp")}</p><button class="btn primario" onclick={() => novo()} data-teste="camp-criar">{t("camp.criar_camp")}</button></div>
      <div class="card"><svg viewBox="0 0 260 150" aria-hidden="true">
          {#each [["azul", 12], ["verde", 92], ["vermelho", 172]] as [c, x]}<path d="M130 40V60M130 60H{x + 38}V76" fill="none" stroke="var(--border-strong)" stroke-width="2" /><rect {x} y="76" width="76" height="60" rx="10" fill={CORES[c]} /><rect x={x + 12} y="92" width="40" height="7" rx="3.5" fill="#fff" opacity=".85" /><rect x={x + 12} y="108" width="52" height="6" rx="3" fill="#fff" opacity=".45" />{/each}
          <path d="M112 6h36v24l-18 12-18-12z" fill="var(--text-primary)" /></svg>
        <h3>{t("camp.criar_liga")}</h3><p>{t("camp.o_que_liga")}</p><button class="btn primario" onclick={() => (editando = null)} data-teste="liga-criar">{t("camp.criar_liga")}</button></div>
    </div>
  {:else}
    <div class="cabeca"><div><h1>{t("camp.titulo")}</h1><div class="sub">{ligas.length ? `${n("camp.n_liga", ligas.length)} · ` : ""}{n("camp.n_camp", camps.length)}</div></div>
      <div class="acoes"><button class="btn" onclick={() => (editando = null)} data-teste="liga-criar">{t("camp.criar_liga")}</button><button class="btn primario" onclick={() => novo()} data-teste="camp-criar">{t("camp.criar_camp")}</button></div></div>
    {#each grupos as g (g.id)}
      <section>
        {#if g.id}<div class="liga-t" data-teste="liga"><span class="escudo" style:background={CORES[g.cor]}>{iniciais(g.nome)}</span>
            <div class="meio"><h2>{g.nome}</h2><div class="muted">{n("camp.n_camp", g.camps.length)} · {n("camp.n_corrida", g.camps.reduce((s, c) => s + c.etapas, 0))}</div></div>
            <button class="btn mini" onclick={() => (editando = g)} data-teste="liga-mudar">{t("camp.liga_mudar")}</button></div>
        {:else if ligas.length}<div class="liga-t"><h2>{t("camp.soltos")}</h2></div>{/if}
        <div class="cs">
          {#each g.camps as c (c.id)}
            <button class="cc" style:--cor={CORES[c.cor]} data-teste="campeonato" onclick={() => ir("campeonato", { id: c.id })}>
              <span class="faixa">{#if c.contorno}<svg viewBox="-6 -6 112 112" aria-hidden="true"><polyline points={c.contorno} /></svg>{/if}
                <b>{c.nome}</b><span>{c.previstas ? t("camp.x_de_y", { n: c.etapas, total: c.previstas }) : n("camp.etapa", c.etapas)}{c.ultima ? ` · ${t("camp.ultima", { nome: c.ultima })}` : ""}</span></span>
              {#if c.topo.length}<span class="corpo"><span><span class="posg">{F.pos(c.pos)}</span><span class="muted">{t("camp.sua_pos")}</span></span>
                <span class="mini">{#each c.topo as x (x.pos)}<span class:eu={x.voce}><i>{x.pos}</i><span class="nm">{x.nome || t("camp.voce")}</span><span>{F.numero(x.pontos, { maximumFractionDigits: 2 })}</span></span>{/each}</span></span>
              {:else}<span class="corpo so"><span class="muted">{t("camp.sem_corridas")}</span></span>{/if}
              {#if c.previstas}<span class="segs">{#each { length: c.previstas } as _, i}<i class:ok={i < c.etapas}></i>{/each}</span>{/if}
            </button>
          {/each}
          {#if g.id && !g.camps.length}<button class="mais" onclick={() => novo(g.id)} data-teste="liga-novo"><b>+</b>{t("camp.criar_camp")}</button>{/if}
        </div>
        {#if g.id && g.camps.length}<button class="btn mini" style="margin-top:10px" onclick={() => novo(g.id)} data-teste="liga-novo">+ {t("camp.criar_nesta")}</button>{/if}
      </section>
    {/each}
  {/if}
</div>
{#if editando !== undefined}<FormLiga liga={editando} fechar={(mudou) => { editando = undefined; if (mudou) carregar(); }} />{/if}

<style>
  .escolha { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
  .escolha .card { padding: 26px; display: grid; gap: 12px; justify-items: start; align-content: start; }
  .escolha svg { width: 260px; height: 150px; justify-self: center; }
  .escolha h3 { margin: 0; font-size: 21px; } .escolha p { margin: 0; color: var(--text-secondary); line-height: 1.5; }
  .acoes { display: flex; gap: 10px; }
  section { margin-bottom: 28px; }
  .liga-t { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
  .liga-t h2 { margin: 0; font-size: 18px; text-transform: none; letter-spacing: 0; color: var(--text-primary); }
  .liga-t .meio { flex: 1; min-width: 0; } .liga-t .muted { font-size: 13px; }
  .escudo { width: 36px; height: 40px; display: grid; place-items: center; color: #fff; font-weight: 800; font-size: 13px; clip-path: polygon(0 0, 100% 0, 100% 68%, 50% 100%, 0 68%); padding-bottom: 5px; box-sizing: border-box; }
  .cs { display: grid; grid-template-columns: repeat(auto-fill, minmax(380px, 1fr)); gap: 16px; }
  .cc { display: flex; flex-direction: column; overflow: hidden; border: 1px solid var(--border); border-radius: 16px; background: var(--surface-1); padding: 0; color: inherit; font: inherit; text-align: left; cursor: pointer; transition: border-color 0.15s, transform 0.15s; }
  .cc:hover { border-color: var(--cor); transform: translateY(-2px); }
  .faixa { position: relative; min-height: 104px; background: var(--cor); color: #fff; padding: 16px 20px; overflow: hidden; box-sizing: border-box; }
  .faixa svg { position: absolute; right: 14px; top: -8px; width: 130px; height: 120px; opacity: 0.32; }
  .faixa polyline { fill: none; stroke: #fff; stroke-width: 3; stroke-linejoin: round; }
  .faixa b { font-size: 20px; display: block; position: relative; overflow-wrap: anywhere; } .faixa span { position: relative; font-size: 13px; }
  .corpo { padding: 16px 20px 18px; display: grid; grid-template-columns: 104px 1fr; gap: 18px; align-items: center; flex: 1; }
  .so { grid-template-columns: 1fr; }
  .posg { display: block; font-family: var(--num); font-size: 48px; font-weight: 700; line-height: 1; }
  .corpo .muted { font-size: 13px; }
  .mini { display: grid; gap: 7px; font-size: 13.5px; color: var(--text-secondary); min-width: 0; }
  .mini > span { display: grid; grid-template-columns: 22px 1fr auto; gap: 8px; min-width: 0; }
  .nm { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .mini i { font-style: normal; color: var(--text-muted); } .mini .eu { font-weight: 700; color: var(--text-primary); }
  .segs { display: flex; gap: 4px; padding: 0 20px 18px; } .segs i { flex: 1; height: 5px; border-radius: 3px; background: var(--surface-3); } .segs .ok { background: var(--cor); }
  .mais { min-height: 130px; border: 1.5px dashed var(--border-strong); border-radius: 16px; background: none; color: var(--text-secondary); font: inherit; cursor: pointer; }
  .mais b { display: block; font-size: 28px; color: var(--brand); } .mais:hover { border-color: var(--brand); color: var(--text-primary); }
  @media (max-width: 900px) { .escolha { grid-template-columns: 1fr; } }
</style>
