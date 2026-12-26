<script>
  import { api } from "../lib/api.svelte.js";
  import Esqueleto from "../lib/Esqueleto.svelte";
  import * as F from "../lib/fmt.js";
  import SessaoLinha from "../lib/SessaoLinha.svelte";
  import CampoBusca from "../lib/CampoBusca.svelte";
  import { t } from "../lib/i18n.svelte.js";

  let { ir, filtroInicial = null, guardar = () => {} } = $props();
  const VAZIO = { modo: "", tipo: "", pista_id: "", categoria: "", carro: "", texto: "" };
  let filtro = $state({ ...VAZIO, ...(filtroInicial || {}) });
  let opcoes = $state({ pistas: [], carros: [], categorias: [], tipos: [] });

  const carrosDoTipo = $derived(opcoes.carros.filter((c) => !filtro.categoria || c.categoria === filtro.categoria));
  function trocarCategoria() {
    if (filtro.carro && !carrosDoTipo.some((c) => c.carro === filtro.carro)) filtro.carro = "";
  }
  let lista = $state(null);

  const opcoesBusca = $derived([...opcoes.categorias.map((c) => t(`hist.cat.${c}`)),
                                ...opcoes.pistas.map((p) => F.pista(p.pista)),
                                ...opcoes.carros.map((c) => ({ texto: c.carro, chaves: t(`hist.cat.${c.categoria}`) }))]);

  api("filtros").then((o) => (opcoes = o));

  let pedido = 0;
  $effect(() => {
    const n = ++pedido;
    const f = { ...filtro };
    guardar(f);
    api("eventos", f).then((l) => { if (n === pedido) lista = l; });
  });
</script>
<div class="tela">

<div class="cabeca"><div><h1>{t("hist.titulo")}</h1><div class="sub">{t("hist.sub")}</div></div></div>

{#if lista}<div class="muted total">{t(lista.length === 1 ? "hist.total1" : "hist.total", { n: lista.length })}</div>{/if}

<div class="filtros fixos">
  <select bind:value={filtro.modo} aria-label={t("est.modo")} title={t("hist.modo_dica")} data-teste="hist-modo">
    <option value="">{t("hist.modo_todos")}</option><option value="online">{t("hist.online")}</option><option value="offline">{t("hist.offline")}</option>
  </select>
  <select bind:value={filtro.tipo} aria-label={t("hist.tipo")}>
    <option value="">{t("hist.todos_tipos")}</option>
    {#each opcoes.tipos as tp}<option value={tp}>{F.tipo(tp)}</option>{/each}
    <option value="multiclasse">{t("hist.multiclasse")}</option>
    <option value="so_treino">{t("hist.so_treino")}</option><option value="so_classificacao">{t("hist.so_quali")}</option><option value="so_corrida">{t("hist.so_corrida")}</option>
  </select>
  <select bind:value={filtro.pista_id} aria-label={t("tab.pista")}>
    <option value="">{t("hist.todas_pistas")}</option>
    {#each opcoes.pistas as p}<option value={p.pista_id}>{F.pista(p.pista)}</option>{/each}
  </select>
  <select bind:value={filtro.categoria} onchange={trocarCategoria} aria-label={t("hist.categoria")}>
    <option value="">{t("hist.todas_categorias")}</option>
    {#each opcoes.categorias as c}<option value={c}>{t(`hist.cat.${c}`)}</option>{/each}
  </select>
  <select bind:value={filtro.carro} aria-label={t("tab.carro")}>
    <option value="">{t("hist.todos_carros")}</option>
    {#each carrosDoTipo as c}<option value={c.carro}>{c.carro}</option>{/each}
  </select>
  <CampoBusca bind:value={filtro.texto} opcoes={opcoesBusca} campo="historico" placeholder={t("hist.procurar")} largura="260px" />
  {#if filtro.modo || filtro.tipo || filtro.pista_id || filtro.categoria || filtro.carro || filtro.texto}
    <button class="btn" onclick={() => (filtro = { ...VAZIO })}>{t("hist.limpar")}</button>
  {/if}
</div>

<div class="card">
  {#if lista === null}
    <Esqueleto tipo="tabela" />
  {:else if !lista.length}
    <div class="vazio">{t("hist.nenhuma")}</div>
  {:else}
    <div class="rola-x"><table>
      <thead><tr><th>{t("tab.quando")}</th><th>{t("tab.pista")}</th><th>{t("tab.carro")}</th><th>{t("tab.sessoes")}</th><th class="centro">{t("tab.ganho")}</th><th class="num">{t("tab.melhor_volta")}</th><th aria-label={t("sl.favorita")}></th></tr></thead>
      <tbody>
        {#each lista as s (s.id)}
          <SessaoLinha {s} onclick={() => ir("corrida", { id: s.id })} />
        {/each}
      </tbody>
    </table></div>
  {/if}
</div>
</div>

<style>
  th.centro { text-align: center; padding-left: clamp(10px, 3vw - 8px, 40px); padding-right: clamp(10px, 3vw - 8px, 40px); }
  .rola-x { overflow-x: auto; }
  .total { margin-bottom: 8px; }

</style>
