// Unit tests for plugin-sync.mjs. Run: node scripts/test_plugin_sync.mjs <plugin-dir>
// Uses a temporary directory; never touches a real profile or APK.
import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { existsSync } from "node:fs";
import { cp, mkdtemp, readFile, rm, writeFile, readdir, mkdir, rename } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { syncProfilePlugin } from "./plugin-sync.mjs";

const pluginName = "dsh-infinite-gen-n";
const srcPlugin = process.argv[2];
if (!srcPlugin) { console.error("usage: node test_plugin_sync.mjs <plugin-dir>"); process.exit(2); }
const work = await mkdtemp(join(tmpdir(), "dsh-ap-sync-test-"));
const sha = async (p) => createHash("sha256").update(await readFile(p)).digest("hex");
let passed = 0;
const pass = (name) => { passed += 1; console.log("PASS", name); };

try {
  // ---- anchor v1
  const anchor = join(work, "anchor");
  await cp(srcPlugin, anchor, { recursive: true });
  const profile = join(work, "profile");
  const target = join(profile, "node_modules", pluginName);
  const anchorPkg = JSON.parse(await readFile(join(anchor, "package.json"), "utf8"));
  const originalVersion = anchorPkg.version;

  // 1) fresh install
  let r = await syncProfilePlugin({ anchor, profileDir: profile, pluginName });
  assert.equal(r.action, "created");
  assert.equal(await sha(join(target, "index.js")), await sha(join(anchor, "index.js")));
  assert.equal(existsSync(join(target, "MANIFEST-SHA256.txt")), true);
  pass("fresh install copies verified anchor");

  // 2) idempotent
  r = await syncProfilePlugin({ anchor, profileDir: profile, pluginName });
  assert.equal(r.action, "unchanged");
  pass("second run is a no-op");

  // 3) same version, user edits a file -> untouched
  const userFile = join(target, "armor-rules.js");
  const userContent = (await readFile(userFile, "utf8")) + "\n// user tweak\n";
  await writeFile(userFile, userContent);
  const hashBefore = await sha(userFile);
  r = await syncProfilePlugin({ anchor, profileDir: profile, pluginName });
  assert.equal(r.action, "unchanged");
  assert.deepEqual(r.preserved, ["armor-rules.js"]);
  assert.equal(await sha(userFile), hashBefore);
  pass("user-modified file preserved on same version");

  // 4) corrupted/missing file repaired, user file kept
  await rm(join(target, "cot-guard.js"));
  r = await syncProfilePlugin({ anchor, profileDir: profile, pluginName });
  assert.equal(r.action, "repaired");
  assert.equal(await sha(join(target, "cot-guard.js")), await sha(join(anchor, "cot-guard.js")));
  assert.equal(await readFile(userFile, "utf8"), userContent);
  pass("missing tool file restored; user file preserved");

  // 5) anchor upgrade: bump version, change a file, add a file, remove one
  anchorPkg.version = "9.9.9-test";
  await writeFile(join(anchor, "package.json"), JSON.stringify(anchorPkg, null, 2) + "\n");
  const marker = "\n// upgraded-by-test\n";
  await writeFile(join(anchor, "index.js"), (await readFile(join(anchor, "index.js"), "utf8")) + marker);
  const newFile = join(anchor, "new-upgrade-file.js");
  await writeFile(newFile, "export const v = 1;\n");
  // rebuild anchor manifest for old files + new file (sha + size)
  const lines = ["# test manifest", "# format: <sha256>  <size-bytes>  <relative-path>"];
  async function addTree(dir, rel = "") {
    const items = (await readdir(dir, { withFileTypes: true })).sort((a, b) => a.name.localeCompare(b.name));
    for (const ent of items) {
      const abs = join(dir, ent.name);
      const rp = rel ? `${rel}/${ent.name}` : ent.name;
      if (ent.isDirectory()) await addTree(abs, rp);
      else if (ent.isFile() && rp !== "MANIFEST-SHA256.txt") {
        const data = await readFile(abs);
        lines.push(`${createHash("sha256").update(data).digest("hex")}  ${data.length}  ${rp}`);
      }
    }
  }
  await addTree(anchor);
  await writeFile(join(anchor, "MANIFEST-SHA256.txt"), lines.join("\n") + "\n");
  r = await syncProfilePlugin({ anchor, profileDir: profile, pluginName });
  assert.equal(r.action, "upgraded");
  assert.equal(r.version, "9.9.9-test");
  assert.equal(r.fromVersion, originalVersion);
  assert.deepEqual(r.preserved, ["armor-rules.js"]);
  assert.equal(await readFile(userFile, "utf8"), userContent, "user file survives upgrade");
  assert.match(await readFile(join(target, "index.js"), "utf8"), /upgraded-by-test/);
  assert.equal(existsSync(join(target, "new-upgrade-file.js")), true);
  assert.equal(await sha(join(target, "package.json")), await sha(join(anchor, "package.json")));
  pass("anchor upgrade updates tool files, adds new file, keeps user-modified file");

  // 6) crash recovery: simulate crash after target -> backup rename
  const modules = join(profile, "node_modules");
  const bak = join(modules, `.${pluginName}.bak-crash-test`);
  const stage = join(modules, `.${pluginName}.stage-crash-test`);
  await rename(target, bak);
  await cp(bak, stage, { recursive: true });
  r = await syncProfilePlugin({ anchor, profileDir: profile, pluginName });
  assert.equal(r.action, "unchanged");
  assert.equal(existsSync(target), true);
  assert.equal(existsSync(bak), false);
  assert.equal(existsSync(stage), false);
  assert.equal(await readFile(userFile, "utf8"), userContent);
  pass("crash leftovers recovered; stale stage and backup cleaned");

  // 7) invalid anchor must not touch live profile
  await writeFile(join(anchor, "index.js"), "tampered");
  const before = await sha(join(target, "index.js"));
  r = await syncProfilePlugin({ anchor, profileDir: profile, pluginName });
  assert.equal(r.action, "skipped-anchor-invalid");
  assert.equal(await sha(join(target, "index.js")), before);
  pass("tampered anchor rejected without touching profile");

  console.log(`ALL PASS (${passed})`);
} finally {
  await rm(work, { recursive: true, force: true }).catch(() => {});
}
