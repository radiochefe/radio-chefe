

import { simples } from "./calculos.js";

const texto = (o) => (typeof o === "string" ? o : o.texto);

export function sugerir(digitado, opcoes, recentes = [], max = 10) {
  const d = simples(digitado || "").trim();
  const vistos = new Set();
  const unico = (o) => {
    const k = simples(texto(o));
    if (!k || vistos.has(k) || k === d) return false;
    vistos.add(k);
    return true;
  };
  if (!d) return [];
  const comeca = (s) => s.startsWith(d) || s.split(/[\s\-–·,()]+/).some((w) => w.startsWith(d));
  const doHistorico = recentes.filter((r) => comeca(simples(r))).map((r) => ({ texto: r, recente: true }));
  const todas = opcoes.map((o) => (typeof o === "string" ? { texto: o } : o));
  const primeiro = todas.filter((o) => comeca(simples(o.texto)));
  const contem = todas.filter((o) => !comeca(simples(o.texto)) && simples(o.texto).includes(d));

  const pelaChave = todas.filter((o) => o.chaves && comeca(simples(o.chaves)));
  return [...doHistorico, ...primeiro, ...contem, ...pelaChave].filter(unico).slice(0, max);
}

export function resolver(o, opcoes) {
  if (o && o.valor !== undefined) return o;
  const todas = opcoes.map((x) => (typeof x === "string" ? { texto: x } : x));
  const d = simples(o?.texto || "");
  if (!d) return null;
  const primeira = sugerir(d, todas)[0];
  return todas.find((x) => simples(x.texto) === d) || (primeira && todas.find((x) => x.texto === primeira.texto)) || null;
}

const CHAVE = (campo) => `rc.buscas.${campo}`;

export function recentes(campo) {
  try {
    const l = JSON.parse(localStorage.getItem(CHAVE(campo)) || "[]");
    return Array.isArray(l) ? l.filter((x) => typeof x === "string") : [];
  } catch {
    return [];
  }
}

export function lembrar(campo, valor, max = 8) {
  const v = (valor || "").trim();
  if (!campo || v.length < 2) return;
  const l = [v, ...recentes(campo).filter((x) => simples(x) !== simples(v))].slice(0, max);
  try {
    localStorage.setItem(CHAVE(campo), JSON.stringify(l));
  } catch {  }
}
