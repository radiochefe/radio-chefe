

import pt from "./i18n/pt-BR.js";
import en from "./i18n/en.js";

export const DICIONARIOS = { "pt-BR": pt, en };
export const IDIOMAS = ["pt-BR", "en"];

export const lingua = $state({ atual: "pt-BR" });

export function definirIdioma(l) {
  lingua.atual = DICIONARIOS[l] ? l : "pt-BR";
  if (typeof document !== "undefined") {
    document.documentElement.lang = lingua.atual === "en" ? "en" : "pt-BR";
    document.title = t("app.titulo");
  }
}

export function t(chave, vars) {
  const d = DICIONARIOS[lingua.atual] || pt;
  let s = d[chave] ?? pt[chave];
  if (s == null) return chave;
  if (vars) s = s.replace(/\{(\w+)\}/g, (m, k) => (vars[k] ?? m));
  return s;
}
