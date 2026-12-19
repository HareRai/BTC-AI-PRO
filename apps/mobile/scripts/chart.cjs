// Build an offline, immutable WebView document during npm ci.
const fs = require("node:fs");
const read = (path) => fs.readFileSync(path, "utf8");
const lib = "node_modules/lightweight-charts/";
const html = read("scripts/chart.html").replace("/*LIB*/", () =>
  read(lib + "dist/lightweight-charts.standalone.production.js"),
);
fs.writeFileSync(
  "src/chartBundle.ts",
  "export const html=" +
    JSON.stringify(html) +
    ";\nexport const license=" +
    JSON.stringify(read(lib + "LICENSE")) +
    ";\n",
);
