

import { CHUVA_VOLTA, voltasComChuva, voltasSafetyCar } from "./calculos.js";
import { gruposDeCurvas, nomeCurva } from "./curvas.js";
import * as F from "./fmt.js";
import { lingua, t } from "./i18n.svelte.js";

const s1 = (v) => F.numero(v, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const soma = (xs) => xs.reduce((a, x) => a + x, 0);
const media = (xs) => soma(xs) / xs.length;
const mediana = (xs) => [...xs].sort((a, b) => a - b)[Math.floor(xs.length / 2)];
const vezes = (n) => (n === 1 ? t("res.e.uma") : t("res.e.vezes", { n }));
const faixa = ([a, b]) => (a === b ? t("res.e.volta", { a }) : t("res.e.voltas", { a, b }));
const lista = (xs) => (xs.length < 2 ? xs.join("") : `${xs.slice(0, -1).join(", ")} ${t("res.e.e")} ${xs[xs.length - 1]}`);
export const deChuva = (nome) => /chuva|wet|rain/i.test(nome || "");

function dados(sessao, voltas, { classificacao = [], eventos = [], multiclasse = false }) {
  const eu = classificacao.find((l) => l.voce);
  if (!eu) return null;
  const i = multiclasse ? 5 : 4;
  const posDe = (l, n) => { const v = (l.voltas_det || []).find((x) => x[0] === n); return v ? v[i] ?? v[4] : null; };
  const minha = (n) => { const v = voltas.find((x) => x.n === n); return v ? (multiclasse && v.posicao_classe) || v.posicao : null; };
  const naClasse = classificacao.filter((l) => !multiclasse || l.classe === eu.classe);
  const final = new Map(naClasse.map((l, k) => [l, k + 1]));
  const terminou = (l) => !l.voce && !l.fora && !l.desclassificado && l.voltas > 0 && l.voltas >= (eu.voltas || 0) * 0.8;
  return { eu, rivais: naClasse.filter(terminou), final, posDe, minha, eventos,
    sc: voltasSafetyCar(eventos, voltas).map((x) => x.voltas) };
}

export function semPunicao(sessao, classificacao = [], multiclasse = false) {
  const k = classificacao.findIndex((l) => l.voce), eu = classificacao[k];
  const pos = eu && (multiclasse ? classificacao.filter((l) => l.classe === eu.classe).indexOf(eu) + 1 : k + 1);
  if (!pos || !(sessao.punicao_s > 0) || eu.gap_voltas || (eu.gap_s == null && k > 0)) return pos || null;
  const passaria = classificacao.slice(0, k).filter((l) => (!multiclasse || l.classe === eu.classe) && !l.gap_voltas
    && (eu.gap_s || 0) - (l.gap_s || 0) < sessao.punicao_s);
  return pos - passaria.length;
}

const LOGO_ANTES = 3;
function paradaAntesDoSC(d) {
  for (const [a, b] of d.sc) {
    const minhas = d.eu.paradas || [], n = minhas.filter((x) => x < a && a - x <= LOGO_ANTES).pop();
    if (n == null || minhas.some((x) => x >= a && x <= b)) continue;
    if (!d.rivais.some((l) => (l.paradas || []).some((x) => x >= a && x <= b))) continue;
    return { n, a, batida: consertos(d.eventos).some((v) => Math.abs(v - n) <= 1) };
  }
  return null;
}
const consertos = (eventos) => eventos.filter((e) => {
  try { return e.tipo === "box_saida" && JSON.parse(e.detalhe).consertou?.length; } catch { return false; }
}).map((e) => e.volta);

function paradas(sessao, voltas, d, multiclasse, classificacao) {
  const { eu, rivais, minha, eventos } = d;
  if (rivais.length < 3 || rivais.some((l) => !l.paradas)) return "";
  const meu = (eu.paradas || []).length, deles = rivais.map((l) => l.paradas.length);
  const conta = new Map();
  for (const n of deles) conta.set(n, (conta.get(n) || 0) + 1);
  const [moda, quantos] = [...conta].sort((a, b) => b[1] - a[1] || a[0] - b[0])[0];
  if (!meu && !moda) return "";
  const mais = deles.filter((n) => n > meu).length, menos = deles.filter((n) => n < meu).length;
  const maioria = quantos > rivais.length / 2, igual = maioria && moda === meu;
  const deles_v = moda ? vezes(moda) : t("res.e.nenhuma");
  const outros = quantos === rivais.length ? t("res.e.todos", { v: deles_v }) : maioria ? t("res.e.maioria", { v: deles_v })
    : t("res.e.variou", { a: Math.min(...deles), b: Math.max(...deles) });
  let texto = igual ? t(quantos === rivais.length ? "res.e.como_todos" : "res.e.como", { v: vezes(meu) })
    : meu ? t("res.e.base", { v: vezes(meu), o: outros }) : t("res.e.base0", { o: outros });

  const primeiras = rivais.filter((l) => l.paradas.length).map((l) => l.paradas[0]);

  const minhaParada = eu.paradas?.[0] ?? Infinity, delas = primeiras.length ? mediana(primeiras) : Infinity;
  const comeco = Math.abs(minhaParada - delas) <= 1 ? minhaParada - 1 : Math.min(minhaParada, delas) - 2;
  const antes = minha(comeco), depois = semPunicao(sessao, classificacao, multiclasse);
  if (!antes || !depois) return texto;
  const fim = t(sessao.punicao_s > 0 && depois !== d.final.get(eu) ? "res.e.terminaria" : antes === depois ? "res.e.igual" : "res.e.terminou",
    { a: F.pos(antes), c: F.pos(depois) });
  const consertou = consertos(eventos).length > 0;
  const diferente = mais >= rivais.length * 0.6 ? "menos" : menos >= rivais.length * 0.6 ? "mais" : null;
  if (!diferente) {
    const antesDoSC = paradaAntesDoSC(d);
    if (antesDoSC) return `${texto} ${t(antesDoSC.batida ? "res.e.sc_batida" : "res.e.sc_logo", { n: antesDoSC.n })}`;
    const dif = meu === 1 && moda === 1 && primeiras.length ? eu.paradas[0] - mediana(primeiras) : 0;
    if (Math.abs(dif) >= 3) texto += ` ${t(dif < 0 ? "res.e.antes" : "res.e.depois", { n: Math.abs(dif) })}`;
    return `${texto} ${fim}`;
  }
  if (depois < antes || (depois === 1 && antes === 1)) return `${texto} ${t(diferente === "menos" ? "res.e.certo_menos" : "res.e.certo_mais")} ${fim}`;
  if (depois - antes >= 2) return `${texto} ${t(diferente === "mais" && consertou ? "res.e.conserto" : "res.e.errado")} ${fim}`;
  return `${texto} ${fim}`;
}

function safetyCar(d) {
  const { eu, rivais, final, posDe, minha } = d;
  const frases = [];
  let parei = false;
  for (const [a, b] of d.sc) {
    const parou = (l) => (l.paradas || []).some((n) => n >= a && n <= b);
    if (paradaAntesDoSC(d)?.a === a) continue;
    const com = rivais.filter(parou), sem = rivais.filter((l) => !parou(l)), eu_parei = parou(eu);
    if (!com.length && !eu_parei) continue;
    parei ||= eu_parei;
    const ganho = (ls) => ls.map((l) => (posDe(l, a - 1) ? posDe(l, a - 1) - final.get(l) : null)).filter((x) => x != null);
    const g = ganho(com), h = ganho(sem);
    const sabe = g.length >= 3 && h.length >= 3 && Math.abs(media(g) - media(h)) >= 2;
    const parar = sabe && media(g) > media(h), ficar = sabe && !parar;

    const depois = sem.filter((l) => (l.paradas || []).some((n) => n > b)).length;
    const subiu = depois >= 3 && minha(b + 1) && minha(b + 1) - final.get(eu) >= 2;
    frases.push(eu_parei ? t(ficar && !subiu ? "res.e.sc_mal" : subiu ? "res.e.sc_subiu" : "res.e.sc_parou")
      : parar ? t("res.e.sc_ficou_mal") : ficar ? t("res.e.sc_ficou_bem") : t("res.e.sc_ficou", { n: com.length, t: rivais.length }));
  }
  return { texto: [...new Set(frases)].join(" "), parei };
}

function contraOPelotao(voltas, d) {
  const out = new Map();
  for (const v of voltas) {
    if (!(v.tempo > 0) || v.pit || v.primeira || d.sc.some(([a, b]) => v.n >= a - 1 && v.n <= b)) continue;
    const deles = d.rivais.map((l) => (l.voltas_det || []).find((x) => x[0] === v.n)).filter((x) => x?.[1] > 0 && !x[2]).map((x) => x[1]);
    if (deles.length >= 3) out.set(v.n, v.tempo - mediana(deles));
  }
  return out;
}

function pneuEChuva(voltas, d) {
  const paradasDeles = d.rivais.filter((l) => l.paradas).map((l) => l.paradas.length);
  const aMais = paradasDeles.length >= 3 && (d.eu.paradas || []).length > mediana(paradasDeles);
  const frases = [];

  const dita = (x) => ((d.eu.paradas || []).includes(x.saida) ? x.saida : x.n);
  const chuva = new Map(voltas.map((v) => [v.n, v.chuva || 0]));
  if (!voltas.some((v) => v.chuva >= CHUVA_VOLTA)) return "";
  const trocas = [];
  let entrou = null;
  for (const e of d.eventos) {
    if (e.tipo === "box_entrada") entrou = e.volta;
    if (e.tipo !== "box_saida") continue;
    try { const x = JSON.parse(e.detalhe); if (x.composto?.[0]) trocas.push({ saida: e.volta, n: entrou != null && e.volta - entrou === 1 ? entrou : e.volta, de: deChuva(x.composto[0]), para: deChuva(x.composto[1]) }); } catch {  }
  }
  const rel = contraOPelotao(voltas, d);
  const pneu = (n) => { const antes = trocas.filter((x) => x.n <= n); return antes.length ? antes[antes.length - 1].para : trocas[0]?.de; };
  const molhou = voltas.find((v) => v.chuva >= CHUVA_VOLTA).n;
  const secas = [...rel].filter(([n]) => n < molhou && pneu(n) === false).map(([, x]) => x);
  if (trocas.length && secas.length >= 3) {
    const base = mediana(secas);
    const perda = (ns) => (ns.length >= 2 ? media(ns.map((n) => rel.get(n))) - base : null);
    const slick = [...rel.keys()].filter((n) => chuva.get(n) >= CHUVA_VOLTA && pneu(n) === false);
    const p = perda(slick);
    if (p != null && p >= 1.5) frases.push(t("res.c.slick_ruim", { f: faixa([slick[0], slick[slick.length - 1]]), d: s1(p) }));
    else if (p != null && p <= 0.7) frases.push(t("res.c.slick_bom", { f: faixa([slick[0], slick[slick.length - 1]]) }));
    trocas.forEach((x, k) => {
      if (x.de === x.para) return;
      const fim = trocas[k + 1]?.n ?? Infinity;
      const q = perda([...rel.keys()].filter((n) => n > x.n && n < fim).slice(0, 4));
      const tipo = x.para ? "chuva" : "slick";
      if (q != null && q >= 1.5) frases.push(t(`res.c.${tipo}_errado`, { v: dita(x), d: s1(q) }));

      else if (q != null && !x.para && aMais && q > -1.5) frases.push(t("res.c.slick_sem_ganho", { v: dita(x) }));
      else if (q != null && !x.para && aMais && d.minha(x.n - 2) < d.final.get(d.eu)) frases.push(t("res.c.slick_tarde", { v: dita(x) }));
      else if (q != null && q <= 0.5) frases.push(t(`res.c.${tipo}_certo`, { v: dita(x) }));
    });
  }

  const boas = voltas.filter((v) => v.chuva >= CHUVA_VOLTA && rel.has(v.n));
  if (boas.length >= 3) {
    const difs = d.rivais.map((l) => {
      const xs = boas.map((v) => { const y = (l.voltas_det || []).find((z) => z[0] === v.n); return y?.[1] > 0 && !y[2] ? v.tempo - y[1] : null; }).filter((x) => x != null);
      return xs.length >= Math.max(3, boas.length * 0.6) ? media(xs) : null;
    }).filter((x) => x != null);
    if (difs.length >= 3) {
      const lugar = 1 + difs.filter((x) => x > 0).length, total = difs.length + 1;
      const f = lista(voltasComChuva(voltas).map(faixa));
      const chave = lugar === 1 ? "primeiro" : lugar <= Math.ceil(total / 3) ? "bom" : lugar > total * 2 / 3 ? "ruim" : "meio";
      frases.push(t(`res.c.${chave}`, { f, l: lugar, t: total }));
    }
  }
  return frases.join(" ");
}

export function curvaDoCorte(grupos, m) {
  let melhor = null;
  for (const g of grupos) {
    const longe = m < g.inicio ? g.inicio - m : m > g.fim ? m - g.fim : 0;
    if (longe <= 200 && (!melhor || longe < melhor.longe)) melhor = { g, longe };
  }
  return melhor?.g ?? null;
}

function punicoes(sessao, voltas, eventos, { classificacao, multiclasse, curvas }) {
  const avisos = eventos.filter((e) => e.tipo === "limite_de_pista");
  const puniu = eventos.filter((e) => e.tipo === "punicao");
  const seg = Math.round(sessao.punicao_s || 0);
  if (!puniu.length && !seg && avisos.length < 3) return "";
  const frases = [];
  for (const e of puniu) {
    const aviso = avisos.find((x) => Math.abs(x.t - e.t) < 5);
    const que = e.detalhe === "stop-and-go" ? "stop-and-go" : "drive-through";
    frases.push(aviso ? t("res.p.limite", { v: e.volta, n: parseInt(aviso.detalhe, 10), que }) : t("res.p.outra", { v: e.volta, que }));
  }
  if (seg) {
    frases.push(t(puniu.length ? "res.p.sem_cumprir" : "res.p.segundos", { s: seg }));
    const eu = classificacao.find((l) => l.voce);
    const pos = semPunicao(sessao, classificacao, multiclasse);
    const atual = eu && (multiclasse ? classificacao.filter((l) => l.classe === eu.classe) : classificacao).indexOf(eu) + 1;
    if (pos && atual && pos < atual) frases.push(t(pos === 1 ? "res.p.vitoria" : "res.p.posicao", { a: F.pos(pos), c: F.pos(atual) }));
  }
  if (!puniu.length && !seg) frases.push(t("res.p.avisos", { n: avisos.length }));

  const grupos = gruposDeCurvas(curvas), onde = new Map();
  for (const e of avisos) {
    const m = Number(String(e.detalhe).split(" ")[1]);
    const g = m >= 0 ? curvaDoCorte(grupos, m) : null;
    if (g) onde.set(g, (onde.get(g) || 0) + 1);
  }
  const lugares = [...onde].sort((a, b) => b[1] - a[1]).map(([g, n]) => t(n === 1 ? "res.p.vez" : "res.p.vezes", { c: nomeCurva(g, lingua.atual === "en"), n }));
  if (lugares.length) frases.push(t("res.p.onde", { l: lista(lugares) }));
  else if (avisos.length >= 2) frases.push(t("res.p.cuidado", { v: lista([...new Set(avisos.map((e) => e.volta))]) }));
  return frases.join(" ");
}

export function oQueDecidiu(sessao, voltas, { multiclasse = false, classificacao = [], eventos = [], curvas = [] } = {}) {
  const pontos = [];
  const d = dados(sessao, voltas, { classificacao, eventos, multiclasse });
  if (d && !sessao.abandono) {
    const sc = safetyCar(d);

    const so_sc = sc.parei && (d.eu.paradas || []).length === 1;
    const texto = [so_sc ? "" : paradas(sessao, voltas, d, multiclasse, classificacao), sc.texto].filter(Boolean).join(" ");
    if (texto) pontos.push({ chave: "estrategia", texto });
  }
  const p = punicoes(sessao, voltas, eventos, { classificacao, multiclasse, curvas });
  if (p) pontos.push({ chave: "punicao", texto: p });
  const c = d ? pneuEChuva(voltas, d) : "";
  if (c) pontos.push({ chave: "chuva", texto: c });
  return pontos;
}
