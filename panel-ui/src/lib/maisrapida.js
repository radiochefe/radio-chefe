

import { tempoEm } from "./porcurva.js";

export function relogioDaVolta(pontos) {
  const out = [];
  let t = 0;
  for (let i = 0; i < pontos.length; i++) {
    if (i) t += Math.max(pontos[i].m - pontos[i - 1].m, 0) / (Math.max(pontos[i].v ?? 0, 5) / 3.6);
    out.push({ m: pontos[i].m, t });
  }
  return out;
}

export function tempoNoMetro(rel, m) {
  if (!rel.length || m < rel[0].m || m > rel[rel.length - 1].m) return null;
  let lo = 0, hi = rel.length - 1;
  while (hi - lo > 1) {
    const meio = (lo + hi) >> 1;
    if (rel[meio].m <= m) lo = meio; else hi = meio;
  }
  const a = rel[lo], b = rel[hi];
  return b.m === a.m ? a.t : a.t + ((m - a.m) / (b.m - a.m)) * (b.t - a.t);
}

export function miniSetores(voltas, tamanho = 50) {
  if (voltas.length < 2 || voltas.some((v) => v.length < 2)) return { setores: [], metros: [] };
  const rels = voltas.map(relogioDaVolta);
  const de0 = Math.max(...rels.map((r) => r[0].m)), fim = Math.min(...rels.map((r) => r[r.length - 1].m));
  const setores = [];
  const metros = voltas.map(() => 0);
  for (let de = de0; de < fim - 1; de += tamanho) {
    const ate = Math.min(de + tamanho, fim);
    const tempos = rels.map((r) => tempoNoMetro(r, ate) - tempoNoMetro(r, de));
    let vencedor = 0;
    tempos.forEach((x, i) => { if (x < tempos[vencedor]) vencedor = i; });
    metros[vencedor] += ate - de;
    setores.push({ de, ate, vencedor, tempos });
  }
  return { setores, metros };
}

export function tempoDoPiloto(p, passo, m) {
  const x = Math.max(0, Math.min(m / passo, p.t.length)), k = Math.floor(x);
  const em = (i) => (i <= 0 ? 0 : p.t[Math.min(i, p.t.length) - 1] / 1000);
  return em(k) + (x - k) * (em(k + 1) - em(k));
}

export function miniSetoresPilotos(pilotos, passo, tamanho = 100) {
  const fim = Math.min(...pilotos.map((p) => p.t.length)) * passo;
  const setores = [], metros = pilotos.map(() => 0);
  for (let de = 0; de < fim - 1; de += tamanho) {
    const ate = Math.min(de + tamanho, fim);
    const tempos = pilotos.map((p) => tempoDoPiloto(p, passo, ate) - tempoDoPiloto(p, passo, de));
    let vencedor = 0;
    tempos.forEach((x, i) => { if (x < tempos[vencedor]) vencedor = i; });
    metros[vencedor] += ate - de;
    setores.push({ de, ate, vencedor, tempos });
  }
  return { setores, metros };
}

export function miniSetoresDosRelogios(relogios, fim, tamanho = 100) {
  const setores = [], metros = relogios.map(() => 0);
  if (relogios.length < 2) return { setores, metros };
  for (let de = 0; de < fim - 1; de += tamanho) {
    const ate = Math.min(de + tamanho, fim);
    const tempos = relogios.map((r) => tempoEm(r, ate) - tempoEm(r, de));
    let vencedor = 0;
    tempos.forEach((x, i) => { if (x < tempos[vencedor]) vencedor = i; });
    metros[vencedor] += ate - de;
    setores.push({ de, ate, vencedor, tempos });
  }
  return { setores, metros };
}
