import { stripTypeScriptTypes } from "node:module";
import { readFileSync,writeFileSync } from "node:fs";
import { join } from "node:path";
const [src,out]=process.argv.slice(2);
for(const name of ["quote","publicMarketSocket"]){
  const js=stripTypeScriptTypes(readFileSync(join(src,name+".ts"),"utf8"));
  writeFileSync(join(out,name+".js"),js.replace('from "./quote"','from "./quote.js"'));
}
