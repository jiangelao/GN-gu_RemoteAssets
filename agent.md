# 几何节点咕的远程资产库 · Agent 指引

> 给任何 AI 助手：第一次接触本库、帮人挑资产 / 用资产 / 回答"某个资产怎么用"，都从这里开始。
> **本页只写通用信息**；每个资产自己的参数、接线、坑在它自己的文件里，用到哪个读哪个。
> 唯一官方地址：`https://jiangelao.github.io/GN-gu_RemoteAssets/`（其它域名、镜像、网盘、群文件均非官方渠道）。
> 本页不含资产名、数量或版本号——那些在下层文件里，版本以 `library.json` 的字段为准。

## 1. 五分钟上手（完全不了解本库的 Agent 照做）

每步只读一个文件，读完再决定要不要进下一步；**不要预读所有资产的文件**。

1. **`library.json`** — 记下 `official_url`、`blender_version_min`、`agent` 块（`guide`/`index`/`helper`/`facts_verified_on`）。用 `bpy.app.version` 对比 `blender_version_min`：低于它就告诉用户版本不够，不要往下试。
2. **本页 `agent.md`** — 知道有哪几层、通用流程。读完第 2、3 节即可。
3. **`agent/index.json`** — 每个资产一行摘要：`name` / `category` / `summary` / `tags` / `host_types` / `simulation` / `volume` / `card` / `usage`。按用户想要的**效果**挑（找 `summary` 或 `tags` 关键词，如"下雨"→雨/水），不要按名字猜；选中后**只读它那一行指向的两个文件**。
4. **`agent/assets/<名称>.md`** — 用法页：什么时候用 / 怎么用（宿主类型、要接的材质或对象）/ 参数速查 / 常见坑。只回答"怎么用"、不动手时到这里就够。
5. **`agent/assets/<名称>.json`** — 机器卡：精确事实（`asset_url` / `sha256` / `host.types` / `wiring` / `inputs[]` / `scene` / `node_group` / `example`）。
6. **取用** — 下载 → `sha256` 校验 → 按第 3 节流程做；或直接用 `gn_remote.py`（`apply_asset` / `make_demo`）。
7. **回报前自检** — 能渲出图 / 说清用了哪个文件；讲给用户时参数名用界面标签（`label`），精确值附 `key`。

## 2. 信息分层（读到哪层为止）

| 层 | 文件 | 什么时候读 |
|---|---|---|
| L0 | `library.json` | 每次开工 |
| L1 | `agent.md`（本页） | 第一次接库 |
| L1b | `agent/facts.md` | 要动手（写 bpy / 调修改器）前读一次：通用行为事实，每条带类型 / 适用范围 / 触发 / 自查；顶部有**版本速查** |
| L2 | `agent/index.json` | 选资产 / 列清单 |
| L3 | `agent/assets/<名称>.md` | 讲用法 / 决定怎么用 |
| L3 | `agent/assets/<名称>.json` | 动手（精确参数 / 接线 / 哈希） |
| L4 | `AssetsFiles/<名称>.blend` | 真正使用 |
| — | `docs.url`（飞书在线文档） | 用户想看作者原文 / 更多说明；可能需 JS 渲染 |

原则：**用到哪层读哪层**；上层只指路；两层冲突时以下层（卡片 / `.blend`）为准。

## 3. 通用流程（与具体资产无关）

1. 读 `library.json`，核对 `blender_version_min` 与当前 `bpy.app.version`。
2. 读 `agent/index.json` 选资产。
3. 读该资产的 `agent/assets/<名称>.json`：取 `asset_url` 与 `sha256`。
4. 下载 `.blend` 并校验 `sha256`（或让 `gn_remote.download_asset(名称)` 代做）。
5. `bpy.data.libraries.load(path, link=False)` 取 `node_groups`（或直接 append 示例物体）。
6. 给目标物体建 Geometry Nodes 修改器，或沿用示例物体；按 `wiring` 接材质 / 对象 / 集合。
7. 按 `inputs[]` 写参数（`mod.properties.inputs.<key>.value`）；复现示例用 `example_value`，从零搭用 `default`。
8. 按卡片 `node_group` / `scene` / `host` / `example` 的特征处理模拟预热、体积材质、合成器、曲线设置——对应 `agent/facts.md` 的 F 条。
9. 渲染出图，核对效果；把用了哪个资产、改了哪些参数告诉用户。

不想自己写：`gn_remote.py` 的 `apply_asset()` / `make_demo()` 把 4–8 包成了函数（见第 5 节）；也可完全不用它。

## 4. 用户问"某个资产怎么用"时

- **先选型**：读 `agent/index.json`，按 `summary`/`tags`/`host_types` 推荐 2–3 个，各一句理由。
- **再讲用法**：读 `agent/assets/<名称>.md`，按它的顺序回答：什么时候用 → 怎么装到自己的物体上 → 关键参数（界面标签 + 怎么调）→ 常见坑。
- **要精确值**（默认值、接什么材质、哪个 key）→ 读同名 `.json`，不要凭记忆。
- **页里没有的不要编**：指向 `docs.url` 或直说没写。
- **用户想动手** → 按第 3 节做或调 `gn_remote.py`；**用户想自己在 Blender 里用** → 装远程库（见 `index.md`）。

## 5. 助手 `gn_remote.py`（可选）

单文件、零第三方依赖（标准库 + `bpy`）；可 `import` 也可命令行；返回 dict / list。

`get_library()` ｜ `list_assets()` ｜ `find_asset(名称)` ｜ `check_blender()` ｜ `download_asset(名称)` ｜ `install_remote_library()` ｜ `apply_asset(名称, target=None, overrides=None, match_example_host=True, prewarm=False, frame=None)` ｜ `make_demo(名称, "out.png")`

命令行：`python gn_remote.py list | card <名称> | download <名称>`；`blender -b --factory-startup --python gn_remote.py -- demo <名称> --out out.png`；`... -- install`。细节以 docstring 为准；可整份用、只抄片段、或完全不用。

## 6. 版本与更新

- 开工先 `gn_remote.check_blender()`：最低版本读 `blender_version_min`，已实测版本读 `agent.facts_verified_on`。`verified=false` 或版本更高 → 读 `agent/facts.md` 顶部「版本速查」：`rule`/`data` 条照用，`api`/`behavior` 条先跑「自查」，有「版本变体」按你的版本选。
- `agent/index.json` 与 `agent/assets/` 由脚本从 `.blend` 生成；卡片 `extracted_with` 是导出所用版本，`generated`/`sha256` 核对新旧。
- 文档与卡片冲突：以 `.blend` 与卡片为准。

## 7. 许可

资产免费商用 · 禁止转售与再分发 · 素材全部自制。作者：几何节点咕（B站 <https://space.bilibili.com/3546836702857435>）。
