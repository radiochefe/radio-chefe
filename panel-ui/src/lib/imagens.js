

export const IMAGENS_MAX = 3;
export const BASE64_MAX = 650000;
const LADO_MAX = 1600;

export function medida(largura, altura, ladoMax = LADO_MAX) {
  const f = Math.min(1, ladoMax / Math.max(largura, altura));
  return [Math.max(1, Math.round(largura * f)), Math.max(1, Math.round(altura * f))];
}

export async function reduzirImagem(arquivo) {
  const bmp = await createImageBitmap(arquivo);
  let [w, h] = medida(bmp.width, bmp.height);
  for (let tentativa = 0; tentativa < 6; tentativa++) {
    const canvas = document.createElement("canvas");
    canvas.width = w;
    canvas.height = h;
    const g = canvas.getContext("2d");
    g.fillStyle = "#fff";
    g.fillRect(0, 0, w, h);
    g.drawImage(bmp, 0, 0, w, h);
    for (const q of [0.85, 0.72, 0.6]) {
      const url = canvas.toDataURL("image/jpeg", q);
      const dados = url.slice(url.indexOf(",") + 1);
      if (dados.length <= BASE64_MAX) return { url, tipo: "image/jpeg", dados };
    }
    [w, h] = [Math.round(w * 0.75), Math.round(h * 0.75)];
  }
  throw new Error("imagem grande demais");
}
