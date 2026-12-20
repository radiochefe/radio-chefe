// Copia site/ para publico_site/ sem comentários (JS pelo oxc, CSS pelo lightningcss, HTML por regex).
const fs = require("fs"), path = require("path");
const { minifySync } = require("rolldown/utils");
const { transform } = require("lightningcss");
const [src, dst] = process.argv.slice(2);
const copiar = (de, para) => {
  for (const n of fs.readdirSync(de)) {
    const a = path.join(de, n), b = path.join(para, n);
    if (fs.statSync(a).isDirectory()) { fs.mkdirSync(b, { recursive: true }); copiar(a, b); continue; }
    if (n.endsWith(".js")) {
      const r = minifySync(n, fs.readFileSync(a, "utf8"), { compress: false, mangle: false, codegen: { removeWhitespace: false } });
      if (r.errors && r.errors.length) throw new Error(JSON.stringify(r.errors));
      fs.writeFileSync(b, r.code);
    } else if (n.endsWith(".css")) {
      fs.writeFileSync(b, transform({ filename: n, code: fs.readFileSync(a), minify: false }).code);
    } else if (n.endsWith(".html")) {
      fs.writeFileSync(b, fs.readFileSync(a, "utf8").replace(/<!--[\s\S]*?-->\n?/g, ""));
    } else fs.copyFileSync(a, b);
  }
};
copiar(src, dst);
