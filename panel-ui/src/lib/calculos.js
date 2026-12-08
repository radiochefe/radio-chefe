

export const PASSO_M = 20;

export function tempoAcumulado(tr) {
  const mapa = new Map();
  let acc = 0;
  for (let i = 0; i < tr.d.length; i++) {
    const v = Math.max(tr.v[i], 5) / 3.6;
    const passo = (i ? tr.d[i] - tr.d[i - 1] : tr.d[i]) * PASSO_M;
    acc += passo / v;
    mapa.set(tr.d[i], { v: tr.v[i], a: tr.a[i], f: tr.f[i], t: acc });
  }
  return mapa;
}

export function limitesSetores(mapa, setores) {
  if (!setores || setores.length < 3 || !setores.every((s) => s > 0) || !mapa.size) return null;
  const pontos = [...mapa.entries()];
  const fim = pontos[pontos.length - 1][0] * PASSO_M;
  const ate = (corte) => {
    const p = pontos.find(([, x]) => x.t >= corte);
    return p ? p[0] * PASSO_M : null;
  };
  const d1 = ate(setores[0]);
  const d2 = ate(setores[0] + setores[1]);
  if (d1 == null || d2 == null) return null;
  return [[0, d1], [d1, d2], [d2, fim]];
}

export function deltaAcumulado(ref, mapa) {
  return [...mapa.entries()].filter(([d]) => ref.has(d)).map(([d, p]) => [d * PASSO_M, p.t - ref.get(d).t]);
}

export function ritmoMedio(voltas) {
  if (voltas.length < 2) return null;
  const boas = voltas.filter((v) => !v.pit && !v.primeira);
  const base = (boas.length ? boas : voltas).map((v) => v.tempo).sort((a, b) => a - b);
  return base[Math.floor(base.length / 2)];
}

export function melhorVolta(voltas) {
  const ok = voltas.filter((v) => v.tempo > 0 && v.valida && !v.pit);
  return ok.length ? ok.reduce((a, b) => (b.tempo < a.tempo ? b : a)).n : null;
}

export function melhorComTracado(voltas, tracados) {
  const ok = voltas.filter((v) => tracados.includes(v.n) && v.valida && !v.pit && v.tempo > 0);
  ok.sort((a, b) => a.tempo - b.tempo);
  return ok.length ? ok[0].n : tracados[tracados.length - 1] ?? null;
}

export function melhoresSetores(linhas) {
  const out = [null, null, null];
  for (const l of linhas) {
    if (!l.setores) continue;
    for (let i = 0; i < 3; i++) {
      const s = l.setores[i];
      if (s && (!out[i] || s < out[i].tempo)) out[i] = { tempo: s, nome: l.nome };
    }
  }
  return out;
}

export function voltaIdeal(melhores) {
  return melhores.every((s) => s) ? melhores.reduce((a, s) => a + s.tempo, 0) : null;
}

export function ordenarPistas(pistas, ordem) {
  if (ordem !== "mais" && ordem !== "menos") return pistas;
  const sinal = ordem === "mais" ? -1 : 1;
  return [...pistas].sort((a, b) => sinal * ((a.km || 0) - (b.km || 0)));
}

export function ganho(l) {
  return l.largada && l.pos && !l.fora ? l.largada - l.pos : null;
}

export const simples = (s) => (s || "").normalize("NFD").replace(/[̀-ͯ]/g, "").replace(/[_:,.?!-]/g, " ").replace(/\s+/g, " ").trim().toLowerCase();
export function procurarPistas(pistas, texto, nome = (p) => p.pista) {
  const palavras = simples(texto).split(/\s+/).filter(Boolean);
  return pistas.filter((p) => {
    const alvo = simples(`${nome(p)} ${p.pista} ${p.pista_id}`);
    return palavras.every((w) => alvo.includes(w));
  });
}
