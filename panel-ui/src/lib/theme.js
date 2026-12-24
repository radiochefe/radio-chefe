

const CLARO = {
  surface: "#ffffff",
  text: "#0f172a",
  text2: "#475569",
  muted: "#64748b",
  grid: "#eef2f6",
  axis: "#cbd5e1",
  carro: { axis: "#475569", muted: "#1e293b", surface: "#ffffff", critical: "#ef4444", formula: "#64748b" },
  series: ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#d55181", "#0ca30c", "#7c6ee0", "#e05252"],
  duelo: ["#2a78d6", "#dc2626", "#d98a00", "#64748b"],
  good: "#10b981",
  warning: "#f59e0b",
  safetyCar: { cor: "#ffdc2e", forca: 0.36 },
  serious: "#ea7a45",
  critical: "#ef4444",
  freio: "#dc2626",

  seq: ["#cde2fb", "#9ec5f4", "#6da7ec", "#3987e5", "#256abf", "#184f95"],
  tipFundo: "#ffffff",
  tipBorda: "#e2e8f0",
};

const ESCURO = {
  surface: "#121418",
  text: "#f0efec",
  text2: "#c3c2b7",
  muted: "#898781",
  grid: "#24272c",
  axis: "#34383f",
  carro: { axis: "#34383f", muted: "#898781", surface: "#121418", critical: "#d03b3b" },
  series: ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#0ca30c", "#9085e9", "#e66767"],
  duelo: ["#3987e5", "#ef3b3b", "#e0a020", "#c3c2b7"],
  good: "#0ca30c",
  warning: "#fab219",
  safetyCar: { cor: "#ffe75c", forca: 0.34 },
  serious: "#ec835a",
  critical: "#d03b3b",
  freio: "#f04a4a",

  seq: ["#184f95", "#256abf", "#3987e5", "#6da7ec", "#9ec5f4", "#cde2fb"],
  tipFundo: "#232321",
  tipBorda: "rgba(255,255,255,0.1)",
};

export const C = { ...ESCURO };

export const VELOCIDADE = ["#d7263d", "#f0592e", "#f59e0b", "#e8c61a", "#8cc63f", "#1faa59"];

export function aplicarTema(tema) {
  const escuro = tema === "escuro";
  Object.assign(C, escuro ? ESCURO : CLARO);
  document.documentElement.dataset.theme = escuro ? "dark" : "light";
}

export const fonte = { fontFamily: '"Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif' };

export function eixoX(extra = {}) {
  return {
    axisLine: { lineStyle: { color: C.axis } },
    axisTick: { show: false },
    axisLabel: { color: C.muted, ...fonte },
    splitLine: { show: false },
    nameTextStyle: { color: C.muted, ...fonte },
    ...extra,
  };
}

export function eixoY(extra = {}) {
  return {
    axisLine: { show: false },
    axisTick: { show: false },
    axisLabel: { color: C.muted, ...fonte },
    splitLine: { lineStyle: { color: C.grid } },
    nameTextStyle: { color: C.muted, ...fonte },
    ...extra,
  };
}

export function tooltip(extra = {}) {
  return {
    backgroundColor: C.tipFundo,
    borderColor: C.tipBorda,
    textStyle: { color: C.text, ...fonte },
    extraCssText: "box-shadow: 0 4px 14px rgba(15,23,42,0.10); border-radius: 9px;",
    ...extra,
  };
}

export const legenda = (extra = {}) => ({ textStyle: { color: C.text2, ...fonte }, icon: "roundRect",
  itemWidth: 12, itemHeight: 4, top: 0, ...extra });

export const grade = (extra = {}) => ({ left: 52, right: 18, top: 30, bottom: 36, ...extra });
