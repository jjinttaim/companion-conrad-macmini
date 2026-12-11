// 맥 앱의 글자표(pi/companion/appgate/static/i18n.js)를 iOS 앱이 읽는 JSON 으로 옮깁니다.
// iOS 에만 있는 낱말은 ios_strings.json 에 두고 여기서 합칩니다 (같은 열쇠가 있으면 iOS 쪽이 이김).
//   node ios/tools/make_strings.mjs
import fs from "node:fs";
import path from "node:path";
import vm from "node:vm";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const src = path.join(here, "..", "..", "pi", "companion", "appgate", "static", "i18n.js");
const extra = JSON.parse(fs.readFileSync(path.join(here, "ios_strings.json"), "utf8"));
const out = path.join(here, "..", "CompAnIon", "Resources", "Data", "strings.json");

const sandbox = { window: {} };
vm.runInNewContext(fs.readFileSync(src, "utf8"), sandbox);
const { en, ko } = sandbox.window.I18N;
const merged = { en: { ...en, ...extra.en }, ko: { ...ko, ...extra.ko } };
for (const k of Object.keys(merged.en)) {
  if (!(k in merged.ko)) throw new Error(`missing Korean for ${k}`);
}
for (const k of Object.keys(merged.ko)) {
  if (!(k in merged.en)) throw new Error(`missing English for ${k}`);
}
fs.writeFileSync(out, JSON.stringify(merged, null, 1) + "\n");
console.log(`strings.json: ${Object.keys(merged.en).length} keys`);
