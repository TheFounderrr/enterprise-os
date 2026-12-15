// Offline review only. No Next route, public asset or listening socket.
import { execFileSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const root = fileURLToPath(new URL("../", import.meta.url));
const load = createRequire(import.meta.url);
// Use the compiler already shipped with the pinned Next.js version. Review only.
const webpack = load("next/dist/compiled/webpack/webpack");
webpack.init();
const cache = fileURLToPath(new URL("../.next/cache/eos-review/", import.meta.url));
execFileSync(process.execPath, [
  load.resolve("typescript/bin/tsc"), "review/preview.tsx",
  "--outDir", cache, "--module", "esnext", "--moduleResolution", "bundler",
  "--target", "es2020", "--jsx", "react-jsx", "--skipLibCheck", "--strict",
], { cwd: root, stdio: "inherit" });

await new Promise((resolve, reject) => {
  webpack.webpack({
    context: cache,
    mode: "production",
    module: { rules: [{ include: cache, type: "javascript/auto" }] },
    entry: "./review/preview.js",
    output: { path: cache, filename: "catalog.js" },
    devtool: false,
    optimization: { minimize: false },
  }, (error, stats) => {
    if (error) return reject(error);
    if (stats.hasErrors()) return reject(new Error(stats.toString({ all: false, errors: true })));
    resolve();
  });
});
const script = readFileSync(cache + "catalog.js", "base64");
const read = (path, encoding = "utf8") => readFileSync(new URL(path, import.meta.url), encoding);
const marks = ["../public/register.svg", "./marks/02-fold.svg", "./marks/03-steps.svg"].map((path, i) =>
  `<article><strong>0${i+1}　${["Register · утверждён", "Сгиб", "Ступени"][i]}</strong>
    ${read(path)}
    <div>${[16,24,32].map(size => `<img alt="" width="${size}" height="${size}" src="data:image/svg+xml;base64,${read(path,"base64")}"/>`).join("")}</div>
  </article>`).join("");
const html = `<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Enterprise OS · Библиотека компонентов</title>
<style>
@font-face {font-family:Geist;src:url(data:font/woff2;base64,${read("../app/foundation/Geist-Variable.woff2","base64")});font-weight:100 900}
${read("../app/foundation/tokens.css")}
${read("../app/foundation/components.css")}
${read("../components/library/shared.css")}
${read("../components/library/controls.css")}
${read("review.css")}
.review-mark {background:center/contain no-repeat url(data:image/svg+xml;base64,${read("../public/register.svg","base64")})}
</style></head><body>
<div id="preview"></div>
<section id="marks"><p class="kicker">02 / 03　 МОНОГРАММА</p><h2>Register и два архивных варианта</h2>
<div class="marks">${marks}</div></section>
<details><summary>03 / 03　 Лицензия Geist Sans</summary><pre>${read("../public/Geist-LICENSE.txt").replaceAll("&","&amp;").replaceAll("<","&lt;")}</pre></details>
<script src="data:text/javascript;base64,${script}"></script></body></html>`;
mkdirSync(new URL("../.local/", import.meta.url), {recursive: true});
writeFileSync(new URL("../.local/foundation.html", import.meta.url), html);
console.log("Open frontend/.local/foundation.html locally");
