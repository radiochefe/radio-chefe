

import { createHash } from "node:crypto";

export const digital = (codigo) => `'sha256-${createHash("sha256").update(codigo.replace(/\r\n?/g, "\n"), "utf8").digest("base64")}'`;

export function porTrava(html) {
  const codigos = [...html.matchAll(/<script\b[^>]*>([\s\S]*?)<\/script>/g)].map((m) => digital(m[1]));
  if (!codigos.length) throw new Error("trava: a página não tem código dentro");
  const regra = [
    "default-src 'none'",
    `script-src ${codigos.join(" ")} 'unsafe-eval'`,
    "style-src 'unsafe-inline'",
    "img-src data: blob:",
    "media-src file:",
    "font-src data:",
    "connect-src 'none'", "base-uri 'none'", "form-action 'none'",
  ].join("; ");
  const alvo = /<meta charset="UTF-8"\s*\/?>/i;
  if (!alvo.test(html)) throw new Error("trava: não achei o <meta charset>");
  return html.replace(alvo, (m) => `${m}\n    <meta http-equiv="Content-Security-Policy" content="${regra}" />`);
}

export const trava = () => ({
  name: "trava-de-seguranca", apply: "build", enforce: "post",
  generateBundle: { order: "post", handler(_, arquivos) {
    for (const a of Object.values(arquivos)) if (a.fileName.endsWith(".html")) a.source = porTrava(String(a.source));
  } },
});
