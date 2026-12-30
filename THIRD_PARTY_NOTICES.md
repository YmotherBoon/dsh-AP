# 第三方组件与许可说明（Third-Party Notices）

本项目（DSH AP / 个人魔改版）是在以下第三方项目基础上制作的非官方修改版。
以下版权、许可与署名均归各自原作者所有；本项目与它们没有隶属、合作或背书关系。

## 1. DSH Go（上游客户端）

- 项目名称：DSH Go
- 仓库：https://github.com/ccch1mneyyy/dsh-Go
- 许可：代码主体 **GNU Affero General Public License v3.0（AGPL-3.0）**；
  `sdk/` 与 `examples/` 目录为 MIT 许可（详见上游仓库）
- 许可全文：见本仓库 [`LICENSE`](./LICENSE)（AGPL-3.0）
- 品牌素材声明（引自上游 README）：DSH Go 名称、标识及 Deepy / 鲸娘形象
  **不在 AGPL 授权范围内**，修改版发布应换用自己的名称与素材。
- 本项目的修改：对安卓端 rootfs 的 `local-web.mjs` 与插件预置做了修改，
  对 AndroidManifest/资源做了改名、换图标与改包名处理；相关脚本见 `scripts/`。
  按 AGPL-3.0，本项目的修改部分同样以 AGPL-3.0 提供；完整对应源码为上游对应版本源码
  + 本仓库 `scripts/` 中的修改脚本。

## 2. dsh-infinite-gen-n（“无限N代 / 破甲插件”）

- 项目名称：无限N代（**dsh-infinite-gen-n**）
- 原作者：**Minglink**（无限一代至四代原作者）
- 版本（内置）：v3.2.1
- 仓库：https://github.com/Minglink/dsh-infinite-gen-n
- 论坛：https://openorigin.link/
- 许可：**无限N代非商业开源公益许可协议**
  - 全文见 [`licenses/LICENSE-dsh-infinite-gen-n.txt`](./licenses/LICENSE-dsh-infinite-gen-n.txt)
  - 仅限研究、学习与个人非商业使用
  - 分发须完整保留许可协议、原作者署名与项目出处
  - 禁止未经书面授权的任何商业用途
  - 不提供任何形式的担保
- 本包内插件文件未做删改，其原始 `LICENSE`、`README`、作者署名随包保留。

## 3. 其他第三方依赖

DSH Go 与插件内部包含的其余第三方库（Flutter、AndroidX、Node、Ubuntu 基础系统、
dsh-go-bridge、PDF.js 等）版权归各自作者所有，许可声明随上游项目及安装包内原始
`THIRD_PARTY_NOTICES` / 许可文件保留；本项目未逐一修改这些组件。

## 4. 本项目的原创部分

- 应用显示名“DSH AP”、新绘制的启动图标 `branding/dsh-ap-icon-chosen.png`
- `scripts/rebrand_decode.py`、构建 / 校验脚本等
- 以上部分随本仓库以 AGPL-3.0 发布（如与原项目代码结合分发）。

## 5. 非官方声明

本项目为个人学习与技术交流用途的非官方修改版，**未获得 DSH Go 原作者、
Minglink、DeepSeek 或任何相关方的认可、赞助、授权或背书**。
若任何权利人认为本仓库内容侵犯其权益，请通过 Issues 联系，将立即整改或下架。
