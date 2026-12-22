

import { t } from "./i18n.svelte.js";

const MAX = 3;
const MIN_VOLTAS = 3, MIN_BANDA = 5;

const CAMBAGEM = [[5, 8], [3, 5]], FOLGA = 2, PRESSAO = 2;
const FRIO = 140, AMARELO = 100;
const CLARO = 0.65;
const MOTOR = 5, SALTO = 3;

const media = (xs) => xs.reduce((a, x) => a + x, 0) / xs.length;
const soma = (voltas, k) => voltas.reduce((a, v) => a + ((v.acerto || {})[k] || 0), 0);

function noSeco(voltas) {
  let molhada = false;
  return voltas.filter((v) => {
    const chuva = v.chuva ?? 0;
    if (chuva >= 0.2) molhada = true;
    const vale = !molhada && chuva <= 0.02;
    if (v.pit && chuva <= 0.02) molhada = false;
    return vale;
  });
}

function secas(voltas) {
  const seco = new Set(noSeco(voltas));
  return voltas.filter((v, i) => seco.has(v) && v.tempo > 0 && v.pneus?.length === 4 && !v.pit && !v.primeira && v.verde !== 0
    && !voltas[i - 1]?.pit);
}

function rodou(voltas) {
  const n = soma(voltas, "rodou");
  if (n < 2) return null;
  const freando = soma(voltas, "rodou_freando"), acelerando = soma(voltas, "rodou_acelerando");
  const naChuva = voltas.filter((v) => (v.acerto?.rodou || 0) > 0 && (v.chuva ?? 0) >= 0.2).length;
  const onde = freando > n / 2 ? "freando" : acelerando > n / 2 ? "acelerando" : "geral";
  return { peso: 10 + n, texto: t(`ace.rodou_${onde}`, { n }) + (naChuva ? " " + t("ace.rodou_chuva") : "") };
}

function motor(voltas) {
  const xs = voltas.map((v) => v.danos?.motor).filter((x) => x != null);
  if (xs.length < MIN_VOLTAS || xs[xs.length - 1] < MOTOR) return null;
  if (xs.some((x, i) => i && x - xs[i - 1] >= SALTO)) return null;
  return { peso: 9, texto: t("ace.motor", { n: xs[xs.length - 1] }) };
}

function freio(voltas) {
  const secos = noSeco(voltas);
  const frio = soma(secos, "freio_frio"), quente = soma(secos, "freio_quente"), n = frio + quente + soma(secos, "freio_bom");
  if (n < 6) return null;
  if (quente >= n * CLARO) return { peso: 8, duto: "abrir", texto: t("ace.freio_quente") };
  if (frio >= n * CLARO) return { peso: 7, duto: "fechar", texto: t("ace.freio_frio") };
  return null;
}

function travou(voltas) {
  const n = soma(voltas, "travou"), p = soma(voltas, "patinou"), lim = Math.max(4, voltas.length / 2);
  if (n >= lim && n >= p) return { peso: 6 + n / voltas.length, texto: t("ace.travou", { n }) };
  if (p >= lim) return { peso: 6 + p / voltas.length, texto: t("ace.patinou", { n: p }) };
  return null;
}

function temperatura(boas) {
  const cor = [0, 1, 2, 3].map((i) => boas.map((v) => v.pneus[i][6]).filter((x) => x != null));
  if (cor.some((c) => c.length < MIN_VOLTAS)) return null;
  const m = cor.map(media);
  for (const [nome, a, b] of [["frente", 0, 1], ["tras", 2, 3]]) {
    const eixo = (m[a] + m[b]) / 2;
    if (eixo > FRIO) return { peso: 5, duto: "fechar", texto: t(`ace.frio_${nome}`) };
    if (eixo < AMARELO) return { peso: 7.5, duto: "abrir", texto: t(`ace.quente_${nome}`) };
  }
  return null;
}

function banda(boas) {
  const out = [];
  for (const [e, nome] of [[0, "frente"], [1, "tras"]]) {
    const rodas = [2 * e, 2 * e + 1].map((i) => {
      const xs = boas.map((v) => v.pneus[i]).filter((p) => p[0] != null && p[1] != null && p[2] != null);
      if (xs.length < MIN_BANDA) return null;
      const [d, m, f] = [0, 1, 2].map((k) => media(xs.map((p) => p[k])));
      return { inclina: d - f, meio: m - (d + f) / 2 };
    });
    if (rodas.some((r) => !r)) continue;
    const [lo, hi] = CAMBAGEM[e];
    const todas = (cond) => rodas.every(cond);
    if (todas((r) => r.inclina > hi + FOLGA)) out.push({ peso: 4, texto: t(`ace.cambagem_menos_${nome}`) });
    else if (todas((r) => r.inclina < lo - FOLGA)) out.push({ peso: 3, texto: t(`ace.cambagem_mais_${nome}`) });
    if (todas((r) => r.meio > PRESSAO)) out.push({ peso: 4, texto: t(`ace.pressao_menos_${nome}`) });
    else if (todas((r) => r.meio < -PRESSAO)) out.push({ peso: 4, texto: t(`ace.pressao_mais_${nome}`) });
  }
  return out;
}

export function acertoDoCarro(voltas) {
  const boas = secas(voltas);
  if (!voltas.some((v) => v.acerto) && boas.length < MIN_VOLTAS) return "";
  const f = freio(voltas);
  let temp = boas.length >= MIN_VOLTAS ? temperatura(boas) : null;
  if (f && temp && f.duto !== temp.duto) temp = null;
  const dicas = [rodou(voltas), motor(voltas), f, travou(voltas), temp, ...(boas.length >= MIN_VOLTAS ? banda(boas) : [])]
    .filter(Boolean).sort((a, b) => b.peso - a.peso).slice(0, MAX);
  if (dicas.length) return dicas.map((d) => d.texto).join(" ");
  return boas.length >= MIN_VOLTAS ? t("ace.bom") : "";
}
