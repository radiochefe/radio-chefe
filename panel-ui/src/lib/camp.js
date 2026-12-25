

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

export const CORES = { vermelho: "#c8372d", azul: "#1f6fc4", verde: "#157f5b", laranja: "#a35f0b", roxo: "#6d45b8", grafite: "#4a5568" };

export const MODELOS = {
  f1: [25, 18, 15, 12, 10, 8, 6, 4, 2, 1],
  motogp: [25, 20, 16, 13, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1],
  indy: [50, 40, 35, 32, 30, 28, 26, 24, 22, 20, 19, 18, 17, 16, 15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5],
};

export const modeloDe = (pontos) => Object.keys(MODELOS).find((k) => MODELOS[k].join() === pontos.join()) || null;

export function pontuamAte(pontos, n) {
  const out = pontos.slice(0, n);
  while (out.length < n) out.push(Math.max(1, (out.at(-1) ?? 2) - 1));
  return out;
}

export function etapasVazias(feitas, previstas) {
  const ate = Math.min(Math.max(previstas, feitas + 1), Math.max(8, feitas + 2));
  return Array.from({ length: Math.max(0, ate - feitas - 1) }, (_, i) => feitas + 2 + i);
}

export const iniciais = (nome) => nome.trim().split(/\s+/).filter((p) => p.length > 2 || /^[A-Z0-9]/.test(p)).slice(0, 2).map((p) => [...p][0]).join("").toUpperCase() || [...nome.trim()][0]?.toUpperCase() || "";
