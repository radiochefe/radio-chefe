<script>

  import Icon from "../lib/Icon.svelte";
  import dadosPt from "../lib/tutorial_legendas.json";
  import dadosEn from "../lib/tutorial_legendas_en.json";
  import { t, lingua } from "../lib/i18n.svelte.js";

  const en = $derived(lingua.atual === "en");
  const dados = $derived(en ? dadosEn : dadosPt);
  const arquivo = $derived(en ? "../media/tutorial_en.mp4" : "../media/tutorial.mp4");

  let video = $state(null);
  let tempo = $state(0);
  let legendas = $state(true);
  let erro = $state(false);
  $effect(() => { arquivo; erro = false; tempo = 0; });

  const atual = $derived(dados.legendas.find((l) => tempo >= l.t0 && tempo <= l.t1 + 0.25));
  const capAtual = $derived(dados.capitulos.reduce((c, x) => (tempo >= x.t0 - 0.05 ? x : c), dados.capitulos[0]));
  const mmss = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;

  function pular(s) {
    if (!video) return;
    video.currentTime = s;
    video.play();
  }
</script>

<div class="tela">
  <div class="cabeca">
    <div>
      <h1>{t("menu.tutorial")}</h1>
      <div class="sub">{t("tut.sub", { tempo: mmss(dados.duracao) })}</div>
    </div>
    <div class="acoes">
      <button class="btn" class:ativo={legendas} onclick={() => (legendas = !legendas)} aria-pressed={legendas}>
        <span class="cc">CC</span>{legendas ? t("tut.leg_on") : t("tut.leg_off")}</button>
    </div>
  </div>

  <div class="grade">
    <div class="player card">
      {#if erro}
        <div class="vazio">{t("tut.sem_video")}</div>
      {:else}

        <video bind:this={video} src={arquivo} controls preload="metadata"
          ontimeupdate={(e) => (tempo = e.currentTarget.currentTime)} onseeked={(e) => (tempo = e.currentTarget.currentTime)}
          onerror={() => (erro = true)}></video>
        {#if legendas && atual}

          <div class="legenda" style="height: {(dados.faixa || 0.14) * 100}%">
            <span>{#if atual.quem === "Piloto"}<b class="piloto">{t("tut.piloto")}</b> {:else if atual.quem === "Rádio Chefe"}<b class="radio">{t("tut.radio")}</b> {/if}{atual.texto}</span>
          </div>
        {/if}
      {/if}
    </div>

    <div class="card capitulos">
      <h2><Icon nome="lista" tamanho={14} />{t("tut.capitulos")}</h2>
      {#each dados.capitulos as c}
        <button class="cap" class:ativo={c === capAtual && tempo > 0} onclick={() => pular(c.t0)}>
          <span class="t num">{mmss(c.t0)}</span><span>{c.titulo}</span>
        </button>
      {/each}
    </div>
  </div>
</div>

<style>
  .grade { display: grid; grid-template-columns: minmax(0, 1fr) 260px; gap: 14px; align-items: start; }
  @media (max-width: 1200px) { .grade { grid-template-columns: 1fr; } }
  .player { position: relative; padding: 0; overflow: hidden; background: #000; }
  video { display: block; width: 100%; aspect-ratio: 16 / 9; background: #000; }
  .player { container-type: inline-size; }
  .legenda { position: absolute; left: 0; right: 0; bottom: 0; display: flex; align-items: center; justify-content: center;
             pointer-events: none; font-size: 2.05cqw; font-weight: 600; color: #fff; text-align: center; padding: 0 6%; }
  .legenda .piloto { color: #8fbaff; } .legenda .radio { color: #ff8a7a; }
  .cc { font: 800 10px var(--num); border: 1.5px solid currentColor; border-radius: 4px; padding: 1px 4px; }
  .btn.ativo { border-color: var(--brand); }
  .capitulos { display: flex; flex-direction: column; gap: 2px; }
  .cap { display: flex; gap: 10px; align-items: baseline; text-align: left; background: none; border: 0; padding: 7px 8px;
         border-radius: 8px; color: var(--text-secondary); cursor: pointer; font-size: 13.5px; }
  .cap:hover { background: var(--surface-2); color: var(--text-primary); }
  .cap.ativo { background: var(--nav-active); color: var(--nav-active-text); font-weight: 600; }
  .cap .t { color: var(--text-muted); font-size: 12px; min-width: 34px; }
</style>
