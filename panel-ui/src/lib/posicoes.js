

export function posicaoNaVolta(pts, x) {
  if (!pts.length || x < pts[0][0] || x > pts[pts.length - 1][0]) return null;
  const i = pts.findIndex((p) => p[0] >= x);
  const b = pts[i];
  if (b[0] === x || i === 0) return b[1];
  const a = pts[i - 1];
  return a[1] + ((x - a[0]) / (b[0] - a[0])) * (b[1] - a[1]);
}

export function maisPerto(lista, x, y, { raio, folga = 0, atual = null }) {
  let melhor = null, dMelhor = Infinity, dAtual = Infinity;
  for (const p of lista) {
    const pos = posicaoNaVolta(p.pts, x);
    if (pos == null) continue;
    const d = Math.abs(pos - y);
    if (p.nome === atual) dAtual = d;
    if (d < dMelhor) { dMelhor = d; melhor = p.nome; }
  }
  if (dAtual <= raio && dAtual <= dMelhor + folga) return atual;
  return dMelhor <= raio ? melhor : null;
}

export function sobrenome(nome, maximo = 11) {
  const ps = nome.trim().split(/\s+/);
  const sufixo = ps.length > 2 && /^(jr|sr|junior|júnior|neto|filho|i{2,3})\.?$/i.test(ps[ps.length - 1]);
  const n = ps.slice(sufixo ? -2 : -1).join(" ") || nome;
  return n.length > maximo ? `${n.slice(0, maximo - 1)}…` : n;
}
