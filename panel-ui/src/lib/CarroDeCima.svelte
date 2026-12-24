<svelte:options namespace="svg" />

<script>

  import { K, corDano } from "./carro.js";

  let { tipo, asaTraseira = false, asas = null, C } = $props();
  const uid = Math.random().toString(36).slice(2, 8);

  const danoAsa = (i) => asas?.[i] || 0;
  const tinta = (i) => (danoAsa(i) >= 1 ? corDano(danoAsa(i), C.critical) : C.muted);
</script>

{#if tipo === "formula"}

  <g fill={C.axis} stroke={C.axis} stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round">

    {#each ["", "translate(202 0) scale(-1 1)"] as lado}
      <g transform={lado}>
        <path d="M101 160 H81 Q74 158 69 151 Q67.5 149 67 151.5 L66 158 Q61 158 56.5 153 Q55 151.5 54.5 154 L53.5 162 Q48.5 162.5 44 158.5 Q42.5 157 41.5 159.5 Q32 176 29 198 Q26 216 26 240 Q26 274 30 292 Q34 310 47 322 L52 328 V398 L48 414 H101 Z" fill="#1a1e24" fill-opacity="1" stroke="#474d57" stroke-width="1.1"/>
        <path d="M66 158 Q63 172 60 184 M53.5 162 Q49 178 47 196" fill="none" stroke="#454b55" stroke-width=".9"/>
        <path d="M36 184 Q32 204 31.5 226 M31.5 234 Q31 262 34.5 286 M39 299 Q43 310 52 319" fill="none" stroke="#454b55" stroke-width=".9"/>
        <path d="M26.5 230 H33 M29 288 L36 290" fill="none" stroke="#454b55" stroke-width=".9"/>
        <path d="M58 414 L61 396 M68 414 L70 398 M79 414 L80 398 M52 380 L60 372" fill="none" stroke="#454b55" stroke-width=".9"/>
        <path d="M82 170 L60 172 Q47 174 44 188 Q41 206 45 226 Q50 252 62 278 Q74 302 80 326 Q85 350 87 378 V400 H101 V170 Z" fill="#262b32" fill-opacity="1" stroke="#59606b" stroke-width="1.3"/>
        <path d="M80 173 L61 175 Q51 177 49 189 L79 186 Z" fill="#090b0e" fill-opacity="1" stroke="#59606b" stroke-width="1"/>
        <path d="M66 175 V187" fill="none" stroke="#454b55" stroke-width=".9"/>
        <path d="M50 196 Q49 214 55 234 Q62 258 74 280 Q84 304 88 332" fill="none" stroke="#454b55" stroke-width=".9"/>
        <path d="M58 206 L74 210 M59 213 L75 217 M61 220 L76 224 M63 227 L77.5 231 M65.5 234 L79 238 M68 241 L80.5 245 M71 248 L82 252" fill="none" stroke="#14171b" stroke-width="2.2"/>
        <path d="M58 207.6 L74 211.6 M59 214.6 L75 218.6 M61 221.6 L76 225.6 M63 228.6 L77.5 232.6 M65.5 235.6 L79 239.6 M68 242.6 L80.5 246.6 M71 249.6 L82 253.6" fill="none" stroke="#454b55" stroke-width=".9"/>
        <path d="M88 340 L94 342 M88.5 347 L94 349 M89 354 L94.5 356 M89.5 361 L95 363" fill="none" stroke="#454b55" stroke-width=".9"/>
        <path d="M82 151 L63 146" fill="none" stroke="#59606b" stroke-width="1.6"/><path d="M52 140 L63.5 143 V150 L53 148 Z" fill="#3a4049" fill-opacity="1" stroke="#59606b" stroke-width=".9"/>
      </g>
    {/each}
  </g>

  <g data-teste="asa-dianteira" fill={tinta(0)} stroke={tinta(0)} stroke-width="1.2"
    stroke-linejoin="round" stroke-dasharray={danoAsa(0) >= 100 ? "4 3" : null}>
    {#each ["", "translate(202 0) scale(-1 1)"] as lado}
      <g transform={lado}>
        <path d="M91 -37 Q46 -33 7 -13 V19 Q50 -6 91 -11 Z" fill-opacity=".3"/>
        <path d="M91.0 -27.6 Q47.4 -23.3 7.0 -1.5" fill="none" stroke-width="1"/>
        <path d="M91.0 -20.9 Q48.5 -16.3 7.0 6.8" fill="none" stroke-width="1"/>
        <path d="M91.0 -15.7 Q49.3 -10.9 7.0 13.2" fill="none" stroke-width="1"/>
        <path d="M3 -15 Q5 -18 8 -17 V24 H4 Q1 6 3 -15 Z" fill-opacity=".55"/>
      </g>
    {/each}
  </g>

  <g data-teste="asa-traseira" fill={tinta(1)} stroke={tinta(1)} stroke-width="1.2"
    stroke-linejoin="round" stroke-dasharray={danoAsa(1) >= 100 ? "4 3" : null}>
    <g transform="translate(0 9)"><path d="M97 388 V404 M105 388 V404" fill="none" stroke-width="2.4"/>
    <path d="M54 409 Q101 405 148 409 V425 Q101 421 54 425 Z" fill-opacity=".3"/>
    <path d="M54 427.5 Q101 423.5 148 427.5 V439 Q101 435 54 439 Z" fill-opacity=".5"/>
    <rect x="98.5" y="417" width="5" height="13" rx="1.5" fill-opacity="1" stroke="none"/>
    <path d="M49 400 Q53 399 54 402 V443 Q52 446 49 445 Z M153 400 Q149 399 148 402 V443 Q150 446 153 445 Z" fill-opacity=".55"/></g>
  </g>

  <g fill={C.axis} stroke={C.axis} stroke-width="1.4" stroke-linejoin="round" stroke-linecap="round">
    <path d="M94 -40 Q101 -50 108 -40 Q109 -8 112 30 L119 112 Q124 150 124 182 Q122 200 113 206 H89 Q80 200 78 182 Q78 150 83 112 L90 30 Q93 -8 94 -40 Z" fill="#262b32" stroke="#59606b" stroke-width="1.3"/>
    <path d="M96 -30 Q95 40 92 118 M106 -30 Q107 40 110 118" fill="none" stroke="#3f454e" stroke-width=".9"/>
    <path d="M93 4 H109 M91 60 L101 66 L111 60" fill="none" stroke="#3f454e" stroke-width=".9"/>
    <path d="M101 136 Q115 138 116 160 Q117 184 109 193 H93 Q85 184 86 160 Q87 138 101 136 Z" fill="#0c0e12" stroke-width="1.6"/>
    <rect x="92" y="147" width="18" height="5.5" rx="2.4" fill="none" stroke={C.muted} stroke-width="1.6"/>
    <path d="M91 179 Q88 164 94 152 M111 179 Q114 164 108 152" fill="none" stroke={C.muted} stroke-opacity=".6" stroke-width="2"/>
    <path d="M90 183 Q101 176 112 183" fill="none" stroke={C.muted} stroke-opacity=".7" stroke-width="4"/>
    <circle cx="101" cy="174" r="7.6" fill={C.muted} stroke="none"/>
    <path d="M95.6 170.5 Q101 166 106.4 170.5" fill="none" stroke={C.surface} stroke-width="2.6"/>
    <path d="M90 195 H112 L110 212 Q109 300 105 388 H97 Q93 300 92 212 Z" fill="#2b3138" stroke="#59606b" stroke-width="1.1"/>
    <path d="M95 197 H107 L105.5 206 H96.5 Z" fill="#0c0e12" stroke-width="1"/>
    <path d="M101 214 V386" stroke-width="2"/>
  </g>
{:else if tipo === "kart"}

  <g transform="scale({K})" fill={C.axis} stroke={C.axis} stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round">
    {#each ["", "translate(150 0) scale(-1 1)"] as lado}
      <g transform={lado}>

        <path d="M58 18 Q52 60 50 96 L48 176 L56 206" fill="none" stroke-width="2.4" />

        <path d="M30 104 Q34 98 44 98 L48 100 L48 160 Q48 166 40 166 L6 166 Q2 166 3 160 L8 132 Q12 112 30 104 Z" fill-opacity="0.45" />
        <path d="M12 150 H42 M16 138 H44" fill="none" stroke-width="1" />

        <path d="M48 120 H26 M48 150 H14" fill="none" stroke-width="1.6" />
      </g>
    {/each}
    <path d="M52 54 H98 M50 96 H100 M48 176 H102" fill="none" stroke-width="2" />

    <path d="M34 202 H116" fill="none" stroke-width="3.4" />
    <rect x="56" y="195" width="8" height="14" rx="1.5" fill-opacity="0.9" stroke="none" />

    <path d="M60 22 Q75 16 90 22 L86 52 Q75 56 64 52 Z" fill-opacity="0.5" />

    <path d="M75 52 V70" fill="none" stroke-width="2" />
    <ellipse cx="75" cy="72" rx="14" ry="5" fill="none" stroke={C.muted} stroke-width="2.4" />
    <path d="M61 72 H89" fill="none" stroke={C.muted} stroke-width="1.4" />

    <path d="M56 98 Q56 88 66 88 H84 Q94 88 94 98 L96 156 Q96 172 75 174 Q54 172 54 156 Z" fill={C.muted} fill-opacity="0.32" stroke={C.muted} stroke-opacity="0.7" />
    <path d="M62 104 Q75 98 88 104 L89 150 Q75 160 61 150 Z" fill={C.muted} fill-opacity="0.18" stroke="none" />

    <rect x="100" y="140" width="24" height="30" rx="3" fill-opacity="0.65" />
    <path d="M103 146 H121 M103 151 H121 M103 156 H121 M103 161 H121" fill="none" stroke={C.surface} stroke-width="1" />
    <circle cx="112" cy="132" r="5" fill-opacity="0.5" />
    <path d="M124 160 Q134 164 132 184 L126 196" fill="none" stroke-width="3" />
  </g>

  <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round"
    stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity="0.32">
    <path d="M8 10 Q8 -6 30 -10 Q75 -18 120 -10 Q142 -6 142 10 L136 14 Q120 4 75 2 Q30 4 14 14 Z" />
    <path d="M40 -6 Q75 -12 110 -6" fill="none" stroke-width="1" />
  </g>

  <g transform="scale({K})" data-teste="asa-traseira" fill={tinta(1)} fill-opacity="0.3" stroke={tinta(1)} stroke-width="1.4" stroke-linejoin="round"
    stroke-dasharray={danoAsa(1) >= 100 ? "5 4" : null}>
    <path d="M4 244 Q4 238 12 238 H138 Q146 238 146 244 V250 Q146 256 138 256 H12 Q4 256 4 250 Z" />
    <path d="M50 206 L42 238 M100 206 L108 238" fill="none" stroke-width="2" />
  </g>
{:else if tipo === "caminhao"}

  <defs>
    <linearGradient id="sombra-cabine-{uid}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#000" stop-opacity="0.75" /><stop offset="1" stop-color="#000" stop-opacity="0" />
    </linearGradient>
    <linearGradient id="parede-cabine-{uid}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color={C.muted} stop-opacity="0.42" /><stop offset="1" stop-color={C.muted} stop-opacity="0.12" />
    </linearGradient>
    <linearGradient id="luz-cabine-{uid}" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color={C.muted} stop-opacity="0.55" /><stop offset="1" stop-color={C.muted} stop-opacity="0.28" />
    </linearGradient>
  </defs>
  <g transform="scale({K})" stroke-linejoin="round" stroke-linecap="round">

    <g fill={C.axis} stroke={C.axis} stroke-width="1.2" opacity="0.75">
      {#each ["", "translate(150 0) scale(-1 1)"] as lado}
        <g transform={lado}>

          <path d="M8 158 H40 Q44 158 44 164 V214 Q44 220 38 220 H8 Z" fill-opacity="0.35" />
          <path d="M12 176 H40 M12 200 H40" fill="none" stroke-width="0.9" />

          <path d="M54 152 V312" fill="none" stroke-width="3.2" />
          <path d="M4 230 Q4 220 16 220 H40 Q48 220 48 230 L48 284 Q48 294 40 294 H16 Q4 294 4 284" fill-opacity="0.3" />
        </g>
      {/each}

      <rect x="58" y="158" width="34" height="50" rx="5" fill-opacity="0.55" />
      <path d="M62 166 H88 M62 176 H88 M62 186 H88 M62 196 H88" fill="none" stroke={C.surface} stroke-width="1.2" />
      <circle cx="104" cy="172" r="8" fill-opacity="0.45" /><path d="M96 172 H92" fill="none" stroke-width="2" />

      <path d="M54 214 H96 M54 300 H96" fill="none" stroke-width="2" />
      <path d="M30 257 H120" fill="none" stroke-width="4" />
      <rect x="66" y="248" width="18" height="18" rx="4" fill-opacity="0.8" stroke="none" />
    </g>

    <rect x="12" y="152" width="126" height="30" fill="url(#sombra-cabine-{uid})" stroke="none" />

    <path d="M8 112 H142 L138 152 H12 Z" fill="url(#parede-cabine-{uid})" stroke={C.muted} stroke-width="1.2" />
    <path d="M16 126 H134 M14 140 H136" fill="none" stroke="#000" stroke-opacity="0.35" stroke-width="1" />
    <rect x="62" y="122" width="26" height="12" rx="2" fill="#6da7ec" fill-opacity="0.2" stroke={C.muted} stroke-width="0.9" />
    {#each [34, 116] as ex}
      <path d="M{ex} 150 V118" fill="none" stroke={C.muted} stroke-width="5" />
      <path d="M{ex} 150 V118" fill="none" stroke={C.surface} stroke-width="2" />
      <ellipse cx={ex} cy="117" rx="3.6" ry="2" fill={C.surface} stroke={C.muted} stroke-width="1.2" />
    {/each}

    <g stroke={C.muted} stroke-width="1.4">
      <path d="M22 -2 H128 Q142 -2 143 12 L143 104 Q143 112 136 112 H14 Q7 112 7 104 L7 12 Q8 -2 22 -2 Z" fill="url(#luz-cabine-{uid})" />
      {#each ["", "translate(150 0) scale(-1 1)"] as lado}
        <g transform={lado}>

          <path d="M75 4 H26 Q15 5 14 14 L14 22 Q44 18 75 18 Z" fill="#6da7ec" fill-opacity="0.3" stroke-width="1" />
          <path d="M7 28 L13 30 L13 62 L7 64 Z" fill="#6da7ec" fill-opacity="0.25" stroke-width="0.9" />
          <path d="M8 20 L0 16" fill="none" stroke-width="1.6" /><path d="M-6 10 L1 12 L0 24 L-7 22 Z" fill={C.muted} fill-opacity="0.9" stroke="none" />
        </g>
      {/each}

      <path d="M32 30 Q75 22 118 30 L114 88 Q75 94 36 88 Z" fill={C.muted} fill-opacity="0.3" />
      <path d="M42 42 Q75 36 108 42 M40 58 Q75 52 110 58 M38 74 Q75 68 112 74" fill="none" stroke-width="0.9" />
      <path d="M24 92 H126 V104 H24 Z" fill={C.muted} fill-opacity="0.55" />
      <path d="M20 88 H26 V108 H20 Z M124 88 H130 V108 H124 Z" fill={C.muted} fill-opacity="0.85" stroke="none" />
    </g>
  </g>

  <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round" stroke-linecap="round"
    stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity="0.32">
    <path d="M6 0 Q6 -12 20 -13 H130 Q144 -12 144 0 L140 3 H10 Z" />
  </g>

  <g transform="scale({K})" data-teste="asa-traseira" stroke={tinta(1)} stroke-width="1.2" stroke-linejoin="round"
    stroke-dasharray={danoAsa(1) >= 100 ? "5 4" : null} fill={tinta(1)} fill-opacity="0.3">
    <path d="M20 304 H130 V312 Q130 316 124 316 H26 Q20 316 20 312 Z" />
  </g>
{:else if tipo === "prototipo"}

  <g transform="scale({K})" fill={C.axis} stroke={C.axis} stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round">

    <path d="M8 112 H142 L145 214 H5 Z" fill-opacity="0.22" stroke="none" />

    {#each ["", "translate(150 0) scale(-1 1)"] as lado}
      <g transform={lado}>
        <path d="M75 -20 Q58 -20 46 -14 L44 60 Q43 96 39 112 Q33 126 20 138 Q9 148 7 176 L3 214 Q-1 226 -1 240 L0 302 Q1 319 12 322 H75" fill-opacity="0.42" />
        <path d="M46 -14 Q18 -12 6 2 Q-1 12 -1 30 L0 78 Q1 102 10 113 Q17 121 25 115 Q37 106 40 88 Q45 50 46 -14 Z" fill-opacity="0.45" />

        <path d="M13 3 Q21 -6 35 -9 L35 -5 Q24 -2 17 6 Z" fill={C.muted} fill-opacity="0.55" stroke="none" />
        <path d="M11 13 H28 M11 17 H28 M10 305 H29 M10 309.5 H29 M10 314 H29" fill="none" stroke-width="1.5" />
        <path d="M38 122 Q31 160 38 214 Q43 262 40 320" fill="none" stroke-width="1" />

        <path d="M37 118 Q32 128 22 136 L30 137 Q37 130 39 122 Z" fill-opacity="0.9" stroke="none" />
        <path d="M51 113 L45 109" fill="none" stroke-width="1.2" /><path d="M41 105 L47 107 L45.5 111 L40 109 Z" fill-opacity="0.9" stroke="none" />
      </g>
    {/each}

    <path d="M75 86 Q96 88 99 118 Q101 150 98 184 Q95 212 75 236 Q55 212 52 184 Q49 150 51 118 Q54 88 75 86 Z" fill={C.surface} />
    <path d="M75 86 Q96 88 99 118 Q101 150 98 184 Q95 212 75 236 Q55 212 52 184 Q49 150 51 118 Q54 88 75 86 Z" fill-opacity="0.3" />
    <path d="M75 89 Q93 91 96 116 Q97 126 96 135 Q87 121 75 121 Q63 121 54 135 Q53 126 54 116 Q57 91 75 89 Z" fill="#6da7ec" fill-opacity="0.22" />
    <path d="M53.5 141 Q57 132 62 128 L63 150 L54.5 162 Z M96.5 141 Q93 132 88 128 L87 150 L95.5 162 Z" fill="#6da7ec" fill-opacity="0.16" stroke-width="1" />
    <path d="M67 164 H83 L80 175 H70 Z" fill-opacity="0.9" stroke-width="1" />
    <path d="M75 222 V318" stroke-width="3" />
  </g>

  <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round"
    stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity="0.3">
    <path d="M-6 17 Q-6 -8 17 -19 Q44 -30 75 -30 Q106 -30 133 -19 Q156 -8 156 17 L149.5 17 Q149.5 8 142 0 Q130 -12 104 -14 Q92 -19 75 -19 Q58 -19 46 -14 Q20 -12 8 0 Q0.5 8 0.5 17 Z" />
  </g>

  <g transform="scale({K})" data-teste="asa-traseira" fill={C.surface} stroke={tinta(1)} stroke-width="1.4" stroke-linejoin="round"
    stroke-dasharray={danoAsa(1) >= 100 ? "5 4" : null}>
    <path d="M52 314 V328 M98 314 V328" fill="none" stroke-width="2.4" />
    <path d="M3 326 H147 V343 H3 Z" fill={tinta(1)} fill-opacity={danoAsa(1) >= 1 ? 0.24 : 0.28} />
    <path d="M3 338 H147" fill="none" stroke-width="1" />
    <path d="M-2 318 H3 V346 H-2 Z M147 318 H152 V346 H147 Z" />
  </g>
{:else}

  <g transform="scale({K})" fill={C.axis} stroke={C.axis} stroke-width="1.3" stroke-linejoin="round" stroke-linecap="round">
    {#each ["", "translate(150 0) scale(-1 1)"] as lado}
      <g transform={lado}>
        <path d="M75 2 Q56 2 44 6 Q28 10 25 26 Q22 56 23 88 Q26 98 26 112 L26 160 Q26 170 23 180 Q21 212 23 238 Q26 256 44 260 Q60 263 75 263" fill-opacity="0.42" />
        <path d="M29 13 Q35 6 45 5 L44.5 9.5 Q37 11 32.5 16.5 Z" fill={C.muted} fill-opacity="0.6" stroke="none" />
        <path d="M28 252 Q35 257 45 258.5 L45 254.5 Q37 253.5 31 248.5 Z" fill={C.critical} fill-opacity="0.6" stroke="none" />
        <path d="M40 106 L46 112 L46 150 L37 141 Q36 122 40 106 Z" fill="#6da7ec" fill-opacity="0.16" stroke-width="1" />
        <path d="M39 99 L30.5 95.5 L29.5 101.5 L37.5 104 Z" fill-opacity="0.95" stroke="none" />
        <path d="M27.5 112 Q35 140 29.5 168" fill="none" stroke-width="1" />
        <path d="M27.5 170 L36 171.5 L34.5 179 L26.5 177 Z" fill-opacity="0.95" stroke="none" />
        <path d="M30 246 H44 M30.5 250 H44" fill="none" stroke-width="1.2" />
      </g>
    {/each}
    <path d="M66 12 Q75 9 84 12 L82 70 Q75 72 68 70 Z" fill-opacity="0.22" stroke-width="1" />
    <path d="M40 82 Q75 70 110 82 L104 108 Q75 100 46 108 Z" fill="#6da7ec" fill-opacity="0.22" />
    <path d="M46 112 Q75 104 104 112 L104 172 Q75 178 46 172 Z" fill-opacity="0.55" stroke-width="1.1" />
    <path d="M70 113 H80 L79 122 H71 Z" fill-opacity="0.95" stroke="none" />
    <path d="M46 176 Q75 181 104 176 L105 184 Q75 191 45 184 Z" fill="#6da7ec" fill-opacity="0.16" stroke-width="1.1" />
  </g>

  <g transform="scale({K})" data-teste="asa-dianteira" stroke={tinta(0)} stroke-width="1.2" stroke-linejoin="round" stroke-linecap="round"
    stroke-dasharray={danoAsa(0) >= 100 ? "5 4" : null} fill={tinta(0)} fill-opacity={danoAsa(0) >= 1 ? 0.3 : 0.32}>
    <path d="M19 20 Q22 2 45 -3 Q75 -9 105 -3 Q128 2 131 20 L125 20 Q121 9 104 5 Q75 0 46 5 Q29 9 25 20 Z" />
  </g>
  {#if asaTraseira}

    <g transform="scale({K})" data-teste="asa-traseira" fill={C.surface} stroke={tinta(1)} stroke-width="1.4" stroke-linejoin="round"
      stroke-dasharray={danoAsa(1) >= 100 ? "5 4" : null}>
      <path d="M54 248 V268 M96 248 V268" fill="none" stroke-width="2.4" />
      <path d="M20 266 H130 V282 H20 Z" fill={tinta(1)} fill-opacity={danoAsa(1) >= 1 ? 0.24 : 0.28} />
      <path d="M20 278 H130" fill="none" stroke-width="1" />
      <path d="M15 261 H20 V285 H15 Z M130 261 H135 V285 H130 Z" />
    </g>
  {/if}
{/if}
