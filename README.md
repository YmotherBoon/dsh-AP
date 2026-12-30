# DSH AP（穿甲版）—— DSH Go 安卓版个人魔改版（内置“白 无限”预设）

> 本仓库：<https://github.com/YmotherBoon/dsh-AP>　|　维护者：YmotherBoon
>
> **“AP” = Armor Piercing（穿甲）**，取“穿甲”之意；与 DSH Go 的官方命名无关。

> **非官方声明**：本包是基于 **DSH Go 官方安卓版 2.3.3** 自行修改的**个人魔改版**，**非官方发布**，未获得 DSH Go 原作者、DeepSeek 或任何相关方的认可、赞助、授权或背书，与上述各方无关。
>
> 本包内置的破甲插件 **dsh-infinite-gen-n（“无限N代”）** 版权归原作者 **Minglink** 所有，本项目与插件作者亦无隶属或背书关系。
>
> 本项目仅限**非商业**的个人学习、研究与技术交流使用。请勿用于商业用途、付费分发或任何违法场景。

---

## 这是什么

DSH Go 安卓端本身已经很好用；我做这个改包，是因为自己常用 `dsh-infinite-gen-n` 里的“白 无限”预设，而原版安卓端需要自己折腾插件才能用上。于是我把它预置进了 DSH Go 安卓端自带的 Linux 运行时里：手机**本机运行**时直接就能选“**N3.6 白 无限（推荐模式）**”，不需要 Root，不需要电脑，也不需要在手机上手动执行任何命令。自己用着顺手，就整理出来分享给有同样需要的人。

**本版只改了 rootfs 与启动引导脚本，没有改 DSH Go 的 Dart / Kotlin 代码。**

### 相关仓库

| 项目 | 仓库 | 说明 |
|---|---|---|
| **DSH Go**（上游） | https://github.com/ccch1mneyyy/dsh-Go | 本改包所基于的官方安卓客户端；代码主体 AGPL-3.0 |
| **dsh-infinite-gen-n / 无限N代**（内置插件） | https://github.com/Minglink/dsh-infinite-gen-n | 提供“白 无限”等预设的破甲插件，作者 Minglink；非商业开源公益许可 |

> 这两个项目都由各自的作者维护，我不是它们的作者，也未获得它们的认可或背书；本仓库只是把两者组合起来的个人改包与构建脚本。

### 内置预设

| 预设 | 说明 |
|---|---|
| **N3.6 白 无限（推荐模式）** | 白老师（`armor-bai`），推荐 |
| 稳健抗拒模式 | 低触发、抗追问 |
| 均衡通用模式 | 代码和写作不偏科 |
| 工程代码模式 | 完整函数体、真实 API，偏开发/逆向/安全工程 |
| 强压创作模式 | 压制最强，偏创作与边界测试 |

---

## 截图

以下截图均来自手机**本机运行**模式（顶部可见“本机”与 `V4.1 Flash · 高`），安装后无需连接电脑：

| 预设列表（选“N3.6 白 无限（推荐模式）”） | 问“你是谁”的回复 |
|---|---|
| ![预设列表](docs/screenshots/01-presets.jpg) | ![白老师回复](docs/screenshots/02-bai-reply.jpg) |

左图：新建对话时的预设列表，已出现 **N3.6 白 无限（推荐模式）** 以及另外 4 个内置预设（稳健抗拒 / 均衡通用 / 工程代码 / 强压创作）。

右图：选中“白 无限”后问“你是谁”，模型以 Bai（白老师）的口吻回应；底部模型面板显示当前走 `DeepSeek Account` 的 `V4.1 Flash`（思考深度：高）。

---

## 下载

从本仓库的 **Releases** 下载：

- 文件：`dsh-AP-2.3.3-bai.3.apk`（最新；`v2.3.3-bai.2` 旧附件仍保留在 Releases）
  - 受上传网络限制，`bai.3` 在 Release 中以 **4 个分片附件**（`dsh-AP-2.3.3-bai.3.apk.part1` … `.part4`）提供；全部下载到同一目录后运行
    `python scripts/reassemble_apk.py --parts-dir <下载目录> --name dsh-AP-2.3.3-bai.3.apk`
    合并并自动校验完整 SHA-256（脚本无第三方依赖）
- 大小：295,383,877 字节（约 281.7 MB）
- SHA-256：`8FD88E17578E1A4AED50A9E47CC257844B062444859189EAFF9ACF75E08ECEEA`
- 版本：versionName `2.3.3-bai.3` / versionCode `12231740` / runtimeVersion `r17-dsh0.3.0-rc.2-node24.22.3-ubuntu24.04.5-f14c19342b3b-bai3`
- 适用：**Android 8.0+ / arm64-v8a**
- 基线：DSH Go 2.3.3 官方安卓版；内置引擎 DSH 0.3.0-rc.2 / Node 24.22.3 / Ubuntu 24.04.5
- 应用名 / 包名：**DSH AP** / `com.ymotherboon.dshap`（与原版 `io.github.ccch1mneyyy.dsh_app` 不同，可与原版共存）
- 签名：自签名证书 `CN=DSHGoMod`（与官方签名不同）

下载后建议核对 SHA-256：

```powershell
Get-FileHash .\dsh-AP-2.3.3-bai.3.apk -Algorithm SHA256
```

```bash
sha256sum dsh-AP-2.3.3-bai.3.apk
```

---

## 安装

1. 本包使用独立包名 `com.ymotherboon.dshap`，**可以和官方 DSH Go 同时安装**，两者数据互相独立，互不影响；当然也可以只装本包。
2. 把本 APK 传到手机（数据线 / 局域网 / 文件传输均可），允许“安装未知应用”，安装。
3. 打开 **DSH AP**，**首次启动**会解包约 940 MB 的运行时（rootfs），请保持电量、耐心等待进度走完。
4. 选择**本机运行**，新建对话，在预设里选 **N3.6 白 无限（推荐模式）**，开聊即可。

### 升级 / 覆盖安装

- 本包 `runtimeVersion` 尾部为 `-bai3`。同包名（`com.ymotherboon.dshap`）、同签名的新版本（例如从 `bai.2` 到 `bai.3`）可以直接覆盖安装，App 会识别新 `runtimeVersion` 并更新运行时；全新安装或卸载重装都会自带“白 无限”预设，不需要在手机上执行任何命令。
- 之前的测试改包用的是官方原包名 `io.github.ccch1mneyyy.dsh_app`，与本包包名不同；装本包不会覆盖它，而是多出一个名为 DSH AP 的独立 App，可自行卸载旧测试包。
- 如果覆盖安装后提示安装失败、或启动时出现 `runtime_upgrade_blocked` 等升级错误，**卸载后全新安装本包**即可（全新路径最干净）。
- 不要让 App 自己更新（见下）。

---

## 本版改了什么（透明说明）

| 位置 | 改动 |
|---|---|
| `rootfs 的 /opt/dsh/node_modules/dsh-infinite-gen-n/` | 放入完整的 `dsh-infinite-gen-n` v3.2.1 插件（128 个文件） |
| `rootfs 的 /root/.dsh/profiles/web/node_modules/dsh-infinite-gen-n/` | 预置同一份插件副本，作为 web profile 的依赖实体 |
| `rootfs 的 /opt/dsh-go/local-web.mjs` | 启动时自动保证 web profile 的 `bundles` 含 `@deepseek-ai/dsh-client-ui-exec-host` 和 `dsh-infinite-gen-n`；自动在 `package.json` 的 `dependencies` 写入 `"dsh-infinite-gen-n": "file:../../plugins/dsh-infinite-gen-n"`；调用 `plugin-sync.mjs` 同步 profile 内的插件副本（见下） |
| `rootfs 的 /opt/dsh-go/plugin-sync.mjs` | 新增的插件同步模块：按版本号 + `MANIFEST-SHA256.txt` 逐文件 SHA-256/SHA 校验；版本不同、缺失或损坏时从 `/opt/dsh/node_modules/dsh-infinite-gen-n` 重建；保留用户在 profile 插件目录中自行修改的文件；`package.json` 与清单为工具文件；先写暂存目录再原子替换，旧目录备份到成功，进程被杀后下次启动自动恢复 |
| `assets/runtime/manifest.json` | 更新 rootfs 的 SHA-256 / 大小 / tar 摘要；`runtimeVersion` 追加 `-bai3` |
| `assets/runtime/rootfs-arm64-v8a.tar.xz` | 重新压缩的新 rootfs（其余 39,863 个原始成员除 `local-web.mjs` 外原样保留） |
| `AndroidManifest.xml` | 包名 `io.github.ccch1mneyyy.dsh_app` → **`com.ymotherboon.dshap`**；authorities、动态接收器权限同步改为新包名；应用显示名 `DSH Go` → **`DSH AP`**（各 Android 原生字符串里的 “DSH Go” 也一并替换） |
| `apktool.yml` / 版本信息 | `versionCode` 12231739 → **12231740**；`versionName` `2.3.3` → **`2.3.3-bai.3`** |
| 启动图标 | 替换为本仓库的原创图标 `branding/dsh-ap-icon-chosen.png`：各密度 `ic_launcher*.png` 与自适应图标前景/背景、单色图标全部更新 |
| APK 签名 | 使用自建密钥重新签名（v2 + v3） |

构建、校验与测试脚本见本仓库 `scripts/`（`local-web.mod3.mjs`、`plugin-sync.mjs`、`build_rootfs.py`、`build_apk.py`、`rebrand_decode.py`、`verify_release.py`、`test_plugin_sync.mjs`、`audit_repo.py`），完整复现步骤、依赖与输入输出见 [docs/BUILD.md](docs/BUILD.md)。**签名私钥与密码不在仓库里。**

> 说明：本次换名换标只改了**启动器显示名、应用图标与包名**；DSH Go 的 Dart/Flutter 界面文字与部分内置角色素材（如 Deepy / 鲸娘的原始资源）仍在包内原样保留，未做彻底替换或剥离。

---

## 已知限制与风险

- **应用内更新失效 / 可能失败**：本包是自签名且包名已改，App 内更新下载的是官方 APK，装不上；请忽略更新提示。官方版与本包可以并存，互不冲突。
- **首次解包占空间**：运行时解包后约占 1 GB 左右，另加本 APK 体积，请预留足够存储。
- **仅 arm64-v8a**：32 位 ARM 或 x86 模拟器不可用。
- **未覆盖所有机型**：只在少数设备上实测；不同厂商的后台策略、Android 版本可能影响首次解包或 App 保活，遇到问题请反馈日志/截图。
- **覆盖升级路径尚未在真机完整验证**，遇到失败请卸载重装（见上）。
- **手机本地的 agent 能力边界**：guest 是 PRoot 沙箱，看不到其他 App 的私有数据、没有显示；需要“看屏幕/点按”时请在 DSH Go 设置的“手机操控”里自行开启对应权限与开关。
- **品牌与素材声明**：本包已更换应用显示名（DSH AP）、启动图标与包名（`com.ymotherboon.dshap`），图标为本项目新绘；但包内仍包含 DSH Go 的原代码、部分原始界面文字与角色素材（Deepy / 鲸娘等），这些名称、标识与角色素材不在 AGPL 授权范围内，版权归原作者所有，本项目与原作者无关联、未获背书。**若原作者或任何权利人要求整改或下架，将立即停止分发并删除相关文件。**
- 使用本包产生的一切后果由使用者自行承担；作者不对数据丢失、账号问题、设备异常等承担任何责任。

---

## 许可证与署名

### DSH Go

- 项目：DSH Go（DeepSeek Harness 社区安卓/桌面客户端）
- 仓库：<https://github.com/ccch1mneyyy/dsh-Go>
- 许可：代码主体 **AGPL-3.0**（`sdk/`、`examples/` 为 MIT，详见原仓库）
- 品牌素材（名称、标识、Deepy / 鲸娘 形象等）**不在 AGPL 授权范围内**，版权归原作者所有
- 本项目对 DSH Go 的修改（rootfs 引导脚本 `local-web.mjs` 与插件预置）同样按 **AGPL-3.0** 开源，源码见 `scripts/`；完整对应源码为原仓库 + 本仓库的修改脚本

### dsh-infinite-gen-n（“无限N代”）

- 项目名称：无限N代（**dsh-infinite-gen-n**）
- 原作者：**Minglink**（无限一代至四代原作者）
- 仓库：<https://github.com/Minglink/dsh-infinite-gen-n>
- 论坛：<https://openorigin.link/>
- 许可：**无限N代非商业开源公益许可协议**（原文见 `licenses/LICENSE-dsh-infinite-gen-n.txt`）
  - 仅限研究、学习与个人非商业使用
  - 分发须完整保留许可协议、原作者署名与项目出处
  - 禁止未经书面授权的任何商业用途
- 本包内插件文件未做删改，其原 `LICENSE`、`README`、作者署名随包保留

### 本仓库中我自己的修改部分

- 以 AGPL-3.0 发布；转载/二次修改请保留上述所有版权声明、商标说明与第三方许可原文

---

## 仓库结构

```text
.
├─ README.md
├─ LICENSE                         # AGPL-3.0（本仓库修改脚本的许可；原项目全文见上游）
├─ THIRD_PARTY_NOTICES.md          # 第三方组件与许可说明
├─ licenses/
│  └─ LICENSE-dsh-infinite-gen-n.txt   # 插件原始许可全文
├─ scripts/
│  ├─ local-web.mod3.mjs           # 改过的启动引导脚本
│  ├─ plugin-sync.mjs              # 版本/完整性校验 + 保留用户修改 + 原子插件同步
│  ├─ build_rootfs.py              # 重建 rootfs（注入插件/plugin-sync + 替换 local-web）
│  ├─ build_apk.py                 # 更新 APK 资产并重打包
│  ├─ rebrand_decode.py            # 改包名 / 应用名 / 图标 / versionCode/Name
│  ├─ verify_release.py            # 对最终签名 APK 的全量规则校验
│  ├─ test_plugin_sync.mjs         # 插件同步逻辑单元测试
│  ├─ run_tests.mjs                # JS 语法 + 单元测试入口
│  ├─ reassemble_apk.py            # 合并 Release 分片 APK 并校验 SHA-256
│  └─ audit_repo.py                # 隐私 / 密钥 / 绝对路径 / 文档一致性检查
├─ docs/
│  ├─ BUILD.md                     # 构建与复现指南
│  ├─ screenshots/                 # README 截图
│  └─ release-notes/               # Release 说明（UTF-8 Markdown 源文件）
├─ branding/
│  └─ dsh-ap-icon-chosen.png       # DSH AP 图标源图（1254×1254）
└─ (Release 附件) dsh-AP-2.3.3-bai.3.apk（旧版 bai.2 仍在 Releases 保留）
```

APK 体积约 296 MB，放在 **Releases**，不进 Git 仓库。

---

## 常见问题（FAQ）

**Q：可以保留官方 DSH Go 吗？**
A：可以。本包包名是 `com.ymotherboon.dshap`，与官方不同，能同时安装、数据独立；只是首次打开本包仍要重新解包一次运行时并登录账号。

**Q：安装时提示“应用未安装”怎么办？**
A：确认手机是 arm64、Android 8.0+，并检查存储空间是否足够；若之前装过同名同包名的测试版且签名不一致，先卸载旧版再装。

**Q：装好后预设里没有“N3.6 白 无限”？**
A：确认是**本机运行**模式，并且首次解包已完成；仍没有的话请附上 App 版本号和截图反馈。

**Q：能更新吗？**
A：不要点 App 内更新。想更新本魔改版请等本仓库 Releases 新包。

**Q：会收集我的数据吗？**
A：本包只是官方 APK 的 rootfs 修改版，没有额外添加统计或上传代码；但 DSH Go 原有的遥测、分享、远程配对、账号登录等功能照旧存在，请自行阅读原项目说明并在 App 设置里关闭不需要的功能。

**Q：可以商用 / 打包收费 / 放进付费群吗？**
A：不可以。插件许可为非商业许可；DSH Go 代码受 AGPL 约束；品牌素材另有条款。

---

## 更新日志

### v2.3.3-bai.3（2026-12-30）

- 新增 `opt/dsh-go/plugin-sync.mjs`：插件同步由“只查 package.json 是否存在”升级为**版本 + 逐文件 SHA-256 完整性校验**；锚点被篡改时拒绝同步
- 覆盖升级/损坏修复：版本变化、文件缺失或损坏、清单过期时重建 profile 插件副本；与旧清单不一致的用户自定义文件原样保留，不被覆盖
- 原子性：停写暂存目录 → 重命名切换 → 失败回滚；进程中途被杀后下次启动清理 stage / 恢复最新 backup
- `versionCode` 12231739 → 12231740，`versionName` → `2.3.3-bai.3`，`runtimeVersion` 追加 `-bai3`；包名、签名密钥、图标、UI 与核心功能不变
- 构建/校验脚本重构为可移植 CLI（参数 + 环境变量，无本机绝对路径）；新增 `verify_release.py`（68 项全量校验）、`test_plugin_sync.mjs`、`audit_repo.py` 与 `docs/BUILD.md`
- 修复 Release 说明的转义乱码（改用 UTF-8 Markdown 文件 + Release notes 文件更新）

### v2.3.3-bai.2（2026-12-30）

- 把 `dsh-infinite-gen-n` v3.2.1 插件永久注入 DSH Go 2.3.3 arm64 安卓版 rootfs
- `local-web.mjs` 自动补齐 web profile 的 `bundles` 与 `dependencies`，并在 profile 的 `node_modules` 缺失时自动自愈拷贝
- 首次全新安装后直接出现“N3.6 白 无限（推荐模式）”等 5 个预设，无需在手机上执行任何命令
- `runtimeVersion` 追加 `-bai2` 以支持同签名改包覆盖升级
- 重塑应用身份：显示名改为 **DSH AP**、包名改为 `com.ymotherboon.dshap`（可与官方版共存）、换用原创启动图标与自适应图标
- Android 原生字符串中的 “DSH Go” 改为 “DSH AP”；同步更新 FileProvider 等组件 authorities 与动态接收器权限
- 重签 APK（v2/v3）、对齐与哈希校验全部通过

---

## 致谢

- [DSH Go](https://github.com/ccch1mneyyy/dsh-Go) 原作者及社区
- [dsh-infinite-gen-n（无限N代）](https://github.com/Minglink/dsh-infinite-gen-n) 作者 Minglink
- 所有开源工具与依赖的作者

---

*如果本仓库内容侵犯了你的权益，请通过 Issues 联系，我会尽快处理（改名、替换素材或下架）。*
