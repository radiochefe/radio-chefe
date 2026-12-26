
import { ritmoMedio, CHUVA_VOLTA } from "./calculos.js";

export const FORTE = 48;
export const de5 = (m) => Math.round(m / 5) * 5;

const mediana = (xs) => {
  if (!xs.length) return null;
  const a = [...xs].sort((x, y) => x - y), k = a.length >> 1;
  return a.length % 2 ? a[k] : (a[k - 1] + a[k]) / 2;
};

export function voltasNoGrafico(voltas, max) {
  const ordem = [...voltas].sort((a, b) => b.de - a.de || a.n - b.n);
  if (ordem.length <= max) return ordem;
  const travou = (v) => v.travou;
  const outras = ordem.filter((v) => !travou(v)), cabem = Math.max(0, max - ordem.filter(travou).length);
  const fica = new Set(cabem ? Array.from({ length: Math.min(cabem, outras.length) },
    (_, k) => outras[Math.round((k * (outras.length - 1)) / Math.max(1, Math.min(cabem, outras.length) - 1))]) : []);
  return ordem.filter((v) => travou(v) || fica.has(v));
}

export const contaTravou = (c) => c.voltas.filter((v) => v.travou).length;

export const pneusQueTravaram = (c) => [0, 1, 2, 3].map((w) => c.voltas.filter((v) => v.rodas.includes(w)).length);

export function acaso(a, n, ruins, total) {
  const c = (x, k) => { let r = 1; for (let i = 0; i < k; i++) r *= (x - i) / (i + 1); return k < 0 || k > x ? 0 : r; };
  let p = 0;
  for (let k = a; k <= Math.min(n, ruins); k++) p += (c(ruins, k) * c(total - ruins, n - k)) / c(total, n);
  return p;
}
const CLARO = 0.1;

export function leitura(c) {
  const pistas = [true, false].map((m) => c.voltas.filter((v) => v.molhado === m))
    .map((vs) => ({ vs, ruins: vs.filter((v) => v.travou) })).sort((a, b) => b.ruins.length - a.ruins.length);
  const { vs, ruins } = pistas[0];
  const pista = vs[0]?.molhado ? "molhado" : "seco";
  if (ruins.length < 3) return null;
  const ruim = (v) => v.travou;
  const com = vs.filter((v) => v.freio != null && v.freio >= FORTE), sem = vs.filter((v) => v.freio != null && v.freio < FORTE);
  const a = com.filter(ruim).length, b = sem.filter(ruim).length;
  if (com.length >= 3 && sem.length >= 3 && a / com.length >= 0.5 && a / com.length - b / sem.length >= 0.4
    && acaso(a, com.length, a + b, com.length + sem.length) < CLARO)
    return { chave: `fre.leitura.virando.${pista}`, vars: { a, com: com.length, b, sem: sem.length } };
  if (c.metros) {
    const corte = de5(Math.max(...ruins.map((v) => v.de))) + 5;
    const longe = vs.filter((v) => de5(v.de) >= corte);
    if (longe.length >= 3 && acaso(ruins.length, vs.length - longe.length, ruins.length, vs.length) < CLARO)
      return { chave: `fre.leitura.perto.${pista}`, vars: { m: corte, longe: longe.length } };
  }
  return null;
}

export function resumoTransito(d) {
  const por = Object.entries(d.por).map(([n, [a, b]]) => [Number(n), a, b]);
  const soma = (k) => por.reduce((s, x) => s + x[k], 0);
  const pior = por.reduce((m, x) => (x[1] + x[2] > m[1] ? [x[0], x[1] + x[2]] : m), [null, 0]);
  const classes = new Map();
  for (const c of d.carros) if (!c.disputa) classes.set(c.classe, (classes.get(c.classe) || 0) + c.s);
  return { total: soma(1) + soma(2), disputa: soma(1), trafego: soma(2), pior: pior[0] ? pior : null,
    classes: [...classes].sort((a, b) => b[1] - a[1]) };
}

export const voltasDoPiloto = (c) => Object.entries(c.v).map(([n, s]) => [Number(n), s]).sort((a, b) => b[1] - a[1]);

const boas = (vs) => vs.filter((v) => v.tempo > 0 && !v.pit && !v.primeira && v.n !== 1);

export function numerosDaCorrida(d) {
  const s = d.sessao, eu = d.classificacao?.find((l) => l.voce);

  const molhadas = new Set(d.molhadas ?? d.voltas.filter((v) => v.chuva >= CHUVA_VOLTA).map((v) => v.n));

  const secoAte = d.molhadas ? Infinity : Math.min(Infinity, ...molhadas);
  const partes = [false, true].map((m) => {
    const vs = d.voltas.filter((v) => v.tempo > 0 && molhadas.has(v.n) === m && (m || v.n < secoAte));
    const r = boas(vs).length >= 3 || (vs.length && vs.length === d.voltas.length) ? ritmoMedio(vs) : null;
    const normais = boas(vs).map((v) => v.tempo).filter((x) => r && x < r * 1.05);
    return { ritmo: r, desvios: normais.length > 3 ? normais.map((x) => Math.abs(x - mediana(normais))) : [] };
  });
  const desvios = partes.flatMap((p) => p.desvios);
  const detalhe = (e) => { try { return JSON.parse(e.detalhe) || {}; } catch { return {}; } };
  const conta = (tipo) => d.eventos.filter((e) => e.tipo === tipo).length;
  const box = d.eventos.filter((e) => e.tipo === "box_saida").reduce((a, e) => a + (detalhe(e).pit_lane_s || 0), 0);
  const consumo = boas(d.voltas).map((v) => v.combustivel).filter((x) => x > 0);
  return {
    largada: s.largada_classe || s.largada, chegada: s.abandono ? null : s.chegada_classe || s.chegada, abandono: !!s.abandono,
    lider: s.abandono || eu?.gap_voltas ? null : (s.chegada === 1 ? 0 : eu?.gap_s ?? null), melhor: s.melhor_volta, seco: partes[0].ritmo,
    molhado: partes[1].ritmo, varia: mediana(desvios),
    box: box || null, anuladas: d.voltas.filter((v) => !v.valida && v.n > 1).length, punicoes: conta("punicao"), danos: conta("dano"),
    consumo: mediana(consumo),
  };
}

export function ritmoContra(dele, minhas) {
  const eu = new Map((minhas || []).filter((v) => v.n > 1 && v.tempo > 0 && !v.pit).map((v) => [v.n, v.tempo]));
  const voltas = (dele?.voltas_det || []).filter(([n, t, pit]) => n > 1 && t > 0 && !pit), difs = voltas.filter(([n]) => eu.has(n)).map(([n, t]) => t - eu.get(n));
  return difs.length >= 4 ? mediana(difs) : null;
}

export function mesmosPilotos(da, db) {
  const nomes = (d) => d.classificacao?.filter((l) => !l.voce).map((l) => l.nome) || [];
  const repete = (xs) => new Set(xs.filter((n, i) => xs.indexOf(n) !== i));
  const na = nomes(da), nb = new Set(nomes(db)), fora = new Set([...repete(na), ...repete(nomes(db))]);
  const linha = (d, nome) => d.classificacao.find((l) => l.nome === nome);
  const contra = (d, nome) => ritmoContra(linha(d, nome), d.voltas);
  return na.filter((n) => nb.has(n) && !fora.has(n))
    .map((nome) => ({ nome, a: linha(da, nome)?.pos, b: linha(db, nome)?.pos, ra: contra(da, nome), rb: contra(db, nome) }));
}

const entre = (xs, k) => {
  const i = Math.floor(k), a = xs?.[i], b = xs?.[Math.min(i + 1, xs.length - 1)];
  return k < 0 || a == null || i > xs.length - 1 ? null : a + (b - a) * (k - i);
};

const PISOU = 12, ANTES = 25, DEPOIS = 60;
export function pontosDaFreada(v, zero, tr) {
  const { passo, freio, volante, acel } = v.perfil;
  const s = (m) => { const x = entre(volante, (v.de - m) / passo); return x == null ? null : Math.round(x); };
  if (tr?.fd && zero != null) {
    const ps = tr.fd.map((d, i) => ({ m: zero - d, f: Math.round(tr.ff[i] * 100), a: Math.round(tr.fa[i] * 100), s: tr.fs?.[i] ?? s(zero - d) }));
    const antes = v.de + Math.max(ANTES, 0.2 * (v.de - v.ate));
    const ini = ps.findLastIndex((x) => x.m > v.de + 12 && (x.f >= PISOU || x.m > antes)) + 1;
    let fim = ps.findIndex((x) => x.m < v.ate - 5 && (x.f >= PISOU || x.a >= 95 || x.m < v.ate - DEPOIS));
    const out = ps.slice(ini, fim < 0 ? ps.length : fim);
    if (out.some((x) => x.f >= PISOU)) return out;
  }
  return freio.map((f, i) => ({ m: v.de - i * passo, f, a: acel?.[i] ?? null, s: volante[i] }));
}

export function degrausDoVolante(ps, lado, vira = Infinity) {
  const xs = ps.filter((x) => x.s != null && x.m <= vira + 5), topo = Math.max(0, ...xs.map((x) => x.s * lado));
  if (topo < 5) return [];
  const passo = Math.max(4, topo / 5), fim = xs.findIndex((x) => x.s * lado === topo), out = [];
  for (const x of xs.slice(0, fim + 1)) {
    const v = x.s * lado;
    if (out.length ? v >= out.at(-1).v + passo || v === topo && v > out.at(-1).v : v >= 5) out.push({ m: x.m, v });
  }
  return out;
}
