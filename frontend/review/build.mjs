// Offline review only. No Next route, public asset or listening socket.
import { execFileSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const root = fileURLToPath(new URL("../", import.meta.url));
const load = createRequire(import.meta.url);
execFileSync(process.execPath, [
  load.resolve("typescript/bin/tsc"), "review/showcase.tsx",
  "--outDir", ".local", "--module", "commonjs", "--target", "es2020",
  "--jsx", "react-jsx", "--skipLibCheck", "--strict",
], { cwd: root, stdio: "inherit" });

const { catalog } = load("../.local/review/showcase.js");
const read = (path, encoding = "utf8") => readFileSync(new URL(path, import.meta.url), encoding);
const marks = ["../public/register.svg", "./marks/02-fold.svg", "./marks/03-steps.svg"].map((path, i) =>
  `<article><strong>0${i+1}　${["Register · утверждён", "Сгиб", "Ступени"][i]}</strong>
    ${read(path)}
    <div>${[16,24,32].map(size => `<img alt="" width="${size}" height="${size}" src="data:image/svg+xml;base64,${read(path,"base64")}"/>`).join("")}</div>
  </article>`).join("");
const html = `<!DOCTYPE html><html lang="ru"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Enterprise OS · Visual Foundation</title>
<style>
@font-face {font-family:Geist;src:url(data:font/woff2;base64,${read("../app/foundation/Geist-Variable.woff2","base64")});font-weight:100 900}
${read("../app/foundation/tokens.css")}
${read("../app/foundation/components.css")}
${read("review.css")}
</style></head><body>
${catalog}
<section id="marks"><p class="kicker">02 / 03　 МОНОГРАММА</p><h2>Register и два архивных варианта</h2>
<div class="marks">${marks}</div></section>
<details><summary>03 / 03　 Лицензия Geist Sans</summary><pre>${read("../public/Geist-LICENSE.txt").replaceAll("&","&amp;").replaceAll("<","&lt;")}</pre></details>
<script>
function paint(theme) {
  document.documentElement.dataset.theme = theme;
  for (const chip of document.querySelectorAll(".colors i")) {
    const rgb = getComputedStyle(chip).backgroundColor.match(/\\d+/g);
    chip.parentNode.querySelector("small").textContent = "#" + rgb.map(c => (+c).toString(16).padStart(2,"0")).join("").toUpperCase();
  }
}
paint(location.hash === "#light" ? "light" : "dark");
document.getElementById("switch").onclick = () => paint(document.documentElement.dataset.theme === "light" ? "dark" : "light");
</script></body></html>`;
writeFileSync(new URL("../.local/foundation.html", import.meta.url), html);
console.log("Open frontend/.local/foundation.html locally");
