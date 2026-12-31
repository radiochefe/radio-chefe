
import { lingua, t } from "./i18n.svelte.js";

const ingles = () => lingua.atual === "en";

export function tempo(s) {
  if (s == null || !isFinite(s) || s <= 0) return "—";
  const m = Math.floor(s / 60);
  const r = s - m * 60;
  return m > 0 ? `${m}:${r.toFixed(3).padStart(6, "0")}` : r.toFixed(3);
}

export function delta(s) {
  if (s == null || !isFinite(s)) return "";
  const sinal = s > 0 ? "+" : s < 0 ? "−" : "±";
  return `${sinal}${Math.abs(s).toFixed(3)}`;
}

export function data(iso) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (isNaN(d)) return iso;
  const dd = String(d.getDate()).padStart(2, "0");
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const ano = d.getFullYear() === new Date().getFullYear() ? "" : `/${d.getFullYear()}`;
  return ingles() ? `${mm}/${dd}${ano} ${relogio(d)}` : `${dd}/${mm}${ano} ${relogio(d)}`;
}

function relogio(d) {
  const h = d.getHours(), mi = String(d.getMinutes()).padStart(2, "0");
  if (!ingles()) return `${String(h).padStart(2, "0")}:${mi}`;
  return `${h % 12 || 12}:${mi} ${h < 12 ? "AM" : "PM"}`;
}

export function hora(iso) {
  const m = /T(\d{2}):(\d{2})/.exec(iso || "");
  if (!m) return "";
  const d = new Date(2000, 0, 1, Number(m[1]), Number(m[2]));
  return relogio(d);
}

export function dia(iso) {
  return data(iso).split(" ")[0];
}

const TIPOS = ["corrida", "classificacao", "treino", "dia_teste", "time_attack", "warmup", "desconhecida"];
export const tipo = (x) => (TIPOS.includes(x) ? t(`fmt.tipo.${x}`) : x || "—");

export const soTempo = (x) => x === "dia_teste" || x === "time_attack";

export const pos = (p) => (p ? `P${p}` : "—");

export function ordinal(n) {
  if (lingua.atual === "pt-BR") return `${n}º`;
  const d = n % 100 > 10 && n % 100 < 14 ? 0 : n % 10;
  return n + (["th", "st", "nd", "rd"][d] || "th");
}

export const casas = (v, n = 1) => numero(v, { minimumFractionDigits: n, maximumFractionDigits: n });

export function litros(l) {
  return l == null ? "—" : `${casas(l)} L`;
}

export function mes(ym) {
  const [y, m] = (ym || "").split("-");
  return m ? `${t("fmt.meses").split(",")[Number(m) - 1]}/${y.slice(2)}` : ym;
}

export const carroCurto = (c) => (c || "").split(" - ")[0];

export const numero = (x, opcoes) => (x == null ? "—" : Number(x).toLocaleString(ingles() ? "en-US" : "pt-BR", opcoes));

const PISTA_EN = [[/Histórica/g, "Historic"], [/Anel Externo/g, "Outer Ring"], [/\(sem chicane\)/g, "(no chicane)"]];
export function pista(nome) {

  let s = (nome || "").replace(/_/g, " ").replace(/^(.+) \1(?= |$)/, "$1");
  if (!ingles()) return s;
  for (const [de, para] of PISTA_EN) s = s.replace(de, para);
  return s.normalize("NFD").replace(/[\u0300-\u036f]/g, "");
}

export const nomeVoz = (v) => {
  const n = (v || "").replace(/^[a-z]{2}_[A-Z]{2}-/, "").replace(/-(medium|high|low)$/, "");
  return { northern_english_male: "northern", hfc_male: "HFC" }[n] || n;
};

export const sotaque = (v) => ({ en_US: "voz.americano", en_GB: "voz.britanico" }[(v || "").slice(0, 5)] || "");

export const pct = (a, b) => (b ? `${Math.round((100 * a) / b)}%` : "—");

export function duracao(s) {
  if (!(s > 0)) return "—";
  const t = Math.round(s), h = Math.floor(t / 3600), m = Math.floor((t % 3600) / 60);
  return h ? `${h} h ${String(m).padStart(2, "0")} min` : `${m} min ${String(t % 60).padStart(2, "0")} s`;
}
