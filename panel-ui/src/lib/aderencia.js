

const G = 9.81;
const PASSO_M = 20;
const LIMITE_G = 6;

export function forcasG(tr) {
  if (!tr || !tr.d || !tr.x || !tr.z) return [];
  const out = [];
  for (let i = 1; i < tr.d.length - 1; i++) {
    const [a, b, c] = [i - 1, i, i + 1];
    if ([a, b, c].some((k) => tr.x[k] == null || tr.z[k] == null || tr.v[k] == null)) continue;
    if (tr.d[c] - tr.d[a] !== 2) continue;

    const [x1, z1, x2, z2, x3, z3] = [tr.x[a], tr.z[a], tr.x[b], tr.z[b], tr.x[c], tr.z[c]];
    const cruz = (x2 - x1) * (z3 - z1) - (z2 - z1) * (x3 - x1);
    const ab = Math.hypot(x2 - x1, z2 - z1), bc = Math.hypot(x3 - x2, z3 - z2), ca = Math.hypot(x1 - x3, z1 - z3);
    if (ab < 5 || bc < 5 || !ca) continue;

    const dm = ab + bc;
    const [ua, ub, uc] = [tr.v[a] / 3.6, tr.v[b] / 3.6, tr.v[c] / 3.6];
    const lon = (uc * uc - ua * ua) / (2 * dm) / G;
    const curv = (2 * cruz) / (ab * bc * ca);
    const lat = (ub * ub * curv) / G;
    if (Math.abs(lat) > LIMITE_G || Math.abs(lon) > LIMITE_G) continue;
    out.push({ m: tr.d[b] * PASSO_M, lat, lon });
  }
  return out;
}

function percentil(xs, p) {
  if (!xs.length) return null;
  const a = [...xs].sort((q, r) => q - r);
  return a[Math.min(a.length - 1, Math.floor(p * (a.length - 1)))];
}

export function resumoAderencia(listas) {
  const total = (p) => Math.hypot(p.lat, p.lon);
  const limite = percentil(listas.flat().map(total), 0.95);
  return {
    limite,
    voltas: listas.map((l) => ({
      freada: l.length ? -Math.min(0, ...l.map((p) => p.lon)) : null,
      curva: l.length ? Math.max(...l.map((p) => Math.abs(p.lat))) : null,
      perto: l.length && limite ? l.filter((p) => total(p) >= 0.9 * limite).length / l.length : null,
    })),
  };
}
