

export function confronto(tabela, a, b) {
  const x = tabela.linhas.find((l) => l.nome === a), y = tabela.linhas.find((l) => l.nome === b);
  if (!x || !y) return null;
  const r = { corrida: [0, 0], largada: [0, 0], pontos: [x.pontos, y.pontos], vitorias: [x.vitorias, y.vitorias], podios: [x.podios, y.podios], etapas: [] };
  x.etapas.forEach((ea, i) => {
    const eb = y.etapas[i];
    r.etapas.push([ea, eb]);
    if (!ea || !eb) return;
    const fim = (e) => (e.dsq ? 1000 : e.pos);
    if (fim(ea) !== fim(eb)) r.corrida[fim(ea) < fim(eb) ? 0 : 1]++;
    if (ea.largada && eb.largada && ea.largada !== eb.largada) r.largada[ea.largada < eb.largada ? 0 : 1]++;
  });
  return r;
}

export const noGrafico = (linhas, n = 6) => linhas.filter((l, i) => i < n || l.voce);

export function pontosDigitados(texto) {
  const partes = texto.trim().split(/[\s;\-–/]+|,(?=\s)|,(?=\d{2,}(?:\D|$))/).filter(Boolean);
  const nums = partes.map((p) => Number(p.replace(",", ".")));
  return partes.length && nums.every((x) => Number.isFinite(x) && x >= 0) ? nums : null;
}
