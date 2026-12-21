<script>

  import { api } from "./api.svelte.js";
  import * as F from "./fmt.js";
  import { C } from "./theme.js";
  import { t, lingua } from "./i18n.svelte.js";
  import { gruposDeCurvas, pontosDaVolta } from "./curvas.js";
  import { trechosDaVolta } from "./porcurva.js";
  import { miniSetoresPilotos, tempoDoPiloto } from "./maisrapida.js";
  import MapaMaisRapida from "./MapaMaisRapida.svelte";

  let { id, ordem = [], inicialRival = null, guardar = () => {}, abrir = null } = $props();
  let r = $state(null);
  let a = $state(""), b = $state("");
  $effect(() => {
    const sid = id;
    r = null;
    api("pilotos_no_tracado", sid).then((x) => {
      if (sid !== id || !x || x.pilotos.length < 2) return;
      const lugar = (p) => { const k = ordem.indexOf(p.nome); return k < 0 ? 999 : k; };
      x.pilotos.sort((p, q) => lugar(p) - lugar(q));
      const eu = Math.max(0, x.pilotos.findIndex((p) => p.voce));
      a = x.pilotos[eu].nome;
      const antes = x.pilotos.find((p) => p.nome === inicialRival && p.nome !== a);
      b = (antes || x.pilotos[eu - 1] || x.pilotos[eu + 1]).nome;
      r = x;
    });
  });
  $effect(() => { if (r) guardar(b); });
  const pa = $derived(r?.pilotos.find((p) => p.nome === a)), pb = $derived(r?.pilotos.find((p) => p.nome === b));
  const cores = $derived(C.duelo.slice(0, 2));
  const nomeDe = (p) => (p.voce ? `${p.nome} (${t("cor.voce")})` : p.nome);
  const mapa = $derived(pa && pb ? miniSetoresPilotos([pa, pb], r.passo) : null);
  const grupos = $derived(gruposDeCurvas(r?.curvas));

  const oficial = (g) => (lingua.atual === "pt-BR" ? g.nome : g.nome_en || g.nome.replace(/^Curva (\d+)$/, "Turn $1"));
  const linhas = $derived.by(() => {
    if (!pa || !pb || !grupos.length) return [];
    const fim = pa.t.length * r.passo;
    const xs = trechosDaVolta(grupos, pontosDaVolta(r.tracado), fim).map((x) => {
      const dt = (p) => tempoDoPiloto(p, r.passo, x.ate) - tempoDoPiloto(p, r.passo, x.de);
      return { de: x.de, ate: x.ate, nome: x.curva == null ? t("cmp.reta_inicial") : oficial(grupos[x.curva]), v: dt(pb) - dt(pa) };
    });
    const max = Math.max(0.05, ...xs.map((x) => Math.abs(x.v)));
    return xs.map((x) => ({ ...x, w: (Math.abs(x.v) / max) * 50 }));
  });

  let sobre = $state(null), fixa = $state(null);
  $effect(() => { id; sobre = fixa = null; });
  const acesa = $derived(sobre ?? fixa);
  const dif = $derived(pa && pb ? pb.tempo - pa.tempo : 0);
  const seg = (v, casas = 2) => F.numero(Math.abs(v), { minimumFractionDigits: casas, maximumFractionDigits: casas });
</script>

{#if pa && pb}
  <div class="card" style="margin-top: 14px" data-teste="onde-ganha">
    <h2>{t("ong.titulo")}</h2>
    <div class="muted sub">{t("ong.sub")}</div>
    <div class="escolha">
      <label><span class="cor" style:background={cores[0]}></span>
        <select bind:value={a} aria-label={t("ong.piloto_a")}>
          {#each r.pilotos as p, i (p.nome + i)}<option value={p.nome} disabled={p.nome === b}>{nomeDe(p)}</option>{/each}
        </select> <span class="num">{F.tempo(pa.tempo)}</span></label>
      <span class="muted">×</span>
      <label><span class="cor" style:background={cores[1]}></span>
        <select bind:value={b} aria-label={t("ong.piloto_b")}>
          {#each r.pilotos as p, i (p.nome + i)}<option value={p.nome} disabled={p.nome === a}>{nomeDe(p)}</option>{/each}
        </select> <span class="num">{F.tempo(pb.tempo)}</span></label>
      {#if abrir}<button class="btn" onclick={() => abrir([pa, pb].map((p) => [id, p.voce ? r.volta_sua : `r:${p.nome}`]))}>{t("ong.abrir")}</button>{/if}
      <span class="total">{Math.abs(dif) < 0.0005 ? t("ong.iguais") : t("ong.total", { nome: dif > 0 ? pa.nome : pb.nome, s: seg(dif, 3) })}</span>
    </div>
    <div class="corpo">
      <MapaMaisRapida tracado={r.tracado} setores={mapa.setores} metros={mapa.metros} {cores} nomes={[pa.nome, pb.nome]} dica="ong.dica" titulo={t("ong.titulo")} foco={linhas[acesa] ?? null} />
      {#if linhas.length}
        <div class="curvas">
          <div class="cab"><b style:color={cores[0]}>{pa.nome}</b><span class="muted">{t("ong.ganha")}</span><b style:color={cores[1]}>{pb.nome}</b></div>
          {#each linhas as x, i (i)}
            <button class="curva" class:acesa={acesa === i} aria-pressed={fixa === i} onclick={() => (fixa = fixa === i ? null : i)}
              onmouseenter={() => (sobre = i)} onmouseleave={() => (sobre = null)}>
              <span class="nome">{x.nome}</span>
              <span class="trilho"><span class="barra" style:background={x.v > 0 ? cores[0] : cores[1]}
                style:width="{x.w}%" style:left={x.v > 0 ? `${50 - x.w}%` : "50%"}></span></span>
              <span class="valor num" style:color={Math.abs(x.v) < 0.005 ? "var(--text-secondary)" : x.v > 0 ? cores[0] : cores[1]}>{seg(x.v)} s</span>
            </button>
          {/each}
        </div>
      {/if}
    </div>
    <div class="muted nota">{t("ong.nota")}</div>
  </div>
{/if}

<style>
  .sub { margin: 2px 0 12px; font-size: 13px; }
  .escolha { display: flex; gap: 12px; align-items: center; flex-wrap: wrap; margin-bottom: 14px; }
  .escolha label { display: inline-flex; gap: 8px; align-items: center; }
  .escolha select { max-width: 220px; }
  .cor { width: 14px; height: 6px; border-radius: 3px; flex: none; }
  .total { margin-left: auto; font-weight: 600; font-size: 14px; }
  .corpo { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 24px; align-items: center; }
  .curvas { display: flex; flex-direction: column; gap: 2px; min-width: 0; }
  .cab { display: flex; justify-content: space-between; gap: 10px; font-size: 13px; margin-bottom: 4px; padding: 0 8px; }
  .curva { display: grid; grid-template-columns: 130px 1fr 56px; gap: 10px; align-items: center; font: inherit; font-size: 13px;
    width: 100%; padding: 3px 8px; border: 0; border-radius: 7px; background: none; color: inherit; text-align: left; cursor: pointer; }
  .curva.acesa { background: var(--surface-3); }
  .curva[aria-pressed="true"] .nome { font-weight: 700; }
  .nome { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .trilho { position: relative; height: 10px; background: var(--surface-2); border-radius: 4px; }
  .trilho::after { content: ""; position: absolute; left: 50%; top: -3px; bottom: -3px; width: 1px; background: var(--text-secondary); opacity: .5; }
  .barra { position: absolute; top: 0; bottom: 0; border-radius: 4px; }
  .valor { text-align: right; }
  .nota { font-size: 12px; margin-top: 12px; }
</style>
