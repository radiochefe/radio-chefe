<script>

  import { t } from "./i18n.svelte.js";
  let { tamanho = 36, noAr = false } = $props();
</script>

<svg width={tamanho} height={tamanho} viewBox="0 0 48 48" aria-label={t("app.nome")} role="img" class:noAr>
  <defs>
    <linearGradient id="rc-g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="var(--logo-a)" />
      <stop offset="1" stop-color="var(--logo-b)" />
    </linearGradient>
  </defs>
  <rect x="1" y="1" width="46" height="46" rx="13" fill="url(#rc-g)" />
  <rect x="1.5" y="1.5" width="45" height="45" rx="12.5" fill="none" stroke="rgba(255,255,255,0.18)" />

  <path d="M12.5 27v-3.5a11.5 11.5 0 0 1 23 0V27" fill="none" stroke="#fff" stroke-width="3.4" stroke-linecap="round" />
  <rect x="9.5" y="24.5" width="7" height="11" rx="3" fill="#fff" />
  <rect x="31.5" y="24.5" width="7" height="11" rx="3" fill="#fff" />
  <path d="M13 35.5c0 3.5 3.5 4.8 8 4.8" fill="none" stroke="#fff" stroke-width="2.6" stroke-linecap="round" />
  <rect x="20.5" y="38" width="6" height="4.6" rx="2.3" fill="#fff" />
  <path d="M21 17.5a4.5 4.5 0 0 1 6 0M18.6 14.6a8 8 0 0 1 10.8 0" fill="none" stroke="#fff" stroke-width="2.2"
    stroke-linecap="round" opacity="0.85" />
</svg>

<style>
  svg { display: block; flex: none; }
  .noAr { filter: drop-shadow(0 0 10px var(--logo-glow)); }
</style>
