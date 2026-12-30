// Run the JavaScript-side checks: usage:
//   node scripts/run_tests.mjs --plugin-dir <path-to-dsh-infinite-gen-n>
// (--plugin-dir defaults to DSHAP_PLUGIN_DIR / DSHAP_PLUGIN env or ../plugin).
import { spawnSync } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const repo = dirname(here);
let plugin = process.env.DSHAP_PLUGIN_DIR || process.env.DSHAP_PLUGIN || join(repo, "..", "plugin");
const args = process.argv.slice(2);
for (let i = 0; i < args.length; i++) if (args[i] === "--plugin-dir" && args[i + 1]) plugin = args[++i];
plugin = resolve(plugin);
const run = (label, cmd, argv) => {
  const r = spawnSync(cmd, argv, { stdio: "inherit" });
  if (r.status !== 0) { console.error("FAILED:", label); process.exit(r.status || 1); }
  console.log("OK:", label);
};
run("syntax: plugin-sync.mjs", process.execPath, ["--check", join(here, "plugin-sync.mjs")]);
run("syntax: local-web.mod3.mjs", process.execPath, ["--check", join(here, "local-web.mod3.mjs")]);
if (!existsSync(join(plugin, "package.json"))) {
  console.error("plugin dir not found:", plugin, "(pass --plugin-dir)");
  process.exit(2);
}
run("unit: plugin-sync", process.execPath, [join(here, "test_plugin_sync.mjs"), plugin]);
console.log("JS_TESTS_ALL_PASS");
