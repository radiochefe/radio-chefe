<script>

  let { pais, tamanho = 20 } = $props();
  const FAIXAS = {
    ar: ["h", ["#74acdf", 1], ["#fff", 1], ["#74acdf", 1]], at: ["h", ["#c8102e", 1], ["#fff", 1], ["#c8102e", 1]],
    be: ["v", ["#1a1a1a", 1], ["#fdda24", 1], ["#ef3340", 1]], de: ["h", ["#1a1a1a", 1], ["#d00", 1], ["#ffce00", 1]],
    es: ["h", ["#c60b1e", 1], ["#ffc400", 2], ["#c60b1e", 1]], fr: ["v", ["#002395", 1], ["#fff", 1], ["#ed2939", 1]],
    it: ["v", ["#009246", 1], ["#fff", 1], ["#ce2b37", 1]], mc: ["h", ["#ce1126", 1], ["#fff", 1]],
    pt: ["v", ["#006600", 2], ["#f00", 3]], ca: ["v", ["#d52b1e", 1], ["#fff", 2], ["#d52b1e", 1]],
    jp: ["h", ["#fff", 1]], tr: ["h", ["#e30a17", 1]], br: ["h", ["#009c3b", 1]], au: ["h", ["#012169", 1]], gb: ["h", ["#012169", 1]],
    us: ["h", ...Array.from({ length: 7 }, (_, i) => [i % 2 ? "#fff" : "#b22234", 1])], za: ["h", ["#e03c31", 1], ["#001489", 1]],
  };
  const faixas = $derived.by(() => {
    const [dir, ...cores] = FAIXAS[pais] || ["h"];
    const total = cores.reduce((s, c) => s + c[1], 0);
    let x = 0;
    return cores.map(([cor, n]) => {
      const de = x, tam = n / total;
      x += tam;
      return dir === "v" ? { x: de * 30, y: 0, w: tam * 30, h: 20, cor } : { x: 0, y: de * 20, w: 30, h: tam * 20, cor };
    });
  });
  const estrela = (cx, cy, r) => Array.from({ length: 10 }, (_, i) => {
    const a = (i * Math.PI) / 5 - Math.PI / 2, k = i % 2 ? r * 0.42 : r;
    return `${(cx + k * Math.cos(a)).toFixed(2)},${(cy + k * Math.sin(a)).toFixed(2)}`;
  }).join(" ");
</script>

{#snippet uniao()}
  <path d="M0 0 L30 20 M30 0 L0 20" stroke="#fff" stroke-width="4" />
  <path d="M0 0 L30 20 M30 0 L0 20" stroke="#c8102e" stroke-width="1.6" />
  <path d="M15 0 V20 M0 10 H30" stroke="#fff" stroke-width="6.6" />
  <path d="M15 0 V20 M0 10 H30" stroke="#c8102e" stroke-width="4" />
{/snippet}

{#if FAIXAS[pais]}
  <svg class="bandeirinha" data-pais={pais} viewBox="0 0 30 20" width={tamanho} height={(tamanho * 2) / 3} aria-hidden="true">
    {#each faixas as f, i (i)}<rect x={f.x} y={f.y} width={f.w} height={f.h} fill={f.cor} />{/each}
    {#if pais === "br"}
      <path d="M15 2 L27.5 10 L15 18 L2.5 10 Z" fill="#ffdf00" /><circle cx="15" cy="10" r="4.6" fill="#002776" />
      <path d="M10.6 9 Q15 7.6 19.4 11" fill="none" stroke="#fff" stroke-width="1" />
    {:else if pais === "gb"}{@render uniao()}
    {:else if pais === "au"}
      <svg width="15" height="10" viewBox="0 0 30 20">{@render uniao()}</svg>
      <g fill="#fff"><polygon points={estrela(7.5, 15, 2.6)} /><polygon points={estrela(22.5, 16.6, 1.6)} /><polygon points={estrela(22.5, 3.6, 1.6)} />
        <polygon points={estrela(18.8, 9, 1.6)} /><polygon points={estrela(26.2, 8, 1.6)} /></g>
    {:else if pais === "us"}
      <rect width="13" height="11.43" fill="#3c3b6e" />
      <g fill="#fff">{#each [0, 1, 2] as a}{#each [0, 1, 2, 3] as c}<circle cx={2 + c * 3} cy={2.2 + a * 3.5} r=".8" />{/each}{/each}</g>
    {:else if pais === "jp"}<circle cx="15" cy="10" r="6" fill="#bc002d" />
    {:else if pais === "tr"}
      <circle cx="11" cy="10" r="5" fill="#fff" /><circle cx="12.4" cy="10" r="4" fill="#e30a17" /><polygon points={estrela(18, 10, 2.5)} fill="#fff" />
    {:else if pais === "ca"}
      <path d="M15 3.5 L16.3 6 L18 5.3 L17.4 8.6 L19.3 7.4 L19.8 8.6 L21.6 8.4 L20.7 10.6 L21.5 11.2 L17.9 13.6 L18.2 14.8 L15.4 14.4 V17 H14.6 V14.4 L11.8 14.8 L12.1 13.6 L8.5 11.2 L9.3 10.6 L8.4 8.4 L10.2 8.6 L10.7 7.4 L12.6 8.6 L12 5.3 L13.7 6 Z" fill="#d52b1e" />
    {:else if pais === "pt"}
      <circle cx="12" cy="10" r="4" fill="#ffe000" /><path d="M9.8 7.6 H14.2 V10.6 Q14.2 13 12 13 Q9.8 13 9.8 10.6 Z" fill="#f00" /><rect x="10.9" y="8.6" width="2.2" height="2.8" fill="#fff" />
    {:else if pais === "ar"}<circle cx="15" cy="10" r="2" fill="#f6b40e" />
    {:else if pais === "es"}<rect x="6.5" y="7.5" width="3.6" height="5" rx="1" fill="#ad1519" />
    {:else if pais === "za"}
      <path d="M0 0 L12 10 L0 20 M12 10 H30" fill="none" stroke="#fff" stroke-width="7" />
      <path d="M0 0 L12 10 L0 20 M12 10 H30" fill="none" stroke="#007749" stroke-width="4" />
      <path d="M0 2.6 L8.6 10 L0 17.4 Z" fill="#ffb81c" /><path d="M0 4.4 L6.6 10 L0 15.6 Z" fill="#1a1a1a" />
    {/if}
  </svg>
{/if}

<style>
  .bandeirinha { flex: none; display: block; border-radius: 2px; box-shadow: 0 0 0 1px var(--border-strong); overflow: hidden; }
</style>
