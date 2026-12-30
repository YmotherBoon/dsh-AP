# 构建与复现指南（BUILD）

本仓库只发布**修改脚本、补丁、文档与图标**，不分发官方 APK 或重新打包的二进制；
发布用的 APK 作为 GitHub Release 附件单独提供。本文说明如何从官方输入独立复现
`DSH AP` 的构建与校验。除 Release 附件外，所有脚本都仅依赖命令行参数 / 环境变量与
当前工作目录，不含任何开发者机器的绝对路径。

---

## 1. 依赖

| 工具 | 版本 | 用途 |
|---|---|---|
| Python | 3.10+（实测 3.12） | `build_rootfs.py`、`build_apk.py`、`rebrand_decode.py`、`verify_release.py` |
| Pillow（Python 包） | 10+（实测 12.3） | 生成启动图标位图（`pip install Pillow`） |
| Node.js | 20+（实测 24） | `local-web.mod3.mjs`、`plugin-sync.mjs` 语法检查与单元测试 |
| Java (JDK) | 17+ | 运行 `apktool.jar`、`apksigner.jar` |
| apktool | 2.11.1 | 反编译/回编 APK 的 Manifest 与资源（`--no-src` 保留 dex） |
| Android SDK build-tools | 34.x（实测 34.0.0） | `zipalign`、`apksigner` |
| Git / bash 或 PowerShell | 任意 | 按本文执行命令 |

不需要安装 Flutter / Android Studio / NDK：本改包不修改 Dart、Kotlin 或 smali 代码。

---

## 2. 需要的输入

在仓库之外创建一个工作目录（下文用 `$WORK` 表示，Windows 可用任意目录）：

| 输入 | 来源 | 说明 |
|---|---|---|
| 官方 APK | <https://github.com/ccch1mneyyy/dsh-Go/releases> 的 `dsh-go-2.3.3-arm64*.apk` | 实测 `v2.3.3` arm64（约 292 MB，SHA-256 记录在自己文档里） |
| 原始 `rootfs-arm64-v8a.tar` | 从官方 APK 的 `assets/runtime/rootfs-arm64-v8a.tar.xz` 解压得到 | 974,407,680 字节，39,863 个成员 |
| 原始 `manifest.json` | 官方 APK 的 `assets/runtime/manifest.json` | schema 1，`runtimeVersion=r17-...-f14c19342b3b` |
| 插件源码目录 | <https://github.com/Minglink/dsh-infinite-gen-n> v3.2.1（含 `package.json` 与 `MANIFEST-SHA256.txt`） | 128 个随包文件（127 个有清单哈希 + 清单自身）；脚本会逐文件核对大小与 SHA-256 |
| 签名密钥库 | 自己用 `keytool` 生成；**绝不提交到仓库** | 本项目的发布包使用 `CN=DSHGoMod`，证书 SHA-256 见 `verify_release.py` 默认值 |

解出原始 tar 与 manifest（Python 标准库即可）：

```bash
python - <<'PY'
import zipfile, lzma, shutil
apk = "dsh-go-2.3.3-arm64.apk"
with zipfile.ZipFile(apk) as z:
    open("manifest.orig.json", "wb").write(z.read("assets/runtime/manifest.json"))
    with z.open("assets/runtime/rootfs-arm64-v8a.tar.xz") as src, lzma.open("rootfs-arm64-v8a.tar.xz", "wb") as dst:
        shutil.copyfileobj(src, dst, 8 * 1024 * 1024)
with lzma.open("rootfs-arm64-v8a.tar.xz", "rb") as src, open("rootfs-arm64-v8a.tar", "wb") as dst:
    shutil.copyfileobj(src, dst, 8 * 1024 * 1024)
PY
```

生成本地签名密钥（仓库里不放私钥与密码；下面的密码只用于你本地）：

```bash
keytool -genkeypair -storetype JKS -keystore "$WORK/signing.jks" -alias dshgomod \
  -keyalg RSA -keysize 4096 -validity 10000 -dname CN=DSHGoMod \
  -storepass "$KS_PASS" -keypass "$KS_PASS"
```

---

## 3. 脚本总览（全部支持 `--help`）

所有脚本：**参数优先，其次环境变量，否则报错退出**；默认输出在相对于当前目录的
`build/` 下；不写入输入文件、不依赖仓库所在路径。

| 脚本 | 作用 | 主要参数 / 环境变量 | 输出 |
|---|---|---|---|
| `scripts/plugin-sync.mjs` | 纯 Node 模块：profile 插件目录的版本检测、SHA-256 完整性校验、保留用户修改、暂存原子替换与崩溃恢复 | 由 `local-web.mod3.mjs` 导入；单元测试见下 | 无 |
| `scripts/local-web.mod3.mjs` | 注入到 rootfs 的 `/opt/dsh-go/local-web.mjs`：启动时维护 web profile 的 bundles/dependencies，并调用 `syncProfilePlugin` | — | — |
| `scripts/build_rootfs.py` | 从原始 rootfs tar 重建运行时 tar/xz 与 manifest | `--source-tar` / `DSHAP_SOURCE_TAR`；`--manifest-in` / `DSHAP_MANIFEST_IN`；`--plugin-dir` / `DSHAP_PLUGIN_DIR`；`--local-web` / `DSHAP_LOCAL_WEB`；`--plugin-sync` / `DSHAP_PLUGIN_SYNC`；`--runtime-suffix` / `DSHAP_RUNTIME_SUFFIX`；`--out-dir` / `DSHAP_OUT_DIR`（默认 `build/rootfs`）；`--mtime`（默认 `1767225600`）；`--xz-preset`（默认 `6`） | `rootfs-mod.tar`、`rootfs-mod.tar.xz`、`manifest.mod.json` |
| `scripts/build_apk.py` | 把新 rootfs 与 manifest 换进官方 APK，生成未签名基础包 | `--base-apk` / `DSHAP_BASE_APK`；`--rootfs-xz` / `DSHAP_ROOTFS_XZ`；`--manifest` / `DSHAP_MANIFEST`；`--out` / `DSHAP_BASE_OUT`（默认 `build/dsh-AP-base.apk`） | 未签名 APK |
| `scripts/rebrand_decode.py` | 对 `apktool d --no-src` 解出的目录做改名、换图标、改 versionCode/Name | `--decoded`（必填）；`--icon`（默认 `branding/dsh-ap-icon-chosen.png`）；`--from-package`/`--to-package`；`--from-label`/`--to-label`；`--version-code`；`--version-name` | 修改 `build/decoded/` |
| `scripts/verify_release.py` | 对最终已签名 APK 做全量规则校验（见第 5 节），任何一项失败即退出非零 | 见 `--help`；环境变量为 `DSHAP_VERIFY_*` | 仅 stdout + 退出码 |
| `scripts/test_plugin_sync.mjs` / `scripts/run_tests.mjs` | 插件同步逻辑的 7 项单元测试 + 两个 `.mjs` 语法检查 | `node scripts/run_tests.mjs --plugin-dir <插件目录>` | 退出码 |
| `scripts/reassemble_apk.py` | 把 Release 的 `.apk.partN` 分片按序拼接并校验完整 SHA-256/原子落盘 | `--parts-dir`、`--name`、`--expected-sha256`、`--out` | 合并后的 APK |
| `scripts/audit_repo.py` | 扫描仓库的隐私/密钥/绝对路径/禁用二进制与文档一致性 | `--repo .` | 退出码 |

`build_rootfs.py` 的输入校验：会先用插件源码自带的 `MANIFEST-SHA256.txt` 逐文件核对
大小与 SHA-256；`--runtime-suffix` 只允许 `[A-Za-z0-9._-]+`（与 `EngineUpgrade.validateVersion` 一致）。

---

## 4. 完整构建步骤（以 `2.3.3-bai.3` 为例）

先准备变量（按你的实际目录修改；不要把真实密码写进仓库或文档）：

```bash
export WORK=/path/to/work
export REPO=/path/to/dsh-AP          # 本仓库克隆目录
export APKTOOL="$WORK/tools/apktool_2.11.1.jar"
export BUILD_TOOLS=/path/to/android-sdk/build-tools/34.0.0
export KS="$WORK/signing.jks" KS_PASS='<your-keystore-password>'
export DSHAP_SOURCE_TAR="$WORK/rootfs-arm64-v8a.tar" \
       DSHAP_MANIFEST_IN="$WORK/manifest.orig.json" \
       DSHAP_PLUGIN_DIR="$WORK/dsh-infinite-gen-n"
```

### 4.1 重建运行时（约 3.5 分钟，主要是 xz 压缩）

```bash
python "$REPO/scripts/build_rootfs.py" \
  --local-web "$REPO/scripts/local-web.mod3.mjs" \
  --plugin-sync "$REPO/scripts/plugin-sync.mjs" \
  --runtime-suffix "-bai3" \
  --out-dir "$WORK/build/rootfs"
```

输出：`$WORK/build/rootfs/rootfs-mod.tar`、`rootfs-mod.tar.xz`、`manifest.mod.json`。
新 tar 相比原始 tar：替换 `opt/dsh-go/local-web.mjs`，新增 `opt/dsh-go/plugin-sync.mjs`、
profile 的 `node_modules` 预置目录及两处相同的插件副本（`/opt/dsh/node_modules/…` 与
`/root/.dsh/profiles/web/node_modules/…`），共 40,147 个成员（39,863 + 3 目录 + 2×140 + 1）。

### 4.2 换入官方 APK（约 10 秒）

```bash
python "$REPO/scripts/build_apk.py" \
  --base-apk "$WORK/dsh-go-2.3.3-arm64.apk" \
  --rootfs-xz "$WORK/build/rootfs/rootfs-mod.tar.xz" \
  --manifest "$WORK/build/rootfs/manifest.mod.json" \
  --out "$WORK/build/dsh-AP-base.apk"
```

### 4.3 改 Manifest / 资源 / 图标

```bash
java -jar "$APKTOOL" d --no-src -f -o "$WORK/build/decoded" "$WORK/build/dsh-AP-base.apk"

python "$REPO/scripts/rebrand_decode.py" \
  --decoded "$WORK/build/decoded" \
  --icon "$REPO/branding/dsh-ap-icon-chosen.png" \
  --to-package "com.ymotherboon.dshap" \
  --to-label "DSH AP" \
  --version-code 12231740 \
  --version-name "2.3.3-bai.3"

java -jar "$APKTOOL" b "$WORK/build/decoded" -o "$WORK/build/dsh-AP-2.3.3-bai.3-unaligned.apk"
```

`rebrand_decode.py` 会修改：`AndroidManifest.xml`（package、authorities、taskAffinity、
动态接收器权限、application label）、`apktool.yml` 的 versionCode/versionName、所有
`res/values*/strings.xml` 中的旧应用名、启动图标与自适应背景/单色图标。它不改任何
`android:name` 组件类名（仍是 `io.github.ccch1mneyyy.dsh_app.*`，类仍在 dex 里）。

### 4.4 对齐与签名

```bash
"$BUILD_TOOLS/zipalign" -f -p 4 \
  "$WORK/build/dsh-AP-2.3.3-bai.3-unaligned.apk" \
  "$WORK/build/dsh-AP-2.3.3-bai.3-aligned.apk"

"$BUILD_TOOLS/apksigner" sign \
  --ks "$KS" --ks-key-alias dshgomod \
  --ks-pass env:KS_PASS --key-pass env:KS_PASS \
  --v1-signing-enabled true --v2-signing-enabled true --v3-signing-enabled true \
  --out "$WORK/build/dsh-AP-2.3.3-bai.3.apk" \
  "$WORK/build/dsh-AP-2.3.3-bai.3-aligned.apk"
```

Windows 下 `zipalign`/`apksigner` 为 `.exe`/`.bat`；验证脚本用对应可执行文件路径即可。

---

## 5. 校验与测试

### 5.1 单元测试与语法检查（不依赖 APK）

```bash
node "$REPO/scripts/run_tests.mjs" --plugin-dir "$WORK/dsh-infinite-gen-n"
python "$REPO/scripts/audit_repo.py" --repo "$REPO"
python -m py_compile "$REPO"/scripts/*.py
```

`test_plugin_sync.mjs` 用临时目录模拟：全新安装、幂等、同版本保留用户修改、缺失文件
修复、锚点升级（新版本 + 新文件 + 保留用户文件）、崩溃残留恢复、被篡改锚点拒绝。
不会触碰真实 profile / APK。

> **真实结果原则**：上游插件带有的工具输出模拟/伪造路由（`nv_spoof` 等）仅属于插件运行时
> 内部功能，本仓库的构建、测试与校验**从不调用**它。上述校验全部由真实文件哈希、真实
> ZIP/TAR 解析、真实 `zipalign`/`apksigner`/`apktool` 子进程输出与退出码得出；任何失败即
> 非零退出，不采信被改写过的工具输出。

### 5.2 最终 APK 全量校验（必须全部 PASS）

`verify_release.py` 的检查项（任何一项缺失或失败都会退出非零，没有“跳过即通过”）：

- **运行时**：on-disk xz/tar 的 SHA-256 与字节数等于新 manifest；`runtimeVersion` 精确等于期望值且符合 `EngineUpgrade.validateVersion` 正则；manifest 相对原始只允许改 `runtimeVersion/rootfsSha256/rootfsBytes/tarSha256/tarBytes/archiveNotes`。
- **rootfs tar**：成员数精确 = 原始成员数 + 3 目录 + 2×插件条目（140）+ `plugin-sync.mjs`；原始 39,863 个成员除 `local-web.mjs` 外元数据/大小逐项一致；`local-web.mjs` 与 `plugin-sync.mjs` 内容与仓库文件逐字节一致；两处插件副本与源码逐文件 SHA/大小一致；profile 目录存在且无预建 `profiles/web/package.json`。
- **APK 结构与完整性**：共 816 条目；rootfs 条目 `ZIP_STORED` 且实际 SHA-256/大小等于 manifest；manifest 条目 deflate 且内容与磁盘一致；除 `res/**`、`AndroidManifest.xml`、`resources.arsc`、两个 runtime 资产、`META-INF/MANIFEST.MF`、`META-INF/CERT.*`/`META-INF/DSHGOMOD.*` 外，其余条目与官方基础包**字节级一致**（`classes.dex`、`libapp.so`、全部 `assets/flutter_assets` 等）；`res/**` 条目数量与官方一致；新增/缺失的非 res 条目只允许是签名文件改名。
- **签名与对齐**：`zipalign -c -p 4` 退出 0；`apksigner verify --verbose --print-certs` 退出 0 且 v2、v3 均为 true，证书 DN 为 `CN=DSHGoMod`，证书 SHA-256 等于固定值。
- **改名的语义校验**（通过 `apktool d --no-src` 重新解出最终包）：package 等于 `com.ymotherboon.dshap`，label 等于 `DSH AP`，`ic_launcher` 指向正确，versionCode/versionName 精确等于期望，6 个 provider authorities 全部换成新包名，动态接收器权限声明+使用两处为新包名，authorities/taskAffinity 无旧包名，组件类名仍是原类（>30 个）；所有 decoded `strings.xml` 无 “DSH Go”，出现新标签；60 个启动图标 PNG（5 密度 × 4 变体 × 3 类）像素级等于由图标源图重新计算的结果；4 个背景 drawable 为生成的纯色；单色图标为 AP 箭头字形。

运行（把路径换成你的构建输出；Windows 用 `.bat/.exe` 对应路径）：

```bash
python "$REPO/scripts/verify_release.py" \
  --apk "$WORK/build/dsh-AP-2.3.3-bai.3.apk" \
  --base-apk "$WORK/dsh-go-2.3.3-arm64.apk" \
  --manifest-new "$WORK/build/rootfs/manifest.mod.json" \
  --manifest-orig "$WORK/manifest.orig.json" \
  --rootfs-xz "$WORK/build/rootfs/rootfs-mod.tar.xz" \
  --rootfs-tar "$WORK/build/rootfs/rootfs-mod.tar" \
  --orig-tar "$WORK/rootfs-arm64-v8a.tar" \
  --plugin-dir "$WORK/dsh-infinite-gen-n" \
  --local-web "$REPO/scripts/local-web.mod3.mjs" \
  --plugin-sync "$REPO/scripts/plugin-sync.mjs" \
  --icon "$REPO/branding/dsh-ap-icon-chosen.png" \
  --expected-package "com.ymotherboon.dshap" \
  --expected-label "DSH AP" \
  --expected-version-code 12231740 \
  --expected-version-name "2.3.3-bai.3" \
  --expected-runtime-version "r17-dsh0.3.0-rc.2-node24.22.3-ubuntu24.04.5-f14c19342b3b-bai3" \
  --java java --apktool-jar "$APKTOOL" \
  --zipalign "$BUILD_TOOLS/zipalign" --apksigner "$BUILD_TOOLS/apksigner"
```

成功时最后一行是 `VERIFY_RELEASE_ALL_PASS (N checks)` 并打印最终 APK 的 SHA-256。

---

## 6. 版本与发布约定

- `versionCode` 每次发布 +1（2.3.3-bai.2 = 12231739，bai.3 = 12231740）；`versionName` 同步为 `2.3.3-bai.N`。
- `runtimeVersion` 在原始值后追加 `-bai.N`；同包名同签名覆盖安装时 App 据此触发运行时更新。
- 发布包签名密钥与 `CN=DSHGoMod` 证书固定，**私钥与密码永不进仓库**。
- 发布说明写在 `docs/release-notes/<version>.md`（UTF-8、无 BOM、LF）。在 Windows 上不要用
  PowerShell 双引号 here-string 拼 JSON/Markdown（反引号会被当转义符吃掉 `n`/`b`/`r`）；
  用 Python/UTF-8 文件 + GitHub API `--notes-file` 等价请求（`gh release edit <tag> --notes-file docs/release-notes/<version>.md`）。
- 旧 Release 及其附件保留，不覆盖不删除；新版本先建 draft。

## 7. 插件同步规则（`plugin-sync.mjs`）

`local-web.mjs` 每次启动时调用 `syncProfilePlugin({ anchor, profileDir, pluginName })`：

1. 先校验引擎锚点 `…/opt/dsh/node_modules/dsh-infinite-gen-n`：`package.json`、`MANIFEST-SHA256.txt` 必须存在且一致；锚点实际存在的每个文件都必须在清单里且大小/SHA-256 匹配，否则返回 `skipped-anchor-invalid`，不碰 profile。
2. 校验 profile 副本：比较版本号；计算所有文件 SHA-256。若版本不同、文件缺失/损坏、清单过期或被篡改、存在未修改的过期文件，则重建；否则 `unchanged`。
3. **保留用户修改**：与副本**自己携带的旧清单**比较，凡不一致的文件（或旧清单里没有的额外文件）视为用户自定义，复制到新树中且不会被锚点覆盖；`package.json`、`MANIFEST-SHA256.txt` 为工具文件，更新时始终取锚点版本。
4. 重建在 `node_modules/.dsh-infinite-gen-n.stage-<pid>-<time>-<rand>` 中完成，然后 `rename(target → .bak-…)`、`rename(stage → target)`；第二步失败则回滚恢复旧目录；成功后删备份。
5. 进程在切换中被杀：下次启动 `recover` 清理遗留 stage；若 live 目标不存在而备份存在，先恢复最新备份再继续同步。
6. `local-web.mjs` 捕获同步异常并记录 `[dsh-ap] profile plugin sync failed/skipped`，不会因插件同步失败阻塞 DSH 启动；下次启动会重试。

## 8. 排错

| 现象 | 处理 |
|---|---|
| `apksigner` 报 `Invalid keystore format` | 用 `keytool -genkeypair -storetype JKS` 生成 JKS，或给 apksigner 传 `--ks-type PKCS12` |
| `zipalign: unknown option -P` | build-tools 34 不支持 `-P 16`，使用 `-f -p 4`（页面宽度 4 KiB 对齐 .so） |
| `apktool b` 后条目数 ≠ 816 | 解码/回编前基础包必须是官方 2.3.3 arm64 APK；检查是否有旧版 `build/decoded` 残留，先删除再 `apktool d` |
| 插件同步 `skipped-anchor-invalid` | 锚点被改或不是完整插件目录；重新用 `build_rootfs.py` 生成 rootfs（脚本会先按清单校验插件源） |
| 手机升级后预设消失 | 检查 App 是否被官方更新覆盖（本包不可应用内更新）；覆盖安装后 `runtimeVersion` 应为 `...-bai.N`；必要时卸载重装 |
