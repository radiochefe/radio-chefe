

import { PASSO_M } from "./calculos.js";

export function gruposDeCurvas(curvas) {
  const out = [];
  for (const c of curvas || []) {
    const ant = out[out.length - 1];
    if (ant && ant.nome === c.nome) {
      ant.ns.push(c.n);
      ant.fim = Math.max(ant.fim, c.fim);
    } else out.push({ ns: [c.n], nome: c.nome, nome_en: c.nome_en, inicio: c.inicio, fim: c.fim });
  }
  return out;
}

export const numeros = (g) => (g.ns.length > 1 ? `${g.ns[0]}–${g.ns[g.ns.length - 1]}` : `${g.ns[0]}`);

export function nomeCurva(g, ingles = false) {
  if (/^Curva \d+$/.test(g.nome)) return `${ingles ? "Turn" : "Curva"} ${g.ns[0]}`;
  return (ingles && g.nome_en) || g.nome;
}

export const noSetor = (g, [de, ate]) => (g.inicio + g.fim) / 2 >= de && (g.inicio + g.fim) / 2 < ate;

export function lugar(grupos, m) {
  if (!grupos.length) return null;
  const dentro = grupos.find((g) => m >= g.inicio && m <= g.fim);
  if (dentro) return { curva: dentro, dentro: true };
  return { curva: grupos.find((g) => g.inicio > m) || grupos[0], dentro: false };
}

export function pontosDaVolta(tr) {
  const fino = (tr.fd || []).length > tr.d.length;
  const [d, v, a, f, g0] = fino ? [tr.fd, tr.fv, tr.fa, tr.ff, tr.fm] : [tr.d, tr.v, tr.a, tr.f, tr.m];
  const g = semPontoMorto(g0 || []);
  return d.map((x, i) => ({ m: fino ? x : x * PASSO_M, v: v[i], a: a[i], f: f[i], g: g[i] }));
}

export function semPontoMorto(marchas) {
  const out = [...marchas];
  let antes = null;
  for (let i = 0; i < out.length; i++) {
    if (out[i] === 0 && antes != null) out[i] = antes;
    else if (out[i] > 0) antes = out[i];
  }
  const primeira = out.find((x) => x > 0);
  for (let i = 0; i < out.length && out[i] === 0 && primeira != null; i++) out[i] = primeira;

  for (let i = 1; i < out.length - 1; i++) {
    const a = out[i - 1], g = out[i], b = out[i + 1];
    if (g <= 0 || a <= 0 || b <= 0 || (g >= Math.min(a, b) && g <= Math.max(a, b))) continue;
    if (Math.abs(g - a) >= 2 || Math.abs(g - b) >= 2) out[i] = a;
  }
  return out;
}

const VAO_M = 100;
export function fecharVolta(pts, xy = (p) => [p.x, p.y, p.m], noMetro = (p, m) => ({ ...p, m })) {
  if (pts.length < 10) return pts;
  const [ax, ay, am] = xy(pts[pts.length - 1]), [bx, by, bm] = xy(pts[0]);
  const vao = Math.hypot(bx - ax, by - ay);
  return vao > VAO_M || bm > VAO_M ? pts : [...pts, noMetro(pts[0], am + vao)];
}

export function preencherBuracos(pts, passo = 20, max = 400) {
  const out = [];
  for (let i = 0; i < pts.length; i++) {
    const a = pts[i - 1], b = pts[i];
    if (a && b[3] - a[3] > passo * 1.5 && b[3] - a[3] <= max) {
      const n = Math.round((b[3] - a[3]) / passo);
      for (let k = 1; k < n; k++) {
        const r = k / n;
        out.push([a[0] + (b[0] - a[0]) * r, a[1] + (b[1] - a[1]) * r, a[2] + (b[2] - a[2]) * r, a[3] + (b[3] - a[3]) * r, a[4], true]);
      }
    }
    out.push(b);
  }
  return out;
}

export const deVoltaAntiga = (tr) => !tr.rival && !((tr.fd || []).length > tr.d.length);

export function pontoEm(pontos, m) {
  if (!pontos.length) return null;
  let i = 0, j = pontos.length - 1;
  while (j - i > 1) {
    const k = (i + j) >> 1;
    if (pontos[k].m <= m) i = k;
    else j = k;
  }
  return Math.abs(pontos[j].m - m) < Math.abs(pontos[i].m - m) ? pontos[j] : pontos[i];
}

const ANTES_M = 400;
const DEPOIS_M = 300;
const FREIO = 0.05;
const FUNDO = 0.95;

export function naCurva(pontos, grupos, i) {
  const g = grupos[i];
  const de = Math.max(g.inicio - ANTES_M, i ? Math.min(grupos[i - 1].fim, g.inicio) : 0);
  const ate = Math.min(g.fim + DEPOIS_M, i + 1 < grupos.length ? Math.max(grupos[i + 1].inicio, g.fim) : Infinity);
  const dentro = pontos.filter((p) => p.m >= g.inicio && p.m <= g.fim);
  if (!dentro.length) return null;
  const lento = dentro.reduce((x, p) => (p.v < x.v ? p : x));
  const zona = pontos.filter((p) => p.m >= de && p.m <= g.fim);
  const pico = zona.reduce((x, p, k) => (p.f > zona[x].f ? k : x), 0);
  let freada = null;
  if (zona[pico].f >= FREIO) {
    let k = pico;
    while (k > 0 && zona[k - 1].f >= FREIO) k--;
    freada = g.inicio - zona[k].m;
  }
  const fundo = pontos.find((p) => p.m >= lento.m && p.m <= ate && p.a >= FUNDO);
  return { freada, freio: freada == null ? 0 : zona[pico].f, vmin: lento.v, fundo: fundo ? fundo.m - lento.m : null };
}

export const MUITAS = 30;
const CABEM = 45;

export function comNumero(curvas) {
  if (curvas.length <= MUITAS) return curvas;
  const primeiras = gruposDeCurvas(curvas).map((g) => curvas.find((c) => c.inicio === g.inicio));
  return primeiras.length <= CABEM ? primeiras : primeiras.filter((_, i) => i === 0 || (i + 1) % 5 === 0);
}

export function desenharMapa(mapa, { lado = 1000, margem = 80, raio = 19, setores = [], extra = null } = {}) {
  const xs = mapa.pontos.map((p) => p[0]), ys = mapa.pontos.map((p) => p[1]);
  const x0 = Math.min(...xs), y1 = Math.max(...ys);
  const maior = Math.max(Math.max(...xs) - x0, y1 - Math.min(...ys)) || 1;
  const k = lado / maior;
  const pts = mapa.pontos.map(([x, y, m]) => ({ x: (x - x0) * k + margem, y: (y1 - y) * k + margem, m }));
  const n = pts.length;
  const em = (i) => pts[((i % n) + n) % n];
  const giro = (i) => {
    const a = em(i - 2), b = em(i), c = em(i + 2);
    const d = Math.atan2(c.y - b.y, c.x - b.x) - Math.atan2(b.y - a.y, b.x - a.x);
    return Math.abs(Math.atan2(Math.sin(d), Math.cos(d)));
  };
  const postos = [];
  const folga = (x, y) => Math.min(
    ...pts.map((p) => Math.hypot(p.x - x, p.y - y) - raio - 6),
    ...postos.map((p) => Math.hypot(p.x - x, p.y - y) - 2 * raio - 3));

  const encaixar = (i) => {
    const p = pts[i], a = em(i - 2), b = em(i + 2);
    const fora = Math.atan2(p.y - (a.y + b.y) / 2, p.x - (a.x + b.x) / 2);
    let melhor = null;
    for (const dist of [40, 56, 76, 100]) {
      for (const desvio of [0, 0.5, -0.5, 1, -1, Math.PI, Math.PI - 0.6, Math.PI + 0.6]) {
        const x = p.x + Math.cos(fora + desvio) * dist, y = p.y + Math.sin(fora + desvio) * dist;
        const livre = folga(x, y);
        if (!melhor || livre > melhor.livre) melhor = { x, y, livre };
        if (livre >= 0) break;
      }
      if (melhor.livre >= 0) break;
    }
    const posto = { x: melhor.x, y: melhor.y, px: p.x, py: p.y };
    postos.push(posto);
    return posto;
  };
  const curvas = [];
  const numerar = (c) => {
    const idx = pts.map((_, i) => i).filter((i) => pts[i].m >= c.inicio && pts[i].m <= c.fim);
    if (idx.length) curvas.push({ c, n: c.n, ...encaixar(idx.reduce((x, j) => (giro(j) > giro(x) ? j : x))) });
  };
  const numeradas = comNumero(mapa.curvas);
  numeradas.forEach(numerar);

  if (setores.length) {
    const p = pts[0], q = pts[Math.min(3, n - 1)], g = Math.atan2(q.y - p.y, q.x - p.x);
    postos.push({ x: p.x + 31 * Math.cos(g) + 30 * Math.sin(g), y: p.y + 31 * Math.sin(g) - 30 * Math.cos(g) });
  }

  const marcas = setores.map(([inicio], k) => {
    const i = pts.reduce((x, p, j) => (Math.abs(p.m - inicio) < Math.abs(pts[x].m - inicio) ? j : x), 0);
    const a = em(i - 1), b = em(i + 1);
    return { n: k + 1, graus: (Math.atan2(b.y - a.y, b.x - a.x) * 180) / Math.PI, ...encaixar(i) };
  });
  if (extra && !numeradas.includes(extra)) numerar(extra);
  return { pts, curvas, setores: marcas, largura: (Math.max(...xs) - x0) * k + 2 * margem,
    altura: (y1 - Math.min(...ys)) * k + 2 * margem };
}
