

import { simples } from "./calculos.js";

export const PAISES = {
  ar: ["Argentina", "Argentina"], at: ["Áustria", "Austria"], au: ["Austrália", "Australia"], be: ["Bélgica", "Belgium"],
  br: ["Brasil", "Brazil"], ca: ["Canadá", "Canada"], de: ["Alemanha", "Germany"], es: ["Espanha", "Spain"],
  fr: ["França", "France"], gb: ["Reino Unido", "United Kingdom", "Inglaterra", "England", "UK"], it: ["Itália", "Italy"],
  jp: ["Japão", "Japan"], mc: ["Mônaco", "Monaco"], pt: ["Portugal", "Portugal"], tr: ["Turquia", "Turkey"],
  us: ["Estados Unidos", "United States", "EUA", "USA"], za: ["África do Sul", "South Africa"],
};

const CIRCUITOS = {
  ar: ["buenosaires", "cordoba", "termasderiohondo"], at: ["spielberg"], au: ["adelaide", "bathurst"],
  be: ["francorchamps"],
  br: ["interlagos", "brasilia", "cascavel", "curitiba", "curvelo", "goiania", "guapore", "jacarepagua", "santacruz", "taruma", "velocitta",
       "velopark", "campogrande", "londrina", "granjaviana", "galeao"],
  ca: ["montreal", "mosport"], de: ["hockenheim", "nurburgring", "nordschleife"], es: ["barcelona", "jerez"],
  fr: ["sarthe", "lemans"], gb: ["brandshatch", "silverstone", "donington", "oultonpark", "snetterton", "cadwell"],
  it: ["monza", "imola"], jp: ["kansai", "suzuka"], mc: ["azurecircuit"], pt: ["cascais", "estoril"], tr: ["istanbul"],
  us: ["daytona", "indianapolis", "lagunaseca", "longbeach", "roadamerica", "roadatlanta", "sebring", "watkinsglen", "cleveland", "virginia"],
  za: ["kyalami"],
};

export function paisDaPista(p) {
  const s = simples(`${p?.pista_id || ""} ${p?.pista || ""}`).replace(/ /g, "");
  return Object.keys(CIRCUITOS).find((c) => CIRCUITOS[c].some((x) => s.includes(x))) ?? null;
}

export const nomePais = (c, ingles = false) => PAISES[c]?.[ingles ? 1 : 0] ?? "";

export function paisesDasPistas(pistas, ingles = false) {
  const n = {};
  for (const p of pistas || []) { const c = paisDaPista(p); if (c) n[c] = (n[c] || 0) + 1; }
  return Object.keys(n).map((c) => ({ codigo: c, nome: nomePais(c, ingles), n: n[c] })).sort((a, b) => a.nome.localeCompare(b.nome));
}

export function palavraDoPais(codigo, palavra) {
  return (PAISES[codigo] || []).some((nome) => simples(nome).split(" ")
    .some((w) => w === palavra || (palavra.length >= 4 && w.startsWith(palavra))));
}
