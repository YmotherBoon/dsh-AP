// Atomic, integrity-aware synchronisation of the bundled dsh-infinite-gen-n
// plugin from the engine anchor (/opt/dsh/node_modules/dsh-infinite-gen-n)
// into the user's web profile (/root/.dsh/profiles/web/node_modules/...).
//
// Rules:
//  - The anchor (shipped inside the engine image) is verified against its own
//    MANIFEST-SHA256.txt before it is allowed to touch a profile.
//  - A profile copy is updated when it is missing, older/newer than the anchor,
//    has missing/corrupted tool files, or has a stale manifest.
//  - Files customised by the user (their hash differs from the profile copy's
//    own manifest baseline) are copied into the new tree and never overwritten.
//  - package.json and MANIFEST-SHA256.txt are tool-owned and always come from
//    the anchor.
//  - The new tree is built in a sibling staging directory and swapped in by
//    rename; the old tree is kept as a backup until the swap succeeds.
//  - Leftovers from a killed process are recovered on the next start.
import { createHash, randomBytes } from "node:crypto";
import { existsSync } from "node:fs";
import { cp, mkdir, readFile, readdir, rename, rm, stat } from "node:fs/promises";
import { dirname, join } from "node:path";

const MANIFEST = "MANIFEST-SHA256.txt";
const TOOL_FILES = new Set(["package.json", MANIFEST]);
const REQUIRED = ["package.json", "index.js", "MANIFEST-SHA256.txt"];

export async function sha256File(path) {
  const buf = await readFile(path);
  return createHash("sha256").update(buf).digest("hex");
}

async function walkFiles(root) {
  const files = new Map();
  async function visit(dir, rel) {
    const entries = await readdir(dir, { withFileTypes: true });
    entries.sort((a, b) => a.name.localeCompare(b.name));
    for (const ent of entries) {
      const abs = join(dir, ent.name);
      const r = rel ? `${rel}/${ent.name}` : ent.name;
      if (ent.isSymbolicLink()) continue;
      if (ent.isDirectory()) await visit(abs, r);
      else if (ent.isFile()) files.set(r, { abs, size: (await stat(abs)).size });
    }
  }
  await visit(root, "");
  return files;
}

async function readManifest(dir) {
  let text;
  try {
    text = await readFile(join(dir, MANIFEST), "utf8");
  } catch {
    return null;
  }
  const files = new Map();
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim() || line.startsWith("#")) continue;
    const m = /^([0-9a-fA-F]{64})\s+(\d+)\s+(.+)$/.exec(line);
    if (!m) return null;
    const rel = m[3].replace(/\\/g, "/").replace(/^\.\//, "");
    files.set(rel, { sha: m[1].toLowerCase(), size: Number(m[2]) });
  }
  return files.size > 0 ? files : null;
}

async function readPackage(dir) {
  try {
    const pkg = JSON.parse(await readFile(join(dir, "package.json"), "utf8"));
    if (!pkg || typeof pkg !== "object" || typeof pkg.name !== "string" || typeof pkg.version !== "string") return null;
    return pkg;
  } catch {
    return null;
  }
}

/** Validate the anchor against its shipped manifest. Missing dev-only files
 * listed by the upstream manifest are tolerated (the installed tarball omits
 * dev tooling); every file actually present must be listed and hash-clean. */
async function inspectAnchor(anchor, pluginName) {
  const pkg = await readPackage(anchor);
  if (!pkg || pkg.name !== pluginName || !pkg.version) return { ok: false, reason: "anchor package.json missing or invalid" };
  const manifest = await readManifest(anchor);
  if (!manifest) return { ok: false, reason: "anchor MANIFEST-SHA256.txt missing or invalid" };
  const files = await walkFiles(anchor);
  for (const req of REQUIRED) {
    if (req === MANIFEST) {
      if (!existsSync(join(anchor, MANIFEST))) return { ok: false, reason: "anchor missing " + req };
    } else if (!files.has(req) || !manifest.has(req)) {
      return { ok: false, reason: "anchor missing " + req };
    }
  }
  for (const [rel, info] of files) {
    if (rel === MANIFEST) continue;
    const base = manifest.get(rel);
    if (!base) return { ok: false, reason: "anchor file not listed in manifest: " + rel };
    if (base.size !== info.size) return { ok: false, reason: "anchor size mismatch: " + rel };
    if ((await sha256File(info.abs)) !== base.sha) return { ok: false, reason: "anchor sha256 mismatch: " + rel };
  }
  return { ok: true, version: pkg.version, manifest, files, manifestSha: await sha256File(join(anchor, MANIFEST)) };
}

function stagePrefix(pluginName) { return `.${pluginName}.stage-`; }
function backupPrefix(pluginName) { return `.${pluginName}.bak-`; }

/** Clean stale staging dirs; restore the newest backup when the live target is
 * gone (crash between the two renames); drop stale backups when target is live. */
async function recover(modules, target, pluginName) {
  let names;
  try { names = await readdir(modules); } catch { return; }
  const stages = names.filter((n) => n.startsWith(stagePrefix(pluginName))).sort();
  const backups = names.filter((n) => n.startsWith(backupPrefix(pluginName))).sort();
  for (const s of stages) await rm(join(modules, s), { recursive: true, force: true }).catch(() => {});
  if (!existsSync(target) && backups.length > 0) {
    const latest = backups.pop();
    await rename(join(modules, latest), target).catch(() => {});
    for (const b of backups) await rm(join(modules, b), { recursive: true, force: true }).catch(() => {});
  } else if (existsSync(target)) {
    for (const b of backups) await rm(join(modules, b), { recursive: true, force: true }).catch(() => {});
  }
}

async function commitTree({ modules, target, pluginName, anchorFiles, preserve, sourceDir }) {
  const tag = `${process.pid}-${Date.now()}-${randomBytes(4).toString("hex")}`;
  const stage = join(modules, `${stagePrefix(pluginName)}${tag}`);
  const backup = join(modules, `${backupPrefix(pluginName)}${tag}`);
  const preserved = new Set(preserve);
  await mkdir(stage, { recursive: true });
  try {
    // 1) keep user-customised files from the existing tree
    if (preserved.size > 0) {
      if (!sourceDir) throw new Error("preserved files requested without an existing source tree");
      for (const rel of preserved) {
        const src = join(sourceDir, ...rel.split("/"));
        if (!existsSync(src)) continue;
        const dst = join(stage, ...rel.split("/"));
        await mkdir(dirname(dst), { recursive: true });
        await cp(src, dst, { force: true });
      }
    }
    // 2) overlay the anchor (never overwrite a preserved file)
    for (const [rel, info] of anchorFiles) {
      if (preserved.has(rel)) continue;
      const dst = join(stage, ...rel.split("/"));
      await mkdir(dirname(dst), { recursive: true });
      await cp(info.abs, dst, { force: true });
    }
    // 3) atomic swap with rollback
    const hadOld = existsSync(target);
    if (hadOld) await rename(target, backup);
    try {
      await rename(stage, target);
    } catch (err) {
      if (hadOld) await rename(backup, target).catch(() => {});
      throw err;
    }
    if (hadOld) await rm(backup, { recursive: true, force: true }).catch(() => {});
  } catch (err) {
    await rm(stage, { recursive: true, force: true }).catch(() => {});
    throw err;
  }
}

/**
 * Synchronise one profile-local plugin copy.
 * @param {{anchor:string, profileDir:string, pluginName?:string}} opts
 * @returns {Promise<{action:string, version?:string, fromVersion?:string, preserved:string[], reason?:string}>}
 */
export async function syncProfilePlugin({ anchor, profileDir, pluginName = "dsh-infinite-gen-n" }) {
  const anchorInfo = await inspectAnchor(anchor, pluginName);
  if (!anchorInfo.ok) return { action: "skipped-anchor-invalid", reason: anchorInfo.reason, preserved: [] };

  const modules = join(profileDir, "node_modules");
  const target = join(modules, pluginName);
  await mkdir(modules, { recursive: true });
  await recover(modules, target, pluginName);

  const commit = (opts) => commitTree({
    modules, target, pluginName, anchorFiles: anchorInfo.files, ...opts,
  });

  let targetFiles = null;
  let targetPkg = null;
  if (existsSync(target)) {
    targetPkg = await readPackage(target);
    try { targetFiles = await walkFiles(target); } catch { targetFiles = null; }
  }

  // Missing, or broken (no valid package.json): install fresh from anchor,
  // carrying over any user-added files that are not part of the anchor.
  if (!targetFiles || !targetPkg || targetPkg.name !== pluginName || typeof targetPkg.version !== "string") {
    const preserve = [];
    if (targetFiles) {
      for (const rel of targetFiles.keys()) {
        if (rel !== MANIFEST && !TOOL_FILES.has(rel) && !anchorInfo.manifest.has(rel)) preserve.push(rel);
      }
    }
    const hadBroken = existsSync(target);
    await commit({ preserve, sourceDir: hadBroken ? target : undefined });
    return { action: hadBroken ? "repaired" : "created", version: anchorInfo.version, preserved: preserve.sort() };
  }

  const targetManifest = await readManifest(target);
  const hashes = new Map();
  for (const [rel, info] of targetFiles) hashes.set(rel, await sha256File(info.abs));

  // Classify user customisations. Tool-owned files are never preserved.
  const preserved = new Set();
  const isUpgrade = targetPkg.version !== anchorInfo.version;
  for (const [rel, sha] of hashes) {
    if (rel === MANIFEST || TOOL_FILES.has(rel)) continue;
    if (isUpgrade) {
      if (targetManifest) {
        const old = targetManifest.get(rel);
        if (old) {
          if (old.sha !== sha || old.size !== targetFiles.get(rel).size) preserved.add(rel);
        } else {
          preserved.add(rel); // added by the user to the old package
        }
      } else if (!anchorInfo.manifest.has(rel)) {
        preserved.add(rel); // no baseline to compare: keep only files the anchor lacks
      }
    } else {
      const base = anchorInfo.manifest.get(rel);
      if (!base || base.sha !== sha || base.size !== targetFiles.get(rel).size) preserved.add(rel);
    }
  }

  // Decide whether the tree must be (re)built.
  let rebuild = isUpgrade;
  if (!rebuild) {
    if (hashes.get(MANIFEST) !== anchorInfo.manifestSha) rebuild = true;
    if (!rebuild) {
      for (const rel of anchorInfo.files.keys()) {
        if (rel === MANIFEST) continue;
        if (!hashes.has(rel) && !preserved.has(rel)) { rebuild = true; break; }
      }
    }
    if (!rebuild) {
      for (const [rel, sha] of hashes) {
        if (rel === MANIFEST || TOOL_FILES.has(rel) || preserved.has(rel)) continue;
        const base = anchorInfo.manifest.get(rel);
        if (base && (base.sha !== sha || base.size !== targetFiles.get(rel).size)) { rebuild = true; break; }
        if (!base && !anchorInfo.files.has(rel)) { rebuild = true; break; } // stale unmodified leftover
      }
    }
  }

  const preservedList = [...preserved].sort();
  if (!rebuild) return { action: "unchanged", version: anchorInfo.version, preserved: preservedList };

  await commit({ preserve: preservedList, sourceDir: target });
  return {
    action: isUpgrade ? "upgraded" : "repaired",
    fromVersion: targetPkg.version,
    version: anchorInfo.version,
    preserved: preservedList,
  };
}
