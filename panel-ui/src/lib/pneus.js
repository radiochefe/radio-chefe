

export const KPA_POR_PSI = 6.89476;

export function voltasComPneus(voltas) {
  return (voltas || []).filter((v) => Array.isArray(v.pneus) && v.pneus.length === 4);
}

function mediana(xs) {
  const a = xs.filter((x) => x != null).sort((p, q) => p - q);
  if (!a.length) return null;
  const m = Math.floor(a.length / 2);
  return a.length % 2 ? a[m] : (a[m - 1] + a[m]) / 2;
}

export const FAIXAS = { frio: 55, morno: 70, quente: 90, muito: 105 };

export function faixa(temp) {
  if (temp == null) return null;
  if (temp < FAIXAS.frio) return "frio";
  if (temp < FAIXAS.morno) return "morno";
  if (temp < FAIXAS.quente) return "ok";
  if (temp < FAIXAS.muito) return "quente";
  return "muito";
}

export const psi = (kpa) => (kpa == null ? null : kpa / KPA_POR_PSI);

export function extremos(pneus) {
  const med = pneus.map((p) => mediana([p[0], p[1], p[2]]));
  const idx = med.map((m, i) => [m, i]).filter(([m]) => m != null).sort((a, b) => a[0] - b[0]);
  if (idx.length < 2) return null;
  return { frio: idx[0][1], quente: idx[idx.length - 1][1], diferenca: idx[idx.length - 1][0] - idx[0][0] };
}

export function asas(classe, carro) {
  const x = `${classe || ""} ${carro || ""}`.toLowerCase();
  const traseira = /gt3|gt4|gte|gt1|gt2|gt open|lmdh|hypercar|lmp|prototipo|protótipo|\bp[1-4]|sprint ?race|dpi|group c|stock car|stockcar|cup|carrera/.test(x);
  return { traseira, dianteira: /mclaren.*(720s|gt3)/.test(x) };
}
