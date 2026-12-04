<script>

  import { api } from "../lib/api.svelte.js";
  import { definirIdioma } from "../lib/i18n.svelte.js";
  import Logo from "../lib/Logo.svelte";

  let { fim } = $props();
  let salvando = $state(false);

  const TIRAS = 24, L = 70, A = 49, W = L / TIRAS;
  const tiras = Array.from({ length: TIRAS }, (_, i) => i);

  async function escolher(l) {
    if (salvando) return;
    salvando = true;
    definirIdioma(l);
    try { await api("idioma_salvar", l); } catch {  }
    fim(l);
  }
</script>

<div class="fundo">
  <div class="caixa">
    <Logo tamanho={56} />
    <h1>Language</h1>

    <div class="opcoes">
      {#each [["pt-BR", "br", "Português", "Bandeira do Brasil"], ["en", "us", "English", "Flag of the United States"]] as [l, id, nome, rotulo]}
        <button class="opcao" disabled={salvando} onclick={() => escolher(l)} aria-label={nome}>
          <svg class="bandeira" viewBox="-2 -5 74 59" role="img" aria-label={rotulo}>
            <defs>

              <symbol id="pano-{id}" viewBox="0 0 70 49" width="70" height="49">
                {#if id === "br"}
                  <rect width="70" height="49" fill="#009c3b" />
                  <path d="M35 5 L64 24.5 L35 44 L6 24.5 Z" fill="#ffdf00" />
                  <circle cx="35" cy="24.5" r="11.5" fill="#002776" />
                  <path d="M23.8 22.3 Q35 18.6 46.1 26.6" fill="none" stroke="#fff" stroke-width="2.4" />
                  <g fill="#fff"><circle cx="30" cy="28.5" r=".9" /><circle cx="35" cy="31" r=".9" /><circle cx="39.5" cy="29" r=".9" />
                    <circle cx="33" cy="33.5" r=".7" /><circle cx="37.5" cy="33.5" r=".7" /><circle cx="28" cy="25.5" r=".6" /></g>
                {:else}
                  <rect width="70" height="49" fill="#fff" />
                  {#each Array(7) as _, i}<rect y={i * 7.54} width="70" height="3.77" fill="#b22234" />{/each}
                  <rect width="30" height="26.4" fill="#3c3b6e" />
                  <g fill="#fff">
                    {#each Array(5) as _, a}{#each Array(6) as _, c}<circle cx={3 + c * 4.8} cy={3 + a * 5.1} r=".95" />{/each}{/each}
                    {#each Array(4) as _, a}{#each Array(5) as _, c}<circle cx={5.4 + c * 4.8} cy={5.55 + a * 5.1} r=".95" />{/each}{/each}
                  </g>
                {/if}
              </symbol>
              {#each tiras as i}
                <clipPath id="tira-{id}-{i}"><rect x={i * W} y="-1" width={W + 0.35} height={A + 2} /></clipPath>
              {/each}

              <linearGradient id="dobra-{id}" x1="0" x2="1" y1="0" y2="0">
                <stop offset="0" stop-color="#000" stop-opacity=".18" /><stop offset=".25" stop-color="#fff" stop-opacity=".16" />
                <stop offset=".5" stop-color="#000" stop-opacity=".2" /><stop offset=".75" stop-color="#fff" stop-opacity=".14" />
                <stop offset="1" stop-color="#000" stop-opacity=".2" />
              </linearGradient>
            </defs>
            {#each tiras as i}
              <g clip-path="url(#tira-{id}-{i})">
                <g class="onda" style="--i:{i}; --amp:{(0.35 + (i / TIRAS) * 1.6).toFixed(2)}"><use href="#pano-{id}" /><rect class="luz" width="70" height="49" fill="url(#dobra-{id})" /></g>
              </g>
            {/each}
          </svg>
          <span class="nome">{nome}</span>
        </button>
      {/each}
    </div>
  </div>
</div>

<style>
  .fundo { height: 100%; display: grid; place-items: center; padding: 24px;
           background: radial-gradient(800px 420px at 50% 0%, var(--glow), transparent 70%); }
  .caixa { width: min(640px, 100%); background: var(--surface-1); border: 1px solid var(--border); border-radius: 20px;
           padding: 30px 30px 34px; display: flex; flex-direction: column; align-items: center; text-align: center;
           box-shadow: var(--shadow-up); }
  h1 { font-size: 30px; margin: 16px 0 26px; letter-spacing: -0.01em; }
  .opcoes { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; width: 100%; }
  .opcao { display: flex; flex-direction: column; align-items: center; gap: 14px; padding: 26px 16px 22px; border-radius: 16px;
           background: var(--surface-2); border: 1px solid var(--border-strong); color: var(--text-primary); cursor: pointer;
           transition: border-color .2s, box-shadow .2s, transform .2s; }
  .opcao:hover:not(:disabled), .opcao:focus-visible { border-color: var(--brand); transform: translateY(-3px); box-shadow: 0 0 0 3px var(--ring); }
  .nome { font-size: 21px; font-weight: 700; }
  .bandeira { width: 150px; height: auto; overflow: visible; filter: drop-shadow(0 10px 14px rgba(0, 0, 0, .45));
              transition: transform .25s; }
  .opcao:hover .bandeira { transform: scale(1.06) rotate(-2deg); }

  .onda { animation: balanca 2.6s ease-in-out infinite; animation-delay: calc(var(--i) * -0.09s); }
  .luz { animation: luz 2.6s ease-in-out infinite; animation-delay: calc(var(--i) * -0.09s); opacity: .55; }

  @keyframes balanca { 0%, 100% { transform: translateY(calc(var(--amp) * var(--forca, 1) * -1px)); }
                       50% { transform: translateY(calc(var(--amp) * var(--forca, 1) * 1px)); } }
  @keyframes luz { 0%, 100% { opacity: .25; } 50% { opacity: .7; } }

  .opcao:hover .onda { --forca: 2.4; animation-duration: 1.3s; }
  .opcao:hover .luz { animation-duration: 1.3s; }
  @media (prefers-reduced-motion: reduce) { .onda, .luz { animation: none; } .bandeira, .opcao { transition: none; } }
</style>
