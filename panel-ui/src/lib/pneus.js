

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

export function temperaturaNormal(voltas) {
  return mediana(voltasComPneus(voltas).flatMap((v) => v.pneus.flatMap((p) => [p[0], p[1], p[2]])));
}

export function faixa(temp, normal) {
  if (temp == null || normal == null) return null;
  const d = temp - normal;
  if (d <= -12) return "frio";
  if (d <= -5) return "morno";
  if (d < 5) return "ok";
  if (d < 12) return "quente";
  return "muito";
}

export const psi = (kpa) => (kpa == null ? null : kpa / KPA_POR_PSI);

export function extremos(pneus) {
  const med = pneus.map((p) => mediana([p[0], p[1], p[2]]));
  const idx = med.map((m, i) => [m, i]).filter(([m]) => m != null).sort((a, b) => a[0] - b[0]);
  if (idx.length < 2) return null;
  return { frio: idx[0][1], quente: idx[idx.length - 1][1], diferenca: idx[idx.length - 1][0] - idx[0][0] };
}
