
export const MAIOR = 1280;

export function medida(w, h, maior = MAIOR) {
  const k = Math.min(1, maior / Math.max(w, h));
  return [Math.max(1, Math.round(w * k)), Math.max(1, Math.round(h * k))];
}

export async function encolher(arquivo) {
  const img = await createImageBitmap(arquivo);
  const [w, h] = medida(img.width, img.height), tela = document.createElement("canvas");
  tela.width = w; tela.height = h;
  tela.getContext("2d").drawImage(img, 0, 0, w, h);
  img.close();
  return tela.toDataURL("image/jpeg", 0.82);
}

export const colunasDa = (campeonatos, cabem) => Math.max(1, Math.min(campeonatos, cabem));
