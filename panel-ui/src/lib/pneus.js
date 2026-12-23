

export const KPA_POR_PSI = 6.89476;

export function voltasComPneus(voltas) {
  return (voltas || []).filter((v) => Array.isArray(v.pneus) && v.pneus.length === 4);
}

export function itensDosPneus(voltas, trechos) {
  const lista = voltasComPneus(voltas).map((v) => ({ ...v, chave: `v${v.n}`, ordem: v.n }));
  const extras = voltasComPneus(trechos).map((x, i) => ({ ...x, trecho: true, chave: `t${i}`, ordem: x.depois + 0.5 + i / 1000 }));
  return [...lista, ...extras].sort((a, b) => a.ordem - b.ordem);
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

export function tanque(volta) {
  const q = volta?.tanque;
  if (q?.ini == null) return null;
  const r = (x) => Math.round(x * 10) / 10;
  const [tinha, ficou] = (q.box || [0, 0]).map(r);
  return { ini: r(q.ini), fim: r(q.fim), box: ficou > tinha ? { tinha, pos: r(ficou - tinha), ficou } : null };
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

  const prototipo = /lmdh|hypercar|lmp|gtp|prototipo|protótipo|dpi|group[ _-]?c/.test(x) || /^p[1-4]/i.test((classe || "").trim());
  const traseira = prototipo || /gt3|gt4|gte|gt1|gt2|gt open|sprint ?race|stock car|stockcar|cup|carrera/.test(x);
  return { traseira, prototipo };
}
