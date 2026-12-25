import { asas } from "./pneus.js";

export const K = 1.35;

const VB = { kart: "-14 -52 230 432", caminhao: "-14 -50 230 508", formula: "-8 -76 218 562", prototipo: "-12 -66 226 558", turismo: "-4 -34 210 442" };

export function medidas(tipo) {
  const kart = tipo === "kart", formula = tipo === "formula", prototipo = tipo === "prototipo";

  const ALTURA = kart ? 60 : formula ? 72 : 86, DY = (86 - ALTURA) / 2;

  const RAIO = kart ? 13 : formula ? 8 : 11;

  const largo = (i) => (formula ? (i < 2 ? 31 : 40) : kart ? 34 : prototipo ? 41 : 46);

  const LADO = prototipo ? 5 : 0, ATRAS = { formula: 84, prototipo: 74, caminhao: 64, kart: -14 }[tipo] || 0;
  const POS = [30 + DY, 240 + ATRAS + DY].flatMap((y, k) => [[LADO, y], [202 - LADO - largo(k * 2), y]]);
  return { VB: VB[tipo] || VB.turismo, ALTURA, DY, RAIO, LADO, ATRAS, largo, POS };
}

export function tipoDoCarro(classe, carro) {
  const c = classe || "";
  if (/kart/i.test(c)) return "kart";
  if (/truck|caminh/i.test(`${c} ${carro || ""}`)) return "caminhao";
  if (/^(f-|f\d|formula|indy)/i.test(c)) return "formula";
  return asas(classe, carro).prototipo ? "prototipo" : "turismo";
}

export const corDano = (v, critica) => (v < 1 ? "#2fb457" : v < 10 ? "#e8c61a" : v < 40 ? "#f08a24" : critica);

export const PRATA = ["#d9dee5", "#bcc3cc", "#8d96a2", "#5d6570", "#3a414a", "#f3f4f6"];

export const BASE = { axis: "#34383f", muted: "#898781", surface: "#121418", critical: "#d03b3b" };

export function tinta(cor, opaco, traco, P = PRATA) {
  if (!cor || cor === "none" || cor === "transparent") return cor;
  if (cor.startsWith("url(")) return cor.includes("luz") ? P[1] : cor.includes("parede") ? P[3] : cor;
  const h = cor.replace("#", ""), [r, g, b] = (h.length === 3 ? [...h].map((x) => x + x) : h.match(/../g)).map((x) => parseInt(x, 16));
  const L = (r + g + b) / 3;
  if (b > 200 && r < 150) return "#10161d";
  if (r > 150 && g < 100) return "#7a1318";
  if (traco) return L > 100 ? P[5] : P[4];
  if (L < 20) return "#0c0e12";
  if (L < 32) return P[3];
  if (opaco > 0.9 && L > 60) return L > 110 ? "#e9ecef" : P[1];
  return opaco > 0.5 ? P[2] : opaco > 0.3 ? P[1] : P[0];
}

export function pintar(raiz) {
  const passa = (el, pai) => {
    const ler = (n) => el.getAttribute(n) ?? pai[n];
    const eu = { fill: ler("fill"), stroke: ler("stroke"), "fill-opacity": ler("fill-opacity") };
    el.removeAttribute("opacity");
    if (el.tagName === "defs") return;
    [...el.children].forEach((x) => passa(x, eu));
    if (el.children.length) return;
    if (eu.fill && eu.fill !== "none") {
      el.setAttribute("fill", tinta(eu.fill, Number(eu["fill-opacity"] ?? 1), false));
      el.setAttribute("fill-opacity", "1");
    }
    if (eu.stroke && eu.stroke !== "none") {
      el.setAttribute("stroke", tinta(eu.stroke, 1, true));
      el.setAttribute("stroke-opacity", "0.75");
    }
  };
  [...raiz.children].forEach((x) => passa(x, { fill: "#000000", stroke: "none", "fill-opacity": "1" }));
}
