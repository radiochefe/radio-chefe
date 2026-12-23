<script>

  import { t } from "./i18n.svelte.js";
  let { tipo = "tabela", linhas = 8 } = $props();
  const vezes = (n) => Array.from({ length: n }, (_, i) => i);
</script>

{#snippet b(l, a, r = 6)}<span class="osso" style:width={l} style:height="{a}px" style:border-radius="{r}px"></span>{/snippet}

{#snippet tabela(n)}
  <div class="tab">
    {#each vezes(n) as i}
      <div class="lin">{@render b("74px", 12)}{@render b(`${150 + ((i * 47) % 80)}px`, 14)}{@render b(`${110 + ((i * 31) % 70)}px`, 12)}<i></i>{@render b("52px", 20, 10)}{@render b("70px", 14)}</div>
    {/each}
  </div>
{/snippet}

{#snippet placar(n)}
  <div class="tiles">
    {#each vezes(n) as i}<div class="tile"><div class="col">{@render b("58%", 10)}{@render b("44%", 28)}{@render b("72%", 10)}</div></div>{/each}
  </div>
{/snippet}

<div class="esqueleto" data-teste="esqueleto" role="status" aria-label={t("comum.carregando")}>
  {#if tipo === "perfil"}
    {@render placar(4)}{@render placar(4)}
    <div class="card">{@render b("130px", 11)}{@render tabela(linhas)}</div>
  {:else if tipo === "estatisticas"}
    {@render placar(4)}{@render placar(4)}
    <div class="dois"><div class="card">{@render b("150px", 11)}{@render b("100%", 230, 10)}</div><div class="card">{@render b("150px", 11)}{@render b("100%", 230, 10)}</div></div>
  {:else if tipo === "corrida"}
    <div class="cab"><div class="col">{@render b("150px", 11)}{@render b("260px", 28)}{@render b("190px", 13)}</div>{@render b("74px", 48, 10)}</div>
    {@render placar(5)}
    <div class="card"><div class="lado">{#each vezes(4) as i}{@render b("110px", 30, 9)}{/each}</div>{@render b("100%", 300, 10)}</div>
    <div class="card">{@render b("130px", 11)}{@render tabela(6)}</div>
  {:else if tipo === "pistas"}
    <div class="cartoes">{#each vezes(12) as i}<div class="card col">{@render b("100%", 110, 10)}{@render b("64%", 15)}{@render b("44%", 11)}</div>{/each}</div>
  {:else if tipo === "pista"}
    <div class="cab"><div class="lado">{@render b("230px", 200, 14)}<div class="col">{@render b("60px", 10)}{@render b("240px", 28)}{@render b("320px", 13)}{@render b("170px", 34, 9)}</div></div></div>
    <div class="card">{@render b("130px", 11)}{@render tabela(4)}</div>
  {:else if tipo === "comandos"}
    <div class="cartoes largos">{#each vezes(9) as i}<div class="card col">{@render b("55%", 16)}{@render b("88%", 12)}{@render b("36%", 28, 9)}</div>{/each}</div>
  {:else if tipo === "configuracoes"}
    {#each vezes(3) as g}
      <div class="card">{@render b("120px", 11)}
        {#each vezes(4) as i}<div class="lin"><div class="col">{@render b(`${150 + ((i * 53 + g * 29) % 110)}px`, 14)}{@render b("280px", 10)}</div><i></i>{@render b("120px", 28, 9)}</div>{/each}
      </div>
    {/each}
  {:else}
    {@render tabela(linhas)}
  {/if}
</div>

<style>
  .esqueleto { animation: surge .25s ease .12s both; display: grid; gap: 14px; }
  @keyframes surge { from { opacity: 0; } to { opacity: 1; } }
  .osso {
    display: block; max-width: 100%; flex: none;
    background: linear-gradient(90deg, var(--surface-3) 25%, var(--surface-2) 45%, var(--surface-3) 65%) 0 0 / 300% 100%;
    animation: brilho 1.5s linear infinite;
  }
  @keyframes brilho { from { background-position: 100% 0; } to { background-position: 0 0; } }
  .card { margin: 0; }
  .col { display: grid; gap: 9px; align-content: start; min-width: 0; }
  .lado { display: flex; gap: 14px; align-items: flex-start; margin-bottom: 14px; }
  .cab { margin-top: 14px; display: flex; justify-content: space-between; align-items: center; }
  .cab .lado { gap: 26px; margin: 0; align-items: center; }
  .tab { display: grid; }
  .lin { display: flex; align-items: center; gap: 22px; padding: 13px 2px; border-bottom: 1px solid var(--grid); }
  .lin:last-child { border-bottom: 0; }
  .lin i { flex: 1; }
  .dois { display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }
  .dois .card, .card { overflow: hidden; }
  .card > .osso:first-child { margin-bottom: 14px; }
  .card.col > .osso:first-child { margin-bottom: 0; }
  .cartoes { display: grid; grid-template-columns: repeat(auto-fill, minmax(200px, 1fr)); gap: 12px; }
  .cartoes.largos { grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); }
  @media (max-width: 760px) { .dois { grid-template-columns: 1fr; } }
  @media (prefers-reduced-motion: reduce) { .osso { animation: none; } .esqueleto { animation: none; } }
</style>
