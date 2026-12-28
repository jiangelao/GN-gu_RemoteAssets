# 维护协议（MAINTAINING.md）

> 给以后接手维护本仓库的 Agent / 人看的交接文档。**先读完这一页再动任何文件。**
> 仓库：`D:/Blender_Files/Blender_RemoteAssets/Assets`（GitHub `jiangelao/GN-gu_RemoteAssets`，GitHub Pages 托管）。
> 一句话：**手写源只有 4 类；其它文件都是生成的，改源、重跑脚本、别手改生成物。**

## 1. 仓库地图：谁是源，谁是生成物

| 文件 | 性质 | 谁写 | 说明 |
|---|---|---|---|
| `AssetsFiles/<名称>.blend` | 资产本体 | 作者（Blender 手工做） | 唯一事实来源；每资产需带一个挂着该资产节点组的**示例物体** |
| `agent/notes/<名称>.md` | **手写源** | 人 / Agent | 单资产说明：front matter `summary` / `tags` / `pitfalls` + 正文 `## 什么时候用` / `## 怎么用` / `## 调参建议`（可选 `## 常见坑`） |
| `agent/facts.json` | **手写源** | 人 / Agent | 通用行为事实（F 编号，schema 1.1）：顶层 `versions[]`（每版本一行复验记录：`blender`/`checked`/`status`/`note`）；每条 `id/kind(rule\|data\|api\|behavior)/since/until/title/trigger/text/variants/check/verified_on`。**不写资产名、正文不写版本号**（版本只写进 `verified_on` / `variants` / `since` / `until`） |
| `agent.md` | **手写源** | 人 / Agent | 通用指引（L1）：五分钟上手、信息分层、通用流程、人问 Agent 怎么答、助手契约、版本策略。**不许出现资产名 / 版本号 / 「N 个资产」**（脚本会拦） |
| `library.json` | 半手写 | 人 + `sync_meta.py` | 手写：名称/别名/官方声明/许可/setup；脚本写：`asset_count/categories/blender_version_min/updated/api.v1.sha256/agent` |
| `index.md` / `index.html` / `README.md` | 半手写 | 人 + `sync_meta.py` | 脚本同步：数量、分类、最低版本、更新时间、列表 SHA-256（版本升级时正文里旧的版本串也会被脚本整体替换） |
| `llms.txt` | 手写 | 人 / Agent | 站点给 LLM 的索引；**不写版本号与数量** |
| `agent/index.json` | 生成物 | `build_agent_index.py` | L2 资产索引（每资产一行摘要 + `card`/`usage` 路径） |
| `agent/assets/<名称>.json` | 生成物 | `build_agent_cards.py`（Blender）→ 回写 notes | L3 机器卡：接口/接线/示例/场景/特征/哈希；`notes` 摘要由 `build_agent_index.py` 回写 |
| `agent/assets/<名称>.md` | 生成物 | `build_agent_index.py` | L3 用法页：自动事实 + notes 正文 |
| `agent/facts.md` | 生成物 | `build_agent_index.py` | L1b 通用事实：顶部「版本速查」表 + 每条「类型 / 适用范围 / 实测 / 触发 / 正文 / 自查」（有 `variants` 时渲染「版本变体」）；先规则/数据、后接口/行为 |
| `agent-cards.json` | 弃用壳 | — | 旧单文件卡已拆分；留壳指向 `agent/index.json`，**不要再往里写** |
| `_v1/asset-index.json`、`_v1/assets-*.json` | 生成物 | `blender -b -c asset_listing generate .\` | Blender 原生资产列表，**不要手改** |
| `build_agent_cards.py` | 脚本 | 维护者 | Blender 后台：从 `.blend` 导出单资产卡（需要 `bpy`） |
| `build_agent_index.py` | 脚本 | 维护者 | 纯 Python：生成 index / 用法页 / facts.md + 全部校验（`--check` 只校验） |
| `sync_meta.py` | 脚本 | 维护者 | 同步 `library.json` 与页面里的数量/版本/哈希；校验一致性；`--push` 才提交推送 |
| `gn_remote.py` | 脚本 | 维护者 | 可选助手（读 index → 按需拉单卡）；改它后要跑冒烟 |
| `publish.bat` / `generateList.bat` | 脚本 | 维护者 | 发布链路（见下） |

## 2. 发布链路（唯一正确入口）

```
publish.bat            # 全流程 + 推送
  [1/4] blender -b -c asset_listing generate .\        ← 重生成 _v1 资产列表（--no-list 跳过）
  [2/4] blender -b --factory-startup --python build_agent_cards.py   ← 从 .blend 重导单资产卡
  [3/4] python build_agent_index.py                    ← 生成 index / 用法页 / facts.md + 校验（失败即停）
  [4/4] python sync_meta.py --push                     ← 同步元数据、校验、提交推送

generateList.bat       # 只重生成（列表 → 卡 → 索引），不提交不推送
python build_agent_index.py --check    # 只校验不写盘（改完文案/脚本后先跑这个）
```

- 没装 Blender / 改的只是文案：可跳过 Blender 两步，直接 `python build_agent_index.py && python sync_meta.py`（本地预览）；上线仍需 `--push`。
- **任何一步非 0 退出 = 停在上线前**，按报错改完重跑。

## 3. 常见任务 SOP

### 3.1 新增资产
1. 把 `.blend` 放进 `AssetsFiles/<名称>.blend`；确认文件里有一个挂着该资产节点组的**示例物体**（含示例材质/对象接线），并在节点组「在线文档」输入填好飞书链接。
2. 在 `agent/notes/` 新建 `<名称>.md`（照抄现有 notes 的 front matter 与四节结构）。**缺 notes 不阻塞发布**（用法页只有自动事实 + warn），但强烈建议写。
3. 跑 `publish.bat`（或 `generateList.bat` 先本地看）。`asset_listing` 会把新资产写进 `_v1`，`build_agent_cards.py` 自动出卡，`build_agent_index.py` 自动出 index 条目与用法页。
4. 门禁：**缺示例物体 → `build_agent_cards.py` 直接 FAIL**（不写卡、不发布）。检查 `agent/index.json` 是否出现该资产、`agent/assets/<名称>.md` 是否生成。

### 3.2 改某个资产的说明（参数建议 / 坑 / 一句话）
改 `agent/notes/<名称>.md` → `python build_agent_index.py`（会自动回写卡里的 `notes` 摘要）→ 需要上线再 `sync_meta.py --push`。**不要直接改 `agent/assets/<名称>.md` 或 `.json`**（下次生成会被覆盖）。

### 3.3 改通用事实 / 通用指引
- 通用事实：改 `agent/facts.json` 的条目（`trigger` 写清什么时候适用，`check` 写一条运行时可做的自查）→ `python build_agent_index.py`。**资产级细节不要写进 facts**，写到对应 notes。
- 通用指引：直接改 `agent.md`（手写）。改完必须过校验：无资产名、无版本号、无「N 个资产」、≤ 6 KB。

### 3.4 Blender 版本升级（例如 5.3 / 5.4 发布）—— 版本复验 SOP

1. 装新版本 → `python gn_remote.py check` 看 `verified`（不在 `facts_verified_on` 里会提示先去读 `agent/facts.md` 速查）。
2. 逐条跑 `agent/facts.md` 里 **接口 / 行为**（`kind` = `api` / `behavior`）条目的「自查」；**规则 / 数据语义**（`rule` / `data`）不用跑。
3. 按结果改 `agent/facts.json`：
   - **通过** → 该条 `verified_on` 加上新版本串（必须与 `versions[]` 里写法一致，如 `"5.3.0 LTS"`）；
   - **行为变了** → 改正文 `text`，需要时在 `variants` 加 `{"applies_to": ">=5.3", "text": "…"}`（旧版段保留）；`since` / `until` 改对；
   - **不再成立** → `until` 标失效版本，或删条。
4. `versions[]` 加一行：`{"blender": "5.3.0 LTS", "checked": "YYYY-MM-DD", "status": "verified", "note": "…"}`（部分复验用 `partial`）。
5. 若最低支持版本变了：改 `library.json` 的 `blender_version_min`（或由 `_v1` 的 `bl_versions` 算）；`sync_meta.py` 会把页面表格里的最低版本单元同步（正文不写死版本）。
6. 跑 `publish.bat`（重导卡片 → 重建索引/用法页/facts.md → 校验 → 推送）。`library.json.agent.facts_verified_on` 自动从 `versions[]` 派生；卡片 `extracted_with` 记录导出所用 Blender 版本。
7. 跑 7/7 `demo` 冒烟；若 `build_agent_cards.py` 在新版本上跑，核对卡片字段形状有无变化（变则升 `SCHEMA`）。
8. **不需要**改 `agent.md`、`agent/facts.md`、任何 notes 里的版本（它们不写版本号；`facts.md` 由 `facts.json` 渲染）。

### 3.5 删资产 / 改资产名
- 删：从 `AssetsFiles/` 移除 `.blend`、删对应 `agent/notes/<名称>.md` → 跑 `publish.bat`；`build_agent_cards.py` 会清掉 `agent/assets/` 里不在 `_v1` 列表中的旧卡，`build_agent_index.py` 会清旧用法页。
- 改名：当作「删旧 + 加新」，notes 文件也要跟着改名。

### 3.6 改脚本
- `build_agent_cards.py`（Blender 内跑，`bpy`）：只读 `.blend`，不写资产文件；新字段加进 `card` 字典即可，`agent.md` / 用法页会自动带上（用法页只认固定字段，新增字段要同步改 `build_agent_index.py` 的 `render_usage_page`）。
- `build_agent_index.py`（纯 Python，无第三方依赖）：改完跑 `python build_agent_index.py` 看是否通过；改校验规则时保留「禁词 / 一致性 / 预算」三类。
- `gn_remote.py`：改完在 Blender 里跑一遍冒烟（见 §5）。
- schema 版本：改卡片/索引字段结构时要升 `SCHEMA`（`gn-gu-remote-asset-card/1.0` / `gn-gu-remote-agent-index/1.0`）。

## 4. 红线（做了会坏）

1. **不手改生成物**：`agent/index.json`、`agent/assets/*.json`、`agent/assets/*.md`、`agent/facts.md`、`_v1/*`、`agent-cards.json`。
2. **不在通用文件里写资产级信息**：`agent.md` 不出现资产名 / 版本号 / 数量；`agent/facts.json` 正文不出现资产名与版本号（版本只进 `verified_on` / `variants` / `since` / `until`）。校验会拦，别绕过校验去改校验。
3. **不改 `.blend` 里的东西来迎合文档**：卡片以 `.blend` 现读为准；文档与卡片冲突时改文档（notes）。
4. **不删飞书在线文档**：`docs.url` 是作者原文，留给人类选择性查阅；站内用法页是另一层，两者并存，不要互相替换。
5. **不走 `--push` 之外的发布方式**：不手工改 `library.json.agent`、不手工改 `sitemap.xml` 的 lastmod（`sync_meta.py` 会更新）；提交信息由脚本生成。
6. **预算不是硬门禁但别忽视**：`agent.md ≤ 6 KB`、`llms.txt ≤ 3 KB`、`agent/facts.md ≤ 12 KB`、`agent/index.json` 每条 ≤ 450 B、单卡 ≤ 20 KB、单用法页 ≤ 8 KB；超了先想是不是把该下放的内容写回了上层。
7. **不引入第三方依赖**：`build_agent_index.py` / `gn_remote.py` 只用标准库（`build_agent_cards.py` 另需 `bpy`）。

## 5. 冒烟与验收（改完必跑）

```bash
python build_agent_index.py --check          # 禁词 / 一致性 / 预算
python sync_meta.py --no-commit              # 同步但不提交（看是否 changed 合理）
# 线上链路冒烟（任选 1–2 个资产；全量 7 个约 20s，含烟雾预热）：
blender -b --factory-startup --python gn_remote.py -- list
blender -b --factory-startup --python gn_remote.py -- card 积雪生成
blender -b --factory-startup --python gn_remote.py -- demo 积雪生成 --out out.png
```

发布后核线上：`https://jiangelao.github.io/GN-gu_RemoteAssets/agent.md`、`/agent/index.json`、`/agent/facts.md`、`/agent/assets/积雪生成.md` 均 200；`agent-cards.json` 返回弃用壳。

## 6. 故障排查

| 现象 | 原因 / 处置 |
|---|---|
| `build_agent_cards.py` FAIL「没有找到挂着该节点组的示例物体」 | 新资产 `.blend` 里缺示例物体；补上示例物体（挂修改器、接好材质）再跑 |
| `build_agent_cards.py` FAIL「文件哈希与资产列表不一致」 | 改了 `.blend` 但没重跑 `asset_listing generate`；跑 `generateList.bat` 或 `publish.bat` |
| `build_agent_index.py` FAIL「agent.md 出现了资产名 / 版本号 / 数量」 | 通用文件里混进了资产级内容；按提示搬到 `agent/notes/<名称>.md` |
| `build_agent_index.py` FAIL「verified_on 写了未在 versions[] 登记的版本」 | 先在 `agent/facts.json` 的 `versions[]` 加一行该版本的复验记录，再往条目 `verified_on` 里加 |
| `build_agent_index.py` FAIL「kind=api/behavior 的事实必须有 verified_on 或 variants」 | 有实测版本就写 `verified_on`；没有就先加 `variants`（按版本变体） |
| `build_agent_index.py` FAIL「variants[i].applies_to 必须是 …」 | 写法只支持 `>=5.3` / `<=5.2` / `>5.3` / `<5.3` / `5.3` 这类（主.次 比较） |
| `build_agent_index.py` FAIL「卡片已过期」 | 改了 `.blend` 后没重导卡；重跑 `build_agent_cards.py` |
| `sync_meta.py` FAIL「agent/index.json 与资产列表不一致」 | 资产增删后没重跑索引；跑 `publish.bat` |
| `gn_remote.py` 找不到资产 | 看报错里的「可用名称」；或先 `python gn_remote.py index` 看索引 |
| 用法页缺内容 | 对应 `agent/notes/<名称>.md` 缺失或缺该节；补 notes 后重跑 `build_agent_index.py` |

## 7. 发布前检查清单

- [ ] `build_agent_index.py --check` 退出码 0（warn 已读）
- [ ] `git status` 里没有手改的生成物 / 没有意外文件
- [ ] 新增资产有 notes（或确认接受 warn）
- [ ] 动了 `gn_remote.py` → 跑过 `list` / `card` / `check` / `demo`
- [ ] 新大版本首次发布 → `versions[]` 已加行、接口/行为条已复验（§3.4 版本复验 SOP）
- [ ] `publish.bat` 成功推送后，线上四个 Agent 入口 200
