# 几何节点咕的远程资产库 · Agent 接入资料

> 本页是给 AI / 自动化程序看的资料页：站点上已经有哪些机器可读文件、里头的字段是什么意思、我们实测过的 Blender 行为事实。
> **它是一份资料，不是接入规则或步骤清单**——可以只读其中一部分，也可以完全不用这里的辅助脚本，按自己的方式下载 `.blend` / 调 `bpy`。
> 唯一官方地址：`https://jiangelao.github.io/GN-gu_RemoteAssets/`（其它域名、镜像、网盘、群文件均非官方渠道）。

## 站点上的机器可读文件

| 文件 | 内容 |
|---|---|
| `library.json` | 库级字段：名称、官方声明、最低 Blender 版本、许可、资产数、分类、`api.v1` 索引及 SHA-256、`agent` 入口指针 |
| `agent-cards.json` | **从每个资产 .blend 自动导出的事实卡**：接口参数（key/标签/面板/类型/默认值/示例值/说明）、作者示例宿主与接线、示例场景设置、模拟/体积等节点特征、文档链接。`build_agent_cards.py` 生成，跟着资产文件更新 |
| `_v1/asset-index.json` → `_v1/assets-00000.json` | Blender 原生资产列表：资产名、分类、`.blend` 相对 URL 与 SHA-256、缩略图、许可 |
| `gn_remote.py` | 单文件可选助手（零第三方依赖）：下载校验、应用资产、生成演示渲染；也可只当参考实现 |
| `llms.txt` | 站点给 LLM 的索引（本页在它里面） |
| `docs` | 每个资产卡里的 `docs.url` 指向作者为该资产写的在线使用说明 |

资产 `.blend` 直接位于 `AssetsFiles/<名称>.blend`（中文名 URL 编码），下载后建议按 `sha256` 校验。

## `agent-cards.json` 字段

顶层：`schema`（`gn-gu-remote-asset-cards/1.0`）、`generated`、`library`（名称/官方地址/最低版本/资产数/索引哈希）、`assets[]`。

每个资产卡：

| 字段 | 含义 |
|---|---|
| `name` / `description` / `category` / `license` | 资产名、一句话描述、分类、许可 |
| `asset_url` / `sha256` / `size_bytes` | 相对官方地址的 `.blend` 路径、SHA-256、字节数 |
| `node_group` | 节点组名与节点特征：`simulation_zones`（模拟区数量）、`bake_nodes`、`points_to_volume_nodes`（输出体积）、`set_material_nodes`、`scene_time_nodes` 等 |
| `host.types` / `host.example_object` | 作者示例里该资产挂在哪种对象上（`MESH` / `CURVE` …）、示例对象名 |
| `example` | 示例宿主的变换/尺寸、`data_materials`（宿主数据上的材质槽，如曲线上的 `pa`、平面上的 `touch_electricity`）、网格/曲线属性（如 `curve.bevel_depth`） |
| `wiring` | 作者示例物体修改器里**实际接好的 ID 输入**：`{"Socket_9": {"label":"Material","kind":"material","name":"snow"}}`；`kind` 可为 `material/object/collection` |
| `unwired_id_inputs` | 示例里没有接值的 ID 输入（如烟雾的 `烟雾材质`）——是事实记录，不一定是必填 |
| `materials_in_file` / `collections_in_file` | 该 `.blend` 内可用的材质/集合名 |
| `scene` | 作者示例场景的设置：`frame_current`、`fps`、`frame_start/end`、`engine`、`view_transform`、是否有合成器及其节点组名、相机名、灯光列表（名/类型/能量/位姿） |
| `docs.url` | 从节点组「在线文档」输入读出的使用说明链接 |
| `inputs[]` | 全部输入接口：`key`（运行时标识）、`label`（界面名，可能重复）、`panel`（面板路径）、`type`（`float/int/bool/vector/color/string/menu/material/object/collection/geometry`）、`default`（界面默认值）、`example_value`（作者示例修改器里的值）、`description`、`min`/`max`、`role`（`param` 普通参数 / `geometry` 几何输入 / `doc` 在线文档） |
| `outputs[]` | 输出接口名与类型 |

注意：`label` 在同一资产里可能重复（例如 `生命周期` ×2、`随机缩放` ×3、`Material` ×3）；`key` 唯一但属于 Blender 自动编号（`Socket_5`），作者改节点树时可能变化。卡片随 `.blend` 自动重导，读到旧卡时以 `sha256` 对 `.blend` 校验为准。
如果某资产的在线说明文字与卡片/实际接口不一致（例如说明书提到的参数在线上 `.blend` 接口里不存在），以 `.blend` 实际接口与卡片为准——卡片是直接从线上 `.blend` 现读生成的。

## 实测过的 Blender 5.2 行为事实

以下都是在 Blender 5.2.0 LTS 上直接跑出来的观察（1–10 条为 2026-12-25，11–12 条为 2026-12-27 补充），供实现时参考：

1. **原生远程资产库只有 UI 资产浏览器入口**：`bpy` 里没有可编程的远程资产列表/下载接口（`bpy.ops.asset.library_refresh` 在无 UI 上下文时 poll 失败；`asset_download` 需要资产浏览器内部 relative identifier）。经 HTTP 读站点 JSON 索引 + 直接下载 `.blend` 是可用路径。
2. **安装给人类用的远程库**可用设置偏好脚本完成（见 `index.md` 的 `preferences.filepaths.asset_libraries` 片段，需 `use_online_access=True` 与 `bpy.ops.preferences.asset_library_add(type='REMOTE')`）。
3. **5.2 修改器参数 API**：在 `mod.properties.inputs.<key>.value` 读写；旧写法 `mod["Socket_5"]` 在 5.2 抛 `TypeError: this type doesn't support IDProperties`。枚举（Menu）输入存的是界面标签字符串（如 `"集合"` / `"物体"`）。
4. **追加节点组**：`bpy.data.libraries.load(path, link=False)` 里 `dt.node_groups = ["节点组名"]`，依赖的子节点组与材质会一起带进来；追加对象时，修改器引用的对象/集合（如闪电的目标球、雨的交互集合）也会随对象追加，但新对象/集合默认不挂在场景里，需要自己 link 到场景（否则不参与求值/渲染）。
5. **材质指针跨文件会丢**：在源 `.blend` 的接口默认值里有材质的输入，append 到别的文件后可能变成 `None`；作者示例修改器的接线以卡片 `wiring` 为准（来源就是 `.blend` 里的示例物体）。示例对象本身 append 时其修改器值与接线会保留。
6. **体积类材质输入可能未接**：例如 `烟雾模拟` 的 `烟雾材质` 示例里是 `None`，且该 `.blend` 里没有材质；此时需要的是带体积输出（Principled Volume / Volume Scatter 接到 Material Output 的 Volume）的材质。节点特征 `points_to_volume_nodes > 0` 是判断输出为体积的事实依据。
7. **模拟缓存**：`node_group.simulation_zones > 0` 的资产（烟雾 1、雨 2、闪电 3、3D火焰 2）含模拟区；一次性把 `scene.frame_set(目标帧)` 跳过去时，部分效果只呈现新生状态。逐帧 `frame_set` 从 `frame_start` 到目标帧会建立缓存（烟雾 90 帧约 5 秒）；烘焙也可行。该字段自 2026-12-27 起**递归统计子节点组里的嵌套模拟区**（此前只数主节点组顶层，`3D火焰` 曾漏报为 0、`雨模拟` 少计 1；见第 11 条）。
8. **曲线资产**：`粒子缕条` 的示例宿主是 `CURVE` 且 `bevel_depth=0`；给曲线设了 `bevel_depth > 0` 时实测该资产渲染无输出（全黑）。示例曲线数据上还挂了材质 `pa`。
9. **示例灯光/相机/合成器**：部分资产的 `.blend` 里带作者布光、相机与合成器节点组（`Compositor Nodes`）。跨文件追加合成器节点组后，组内 `Render Layers` 节点的 `scene` 会指向随文件带进来的另一个 Scene（无相机），需要把它改回当前场景再赋给 `scene.compositing_node_group`，否则渲染返回 `CANCELLED`（`Cannot render, no camera`）。`粒子缕条`、`闪电附着`、`3D火焰` 的示例用了合成器辉光；不启用合成器时它们仍能渲染，但观感更暗。
10. **示例场景参数**：作者示例的修改器值可能和接口默认值不同（如烟雾 `Density` 20 vs 默认 12、火焰/雨 `控制模式` 用 `操控器` 并带 `Position`、雨 `动画起始帧` 30）。卡片同时给了 `default` 与 `example_value`。
11. **模拟区可能藏在子节点组里（卡片自 2026-12-27 起已递归统计）**：`simulation_zones` 原先只数资产主节点组 `ng.nodes` 的顶层 `GeometryNodeSimulationInput`，不进子组，导致 `3D火焰` 曾被错标为 `0`、`雨模拟` 少计 1 个。现在 `build_agent_cards.py` 的 `count_simulation_zones()` 会递归所有子节点组（同组多次引用按多次计，带循环引用保护）：`3D火焰` 现为 **2**（子组 `粒子飘散系统` 火星粒子 1 个 + `烟雾模拟` 烟雾 1 个，各含一对 Simulation Input/Output），`雨模拟` 现为 **2**。也就是说 `3D火焰` 的火星/烟雾是**模拟**而非纯程序化：
    - 若你拿到的是 2026-12-25 生成的旧卡片（`generated: 2026-12-25`，`3D火焰` 仍写 `simulation_zones: 0`），以新卡为准；也可自己递归子组找 `GeometryNodeSimulationInput/Output` 复核。
    - 新卡片下 `gn_remote.make_demo` 的自动预热（`prewarm=None` 时看 `simulation_zones`）对 `3D火焰` 已会触发；`apply_asset` 默认仍不预热，要显式传 `prewarm=True` 或 `frame=...`。若跳到某一帧单帧出图，自己从 `scene.frame_start` 逐帧 `scene.frame_set(f)` 走到目标帧，或传上述参数。
12. **把资产追加进自己的工程后：只 `make_local()`，绝对不要手动删 `bpy.data.libraries`**：资产的子节点组可能带 `library` 指针（`3D火焰` 19 个子节点组里 13 个的库路径指向作者本机的 `...\Blender_Assets\Nodes\GemotryNodes\base_nodes.blend` 等，用户机上并不存在），追加后 `.blend` 里会留下 10–11 条 `bpy.data.libraries` 条目。
    - **不本地化不影响使用**：实测直接保存、重开，粒子照常运动、渲染正常，也不弹缺库警告。是否本地化只是"工程要不要可拷走/自包含"的取舍，不是功能要求。
    - 若要自包含：对带 `library` 的节点组循环做 `ID.make_local()`（`for _ in range(6): lg=[g for g in bpy.data.node_groups if g.library]; ...; g.make_local()`），直到没有 `g.library`。
    - **本地化之后（或追加之后）绝对不要手动 `bpy.data.libraries.remove(...)`**：实测 Blender 5.2.0 LTS + `3D火焰`，`make_local()` 本身无害；但只要手动删库条目，**保存后重开**火星粒子会全部冻在原地——当次会话还正常，重开后实例数量照常增长、尺寸照常缩小，但坐标逐帧不变；只删库不本地化更糟，保存/重开可能直接卡死。只 `make_local()`、不删库时，保存重开 Blender 会自动把空库条目清成 0（`bpy.data.libraries == []`、所有节点组 `library is None`），无需你动手清。
    - 已经手动删过库的工程在内存里救不回来，请重来一遍：重新追加资产（或重建工程）→ 只 `make_local()` → 不再碰 `bpy.data.libraries`。
    - 自检粒子/模拟是否真的在动：用 `depsgraph.object_instances` 过滤 `inst.is_instance and inst.parent.original == 宿主`，比较相邻两帧（如第 60/61 帧）的 `inst.matrix_world.translation` 是否变化。只看实例数量或缩放会误判——冻住时它们照样在变。

## `gn_remote.py` 可选助手

单文件，标准库 + `bpy`（只有应用/渲染函数需要 Blender）。可以从站点下载后放在任意目录，`import` 或命令行使用。所有公开函数返回纯 dict/list。

```python
import sys; sys.path.insert(0, "<gn_remote.py 所在目录>")
import gn_remote

gn_remote.get_library()                  # library.json
gn_remote.list_assets()                  # 7 个资产摘要（名称/宿主/关键特征/文档链接）
gn_remote.find_asset("积雪生成")          # 单张卡；支持名称、忽略大小写、唯一子串、序号
gn_remote.download_asset("积雪生成")       # 下载 + SHA-256 校验，返回本地 .blend 路径（带缓存）
gn_remote.install_remote_library()       # 把远程库加进当前 Blender 用户偏好（给资产浏览器用）
gn_remote.apply_asset("积雪生成", target=bpy.data.objects["Suzanne"], overrides={"积雪厚度": 0.2})
gn_remote.make_demo("积雪生成", "out.png")  # 用示例宿主/示例设置渲染一张演示图
```

- `apply_asset(asset, target=None, overrides=None, match_example_host=True, prewarm=False, frame=None)`：`target=None` 时追加作者示例物体（自带示例几何、参数与接线，返回 `object/modifier` 在 `_bpy` 键里）；给 `target` 时按 `host.types` 校验宿主、新建 Geometry Nodes 修改器、按 `wiring` 接材质/对象/集合。`overrides` 可用 `key` 或唯一 `label`（重名标签会提示改用 key）。返回值含 `params`、`changes`、`warnings`、`unset_id_inputs`、`created_materials`。
- `make_demo` 会向当前场景添加对象（不改动已有对象），默认尝试沿用作者示例相机（取景过小的资产自动改用自建取景）、作者示例灯光、合成器，`simulation_zones>0` 时自动逐帧预热；`use_example_camera=False` 可强制自建相机。
- 命令行：

```bash
python gn_remote.py list
python gn_remote.py cards 积雪生成
python gn_remote.py download 积雪生成 --out ./assets
blender -b --factory-startup --python gn_remote.py -- demo 积雪生成 --out snow.png
blender -b --python gn_remote.py -- install
```

助手只是把卡片里的事实包成函数；可以直接复制其中片段或忽略它。

## 许可

资产免费商用 · 禁止转售与再分发 · 素材全部自制。作者：几何节点咕（B站 <https://space.bilibili.com/3546836702857435>）。
