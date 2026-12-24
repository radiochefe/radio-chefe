<script>

  import { C as TEMA } from "./theme.js";
  const C = TEMA.carro;
  let { tipo = "turismo", asa = false } = $props();

  const RODAS = {
    prototipo: [[45, 45, 13], [163, 45, 13]], turismo: [[44, 44, 14], [152, 44, 14]], formula: [[43, 45, 13], [163, 45, 13]],
    kart: [[62, 49, 9], [140, 48, 10]], caminhao: [[69, 47, 11], [145, 47, 11]],
  };

  const tom = (n) => `color-mix(in srgb, ${C.muted} ${n}%, ${C.surface})`;
  const VIDRO = { fill: "#4d6d95", "stroke-width": 1 };
</script>

<svg viewBox="0 0 200 60" class="mini" aria-hidden="true" data-teste="miniatura" data-tipo={tipo}
  stroke={C.muted} fill={C.muted} stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round">
  {#if tipo === "prototipo"}

    <path d="M106 15 H170 L181 32 H120 Z" fill={tom(20)} />
    <path d="M185 18 L180 32" fill="none" stroke-width="2.6" />
    <path d="M174 8 H198 V19 H179 Z" fill={tom(50)} />
    <path d="M62 42 Q74 18 95 14.5 Q108 13 117 18 Q136 28 152 34 V42 Z" fill={tom(30)} />
    <path d="M71 32 Q81 20 95 18 L104 18.5 L100 32 Z" {...VIDRO} />
    <path d="M3 54 V50 Q13 47 19 38 Q28 25 45 25 Q61 25 70 36 Q73 39 80 39 H124 Q136 38 144 31 Q152 25 164 25 Q181 26 195 33 V50 L190 54 Z" fill={tom(42)} />
    <path d="M21 38 Q26 32 33 30" fill="none" stroke-width="2.8" stroke="#dfe6ee" />
    <path d="M78 47 H128" fill="none" stroke-width="1.3" />
  {:else if tipo === "formula"}
    <path d="M168 41 L182 30" fill="none" stroke-width="2.6" />
    <path d="M7 50 Q8 46 16 45 Q48 38 82 33 L88 36 H104 L107 19 Q111 14 118 18 Q142 31 176 39 V46 L170 53 H66 Q40 53 7 50 Z" fill={tom(38)} />
    <path d="M92 53 Q88 42 102 40 L140 43 Q154 46 158 53 Z" fill={tom(55)} stroke-width="1.2" />
    <circle cx="97" cy="29" r="6" stroke="none" />
    <path d="M3 47 V55 H26" fill="none" stroke-width="2.6" />
    <path d="M175 17 H195 V38 H180 Z" fill={tom(50)} />
  {:else if tipo === "kart"}
    <path d="M52 51 H150" fill="none" stroke-width="3" />
    <path d="M42 50 Q42 41 54 40 H70 L74 50 Z" fill-opacity="0.45" />
    <path d="M104 50 Q100 24 115 21 L125 22 Q129 36 125 50 Z" fill-opacity="0.45" />
    <circle cx="112" cy="12" r="9" fill-opacity="0.85" stroke="none" />
    <path d="M110 26 L90 30 M84 24 L93 40 M106 46 L88 40 L78 49" fill="none" stroke-width="3" />
    <rect x="128" y="32" width="17" height="14" rx="3" fill-opacity="0.55" />
  {:else if tipo === "caminhao"}
    <path d="M48 46 V13 Q48 5 57 5 H86 Q95 5 95 13 V46 Z" fill-opacity="0.4" />
    <path d="M52 10 Q58 -1 90 2 L92 10 Z" fill-opacity="0.55" />
    <path d="M52 14 H69 V28 H52 Z" {...VIDRO} />
    <path d="M95 37 H157 V46 H95 Z" fill-opacity="0.25" />
    <path d="M101 37 V11" fill="none" stroke-width="3.4" />
    <path d="M131 35 Q144 23 159 35" fill="none" stroke-width="2.8" />
  {:else}

    {#if asa}<path d="M182 13 L176 30" fill="none" stroke-width="2.6" />{/if}
    <path d="M6 53 V45 Q8 38 24 34 Q46 27 72 28 L91 15.5 Q98 12 110 12 Q130 13 150 23 Q160 27 188 28 L193 32 V49 L189 53 Z" fill={tom(40)} />
    <path d="M80 28.5 L94 18.5 Q99 16 108 16 Q122 16.5 135 24 L129 29 Z" {...VIDRO} />
    <path d="M116 17 L119 29 V47 M78 30 V47" fill="none" stroke-width="1.2" />
    <path d="M11 41 L25 37" fill="none" stroke-width="2.8" stroke="#dfe6ee" />
    {#if asa}<path d="M170 11 H198" fill="none" stroke-width="4.4" /><path d="M197 7 V17" fill="none" stroke-width="2.4" />{/if}
  {/if}
  {#each RODAS[tipo] as [x, y, r]}
    <circle cx={x} cy={y} {r} fill={C.surface} stroke-width="3.6" /><circle cx={x} cy={y} r={r * 0.32} fill-opacity="0.7" stroke="none" />
  {/each}
</svg>

<style>
  .mini { display: block; width: 124px; max-width: 100%; aspect-ratio: 200 / 60; overflow: visible; }
</style>
