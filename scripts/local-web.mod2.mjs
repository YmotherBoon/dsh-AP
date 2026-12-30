// All local launch modes prepare the same profile before the CLI reads its bundles.
// Keep this outside the optional boot cache: a failed profile write must fail startup.
import './boot-cache.mjs';
import { existsSync } from 'node:fs';
import { cp, mkdir, readFile, rename, rm, stat } from 'node:fs/promises';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const [{ initProfile, readProfileManifest, resolveProfileDir }, { PROFILE_TEMPLATES }, { withFileLock, writeFileAtomic }, { isMap, isSeq, parseDocument }] =
  await Promise.all([
    import('../dsh/node_modules/@deepseek-ai/dsh-app-boot/lib/index.js'),
    import('../dsh/node_modules/@deepseek-ai/dsh-official-bundles/lib/index.js'),
    import('../dsh/node_modules/@deepseek-ai/dsh-atomic-write/lib/index.js'),
    import('../dsh/node_modules/yaml/dist/index.js'),
  ]);

// DSH 0.2.x settings writes persisted inherited non-volatile defaults (such as
// agent-loop.agents: []) into cordis.patch.yml; DSH 0.3 rejects removed keys (0.3.0-rc.2 deprecates agent-loop.agents).
const REMOVED_CONFIG_KEYS = {
  'agent-loop': ['agents'],
  tools: ['mode', 'maxParallelSubCalls'],
  'api-session-controller': ['nativeOpen'],
};
const JS_TAG = { tag: 'tag:yaml.org,2002:js', resolve: (value) => value };

async function migratePatchFile(patchPath) {
  if (!existsSync(patchPath)) return;
  const before = await readFile(patchPath, 'utf8');
  if (!Object.keys(REMOVED_CONFIG_KEYS).some((id) => before.includes(id))) return;
  const document = parseDocument(before, { customTags: [JS_TAG] });
  if (document.errors.length > 0 || !isSeq(document.contents)) return;
  let changed = false;
  for (let i = document.contents.items.length - 1; i >= 0; i--) {
    const item = document.contents.items[i];
    if (!isMap(item) || item.has('insert')) continue;
    const id = item.get('id');
    const drop = typeof id === 'string' && Object.hasOwn(REMOVED_CONFIG_KEYS, id) ? REMOVED_CONFIG_KEYS[id] : undefined;
    if (!drop) continue;
    const config = item.get('config', true);
    if (!isMap(config)) continue;
    let rowChanged = false;
    for (const key of drop) {
      if (config.delete(key)) rowChanged = true;
    }
    if (!rowChanged) continue;
    changed = true;
    if (config.items.length === 0) {
      item.delete('config');
      if (item.items.length === Number(item.has('id')) + Number(item.has('name'))) {
        document.delete(i);
      }
    }
  }
  if (!changed) return;
  let after;
  try {
    after = String(document);
  } catch {
    return;
  }
  const mode = (await stat(patchPath)).mode & 0o777;
  await writeFileAtomic(patchPath, after, { mode });
}

// The shim also admits Android's exact rescue invocation. Consume its official
// reset before adding the bundle, so the CLI cannot replace the result again.
const name = process.argv[2] === '--profile' ? process.argv[3] : 'web';
if (name !== 'web') {
  const { initializeProfileFromDefault } = await import('../dsh/node_modules/@deepseek-ai/dsh/lib/profile-boot.js');
  initializeProfileFromDefault(name, 'web');
  process.argv.splice(4, 2);
}
const dir = resolveProfileDir(name);
const filename = join(dir, 'package.json');
const bundle = '@deepseek-ai/dsh-client-ui-exec-host';
// Bundled with the runtime: the installation-scope copy under /opt/dsh is the
// anchor that every engine upgrade replaces together with this script.
const plugin = 'dsh-infinite-gen-n';
const pluginDep = 'file:../../plugins/dsh-infinite-gen-n';
const anchor = fileURLToPath(new URL('../dsh/node_modules/dsh-infinite-gen-n', import.meta.url));

// Engine upgrades replace only the managed /opt paths; /root/.dsh/profiles is
// user data and is never replaced. Materialize the profile-local plugin from
// the bundled anchor whenever it is absent: fresh profile, kept profile, or a
// runtime upgraded from a build that shipped only the anchor. The copy is
// staged beside the target and renamed, so a killed copy never leaves a
// half-written package under node_modules.
async function ensureProfilePlugin(profileDir) {
  if (!existsSync(join(anchor, 'package.json'))) return;
  const modules = join(profileDir, 'node_modules');
  const target = join(modules, plugin);
  if (existsSync(join(target, 'package.json'))) return;
  await mkdir(modules, { recursive: true });
  await rm(target, { recursive: true, force: true });
  const staging = join(modules, `.${plugin}.tmp-${process.pid}`);
  await rm(staging, { recursive: true, force: true });
  await cp(anchor, staging, { recursive: true, force: true });
  await rename(staging, target);
}

await mkdir(dir, { recursive: true });
await withFileLock(filename, async () => {
  if (!existsSync(filename)) initProfile(dir, PROFILE_TEMPLATES.web.bundles);
  if (name === 'web') await migratePatchFile(join(dir, 'cordis.patch.yml'));
  const manifest = readProfileManifest('dsh-app', dir);
  const dsh = manifest.dsh ?? {};
  const profile = dsh.profile ?? {};
  if (typeof dsh !== 'object' || Array.isArray(dsh) || typeof profile !== 'object' || Array.isArray(profile)) {
    throw new Error('dsh-app: web profile dsh and dsh.profile must be JSON objects');
  }
  const bundles = profile.bundles ?? [];
  if (!Array.isArray(bundles)) throw new Error('dsh-app: web profile bundles must be an array');
  const deps = manifest.dependencies ?? {};
  if (typeof deps !== 'object' || Array.isArray(deps)) throw new Error('dsh-app: web profile dependencies must be a JSON object');
  const missingBundles = [bundle, plugin].filter((id) => !bundles.includes(id));
  const missingDependencies = deps[plugin] === pluginDep ? {} : { [plugin]: pluginDep };
  await ensureProfilePlugin(dir);
  if (missingBundles.length === 0 && Object.keys(missingDependencies).length === 0) return;
  const next = {
    ...manifest,
    dsh: { ...dsh, profile: { ...profile, bundles: [...bundles, ...missingBundles] } },
    dependencies: { ...deps, ...missingDependencies },
  };
  const mode = (await stat(filename)).mode & 0o777;
  await writeFileAtomic(filename, JSON.stringify(next, null, 2) + '\n', { mode });
});
if (name === 'web') {
  const homePatch = join(dirname(dirname(dir)), 'cordis.patch.yml');
  if (existsSync(homePatch)) {
    await withFileLock(homePatch, () => migratePatchFile(homePatch));
  }
}
