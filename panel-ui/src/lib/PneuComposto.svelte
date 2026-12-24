<script>

  import { tipoDoComposto } from "./pneus.js";
  let { nome = "", tam = 40 } = $props();
  const CORES = { macio: "#e5342f", medio: "#f7c81e", duro: "#f4f5f7", inter: "#2fb457", chuva: "#2f7de0", slick: "#8b939e" };
  const tipo = $derived(tipoDoComposto(nome));
  const molhado = $derived(tipo === "chuva" || tipo === "inter");
</script>

<svg viewBox="0 0 48 48" width={tam} height={tam} role="img" aria-label={nome} data-teste="pneu-composto" data-tipo={tipo}>
  <circle cx="24" cy="24" r="22.5" fill="#15181c" stroke="#59606b" stroke-width="1" />
  {#if molhado}

    <circle cx="24" cy="24" r="21.6" fill="none" stroke="#59606b" stroke-width={tipo === "chuva" ? 2.6 : 1.6} stroke-dasharray={tipo === "chuva" ? "1.8 3.86" : "1.2 4.46"} />
  {/if}

  <g fill="none" stroke={CORES[tipo]} stroke-width="3.4" stroke-linecap="round">
    <path d="M31.5 9.2 A16.6 16.6 0 0 1 31.5 38.8" /><path d="M16.5 38.8 A16.6 16.6 0 0 1 16.5 9.2" />
  </g>
  <circle cx="24" cy="24" r="12" fill="#262b32" stroke="#aeb6c0" stroke-width="1.6" />
  {#each [0, 72, 144, 216, 288] as a (a)}<path d="M22.6 21 L21.4 13.4 H26.6 L25.4 21Z" fill="#aeb6c0" transform="rotate({a} 24 24)" />{/each}
  <circle cx="24" cy="24" r="3.6" fill="#dfe4ea" stroke="#59606b" stroke-width="1" />
</svg>
