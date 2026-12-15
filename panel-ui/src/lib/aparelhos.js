
import { api } from "./api.svelte.js";

export function vigiarAparelhos(mudou, cada = 3000) {
  let vivo = true, relogio;
  async function ver() {
    const r = await api("aparelhos_som").catch(() => null);
    if (!vivo) return;
    if (r) mudou(r);
    relogio = setTimeout(ver, cada);
  }
  ver();
  return () => { vivo = false; clearTimeout(relogio); };
}
