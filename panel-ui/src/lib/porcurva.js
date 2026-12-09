
import { pontosDaVolta } from "./curvas.js";

const FOLGA_M = 50;
const SOBRA_S = 0.3;

export function tempoEm(curva, m) {
  let i = 0, j = curva.length - 1;
  if (m <= curva[0][0]) return curva[0][1];
  if (m >= curva[j][0]) return curva[j][1];
  while (j - i > 1) {
    const k = (i + j) >> 1;
    if (curva[k][0] <= m) i = k;
    else j = k;
  }
  const [a, ta] = curva[i], [b, tb] = curva[j];
  return ta + ((tb - ta) * (m - a)) / (b - a);
}

export function relogio(x, fim) {
  const { fd = [], ft = [] } = x.tracado;
  const out = [[fim, x.tempo]];
  for (let i = fd.length - 1; i >= 0; i--) {
    const [m1, t1] = out[out.length - 1];
    if (ft[i] != null && fd[i] > 0 && fd[i] < m1 && ft[i] > 0 && ft[i] < t1) out.push([fd[i], ft[i]]);
  }
  if (out.length < fd.length * 0.9 || out.length < 10) return null;
  out.push([0, 0]);
  out.reverse();
  return out;
}

function passos(x, fim) {
  const ps = pontosDaVolta(x.tracado).filter((p) => p.m < fim);
  if (!ps.length) return [];
  const out = [];
  let m = 0, v = ps[0].v;
  for (const p of [...ps, { m: fim, v: ps[ps.length - 1].v }]) {
    if (p.m > m) out.push([p.m, (p.m - m) / (Math.max((p.v + v) / 2, 5) / 3.6)]);
    m = Math.max(m, p.m);
    v = p.v;
  }
  return out;
}

const tresSetores = (x) => (x.setores?.length === 3 && x.setores.every((s) => s > 0) ? x.setores : null);

function acertar(ps, cortes, tempos, limpa) {
  const out = [[0, 0]];
  let antes = 0, feito = 0;
  tempos.forEach((tempo, k) => {
    const ate = cortes[k];
    const meus = ps.filter(([m]) => m > antes && m <= ate);
    const soma = meus.reduce((s, [, dt]) => s + dt, 0);
    let dts = meus.map(([, dt]) => (dt * tempo) / soma);
    if (limpa && meus.length) {
      const estimado = limpa.passos.filter(([m]) => m > antes && m <= ate).reduce((s, [, dt]) => s + dt, 0);
      const ajuste = limpa.tempos[k] / estimado;
      const base = meus.map(([, dt]) => dt * ajuste);
      const sobra = tempo - soma * ajuste;
      const atraso = base.map((dt, i) => {
        const de = i ? meus[i - 1][0] : antes;
        return Math.max(0, dt - (tempoEm(limpa.curva, meus[i][0]) - tempoEm(limpa.curva, de)));
      });
      const total = atraso.reduce((s, a) => s + a, 0);
      if (sobra > SOBRA_S && total > 0) dts = base.map((dt, i) => dt + (sobra * atraso[i]) / total);
    }
    let t = feito;
    meus.forEach(([m], i) => out.push([m, (t += dts[i])]));
    feito += tempo;
    antes = ate;
  });
  return out;
}

export function temposDasVoltas(dados, fim) {
  const reais = dados.map((x) => relogio(x, fim));
  if (reais.every(Boolean)) return reais;
  const comSetor = dados.map((_, i) => i).filter((i) => tresSetores(dados[i]));
  const todasComSetor = comSetor.length === dados.length;
  const i0 = dados.reduce((m, x, i) => (x.tempo < dados[m].tempo ? i : m), 0);
  const rapida = dados[i0], ps0 = passos(rapida, fim);
  const inteira = reais[i0] || acertar(ps0, [fim], [rapida.tempo]);
  const s0 = todasComSetor ? tresSetores(rapida) : null;
  const metroDe = (t) => (inteira.find((p) => p[1] >= t) || [fim])[0];
  const cortes = s0 ? [metroDe(s0[0]), metroDe(s0[0] + s0[1]), fim] : [fim];
  const temposDe = (x) => {
    const s = s0 && tresSetores(x);
    return s ? [s[0], s[1], x.tempo - s[0] - s[1]] : [x.tempo];
  };
  const limpa = { passos: ps0, tempos: temposDe(rapida), curva: reais[i0] || acertar(ps0, cortes, temposDe(rapida)) };
  return dados.map((x, i) => reais[i] || (i === i0 ? limpa.curva : acertar(passos(x, fim), cortes, temposDe(x), limpa)));
}

export function trechosDaVolta(grupos, pontos, fim) {
  const inicios = grupos.map((g, i) => {
    const antes = i ? grupos[i - 1].fim : 0;
    const reta = pontos.filter((p) => p.m >= antes && p.m <= g.inicio);
    if (g.inicio <= antes || !reta.length) return g.inicio;
    return Math.max(antes, reta.reduce((a, p) => (p.v > a.v ? p : a)).m - FOLGA_M);
  });
  const out = inicios.map((de, i) => ({ curva: i, de, ate: inicios[i + 1] ?? fim }));
  if (out.length && out[0].de < FOLGA_M) out[0].de = 0;
  else if (out.length) out.unshift({ curva: null, de: 0, ate: out[0].de });
  return out.filter((x) => x.ate > x.de);
}

export function diferencas(ref, curva, trechos) {
  const d = (m) => tempoEm(curva, m) - tempoEm(ref, m);
  return trechos.map((x) => d(x.ate) - d(x.de));
}

export function escala(valores, total) {
  const [a = 0, b = 0] = valores.map(Math.abs).sort((x, y) => y - x);
  if (b > 0 && a > 4 * b) return b * 1.5;
  return Math.max(a, Math.min(Math.abs(total), 3 * a)) || 1;
}
