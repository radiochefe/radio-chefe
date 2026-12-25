<script>

  import { t } from "./i18n.svelte.js";
  let { valor, mudar, nome, min = 0, max = 999, sufixo = "", vazio = "", teste = undefined } = $props();
  const ir = (x) => { const v = Number(String(x).replace(",", ".")); mudar(Number.isFinite(v) ? Math.min(max, Math.max(min, v)) : valor); };
  const texto = $derived(vazio && !valor ? vazio : `${String(valor).replace(".", ",")}${sufixo}`);
</script>

<span class="mm" data-teste={teste}>
  <button type="button" disabled={valor <= min} aria-label={t("camp.menos", { nome })} onclick={() => ir(valor - 1)}>−</button>
  <input type="text" inputmode="decimal" value={texto} aria-label={nome} onfocus={(e) => e.target.select()}
    onchange={(e) => { ir(e.target.value.replace(/[^\d.,]/g, "") || min); e.target.value = texto; }} />
  <button type="button" disabled={valor >= max} aria-label={t("camp.mais", { nome })} onclick={() => ir(valor + 1)}>+</button>
</span>

<style>
  .mm { display: inline-flex; align-items: center; border: 1px solid var(--border-strong); border-radius: 9px; overflow: hidden; flex: none; }
  button { border: 0; width: 34px; height: 34px; background: var(--surface-2); color: var(--text-secondary); font-size: 17px; cursor: pointer; }
  button:hover:not(:disabled) { color: var(--text-primary); background: var(--surface-3); }
  button:disabled { opacity: 0.35; cursor: default; }
  input { width: 56px; min-width: 0; height: 34px; padding: 0; border: 0; border-radius: 0; background: transparent; text-align: center; font-family: var(--num); font-size: 17px; font-weight: 700; color: var(--text-primary); }
</style>
