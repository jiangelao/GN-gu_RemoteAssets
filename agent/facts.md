<!-- 自动生成：build_agent_index.py · 源：agent/facts.json · 2026-12-28 · 勿手改 -->

# 通用行为事实（与具体资产无关）

> 每条带「类型」「适用范围」「实测」「触发」「正文」「自查」，行为随版本不同的还有「版本变体」。
> 先看下面的**版本速查**：你的 Blender 没在实测列表里 → 只信规则类，接口/行为类先跑「自查」再依赖。
> 资产级细节（哪个资产的坑、哪个参数怎么调）不在这里，在 `agent/assets/<名称>.md`。
> 机器可读源：`agent/facts.json`（字段 `kind` / `since` / `until` / `verified_on` / `variants`）。

## 版本速查

| 你的 Blender | 状态 | 这份文件怎么用 |
|---|---|---|
| 5.2.0 LTS | 已全量实测（2026-12-27） | 12 条全量在 5.2.0 LTS 实测 |
| 其他版本（未登记） | 未复验 | 只信「规则 / 数据语义」条；「接口 / 行为」条先跑该条「自查」；有「版本变体」时按你的版本选对应段，仍对不上就报告差异 |
| 低于 5.2 | 不支持 | 停：告诉用户 Blender 版本不够（`library.json.blender_version_min`） |

## 事实（按版本相关性排序：先规则 / 数据，后接口 / 行为）

- **F11 默认值 ≠ 示例值：复现作者效果用 example_value**
  - 类型：数据语义（不随版本变） · 适用范围：不限定 · 实测：5.2.0 LTS
  - 触发：要复现示例效果 / 调参前
  - 卡片 `inputs[]` 同时给了 `default`（界面默认值）与 `example_value`（作者示例修改器里的值），两者可能不同；复现示例用 `example_value`，从零搭用 `default` 更稳。
  - 自查：写参数前先看 `inputs[].example_value` 是否与 `default` 不同。
  - 实测版本：5.2.0 LTS
- **F12 文档与卡片冲突时，以 .blend 与卡片为准**
  - 类型：规则（不随版本变） · 适用范围：不限定 · 实测：不适用
  - 触发：在线文档说的参数在卡片/实际接口里不存在，或数值对不上
  - 卡片由 `build_agent_cards.py` 从线上 `.blend` 现读生成，`sha256` 与 `_v1` 资产列表一致；在线文档（`docs.url`）由作者手写，可能滞后。两者不一致时以 `.blend` 实际接口与卡片为准。
  - 自查：对 `.blend` 文件算 sha256 与卡片 `sha256` 比较；或看卡片 `generated` 日期。
- **F1 原生远程资产库只有 UI 入口，没有可编程的取资产接口**
  - 类型：接口（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：任何要由 Agent 列资产或下载资产的场景（默认走 HTTP，不走 bpy 原生库）
  - bpy 里没有可编程的远程资产列表/下载接口：`bpy.ops.asset.library_refresh` 在无 UI 上下文时 poll 失败，`asset_download` 需要资产浏览器内部的 relative identifier。可用路径：HTTP 读站点 `library.json` / `agent/index.json` / `agent/assets/<名称>.json`，直接下载 `asset_url` 指向的 `.blend` 并校验 `sha256`。
  - 自查：若怀疑新版本已提供原生接口：在无 UI 上下文试 `bpy.ops.asset.library_refresh()`；可用则可用原生接口，否则仍走 HTTP。
  - 实测版本：5.2.0 LTS
- **F2 给人类装远程库：用偏好设置脚本**
  - 类型：接口（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：用户想在 Blender 资产浏览器里看到本库（不是 Agent 取用）
  - 用 `bpy.context.preferences.filepaths.asset_libraries` + `prefs.system.use_online_access = True` + `bpy.ops.preferences.asset_library_add(type='REMOTE')` 写入 `remote_url`（即 `library.json.official_url`），再 `bpy.ops.wm.save_userpref()`；同一地址已配置过时不要重复添加。可抄的脚本在 `index.md`。
  - 自查：读 `preferences.filepaths.asset_libraries` 里是否已有 `remote_url == official_url` 的条目。
  - 实测版本：5.2.0 LTS
- **F3 修改器参数读写：mod.properties.inputs.<key>.value**
  - 类型：接口（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：给 Geometry Nodes 修改器写参数 / 读当前值
  - 在 `mod.properties.inputs.<key>.value` 读写（`<key>` 用卡片 `inputs[].key`，如 `Socket_5`）。旧写法 `mod["Socket_5"]` 会抛 `TypeError: this type doesn't support IDProperties`。枚举（menu）输入存的是界面标签字符串（如 `"集合"` / `"物体"`）。`label` 在同一资产里可能重复（看卡片 `duplicate_labels`），`key` 唯一但会随作者改节点树漂移；优先按 `key` 写，拿不准就先读 `mod.node_group.interface.items_tree` 对一遍。
  - 自查：`hasattr(mod, "properties") and hasattr(mod.properties, "inputs")`；遍历 `mod.node_group.interface.items_tree` 取 `SOCKET` 且 `in_out == 'INPUT'` 的 `identifier`。
  - 实测版本：5.2.0 LTS
- **F4 追加节点组：libraries.load 会带依赖，但追加的对象/集合不进场景**
  - 类型：接口（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：把资产用到自己的工程里（append）
  - `bpy.data.libraries.load(path, link=False)` 里指定 `dt.node_groups = [节点组名]`（节点组名看卡片 `node_group.name`），依赖的子节点组与材质会一起带进来。追加对象时，修改器引用的对象/集合（如目标球、交互集合）也会随对象追加，但新对象/集合默认不挂在场景里，需要自己 link 到场景（否则不参与求值/渲染）。
  - 自查：追加后检查 `bpy.context.scene.objects` 是否含新对象；缺则 `scene.collection.objects.link(obj)`。
  - 实测版本：5.2.0 LTS
- **F5 材质/对象引用跨文件会丢，以卡片 wiring 为准**
  - 类型：行为（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：append 到别的工程后材质槽为空、对象/集合输入为空
  - 源 `.blend` 接口默认值里的材质，append 到别的文件后可能变成 `None`；作者示例修改器实际接好的 ID 输入记在卡片 `wiring`（`kind` = `material/object/collection`，`name` 是 `.blend` 内可用的材质/对象/集合名，见 `materials_in_file` / `collections_in_file`）。示例对象整体 append 时其修改器值与接线会保留。`unwired_id_inputs` 只是示例里空着的 ID 输入，不一定是必填。
  - 自查：写参数前逐个检查 `wiring` 里的输入是否已指向非空 ID；空则从 `materials_in_file` / 场景里按 `name` 补。
  - 实测版本：5.2.0 LTS
- **F6 体积输出：可能需要自建体积材质**
  - 类型：行为（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：卡片 `node_group.points_to_volume_nodes > 0`，或 `unwired_id_inputs` 里有材质输入
  - `points_to_volume_nodes > 0` 表示输出是体积；此时需要的材质要带体积输出（Principled Volume / Volume Scatter 接到 Material Output 的 Volume 插口），普通表面材质不会显示成体积。若卡片 `wiring` 没给材质而 `unwired_id_inputs` 有材质输入，自己新建一个体积材质并接上。
  - 自查：查 `materials_in_file` 里有没有体积材质；没有就 `bpy.data.materials.new()` + 建节点。
  - 实测版本：5.2.0 LTS
- **F7 模拟区：要逐帧预热或烘焙，跳帧只得新生状态**
  - 类型：行为（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：卡片 `node_group.simulation_zones > 0`（含子组里的嵌套模拟区）
  - 含模拟区的资产一次性 `scene.frame_set(目标帧)` 跳过去，部分效果只呈现新生状态。逐帧 `frame_set` 从 `scene.frame_start` 走到目标帧会建立缓存（帧数多时较慢，可先看卡片 `scene.frame_start/frame_end`）；烘焙也可行。`gn_remote.apply_asset` 默认不预热，需传 `prewarm=True` 或 `frame=...`；`make_demo` 在 `simulation_zones > 0` 时自动预热。
  - 自查：连读相邻两帧的求值结果，确认模拟输出在变化（不是静止的新生帧）。
  - 实测版本：5.2.0 LTS
- **F8 合成器：Render Layers 的 scene 要改回当前场景**
  - 类型：接口（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：卡片 `scene.has_compositor` 为真，且渲染报 `CANCELLED`（`Cannot render, no camera`）
  - 部分资产的示例 `.blend` 带合成器节点组。跨文件追加后，组内 `Render Layers` 节点的 `scene` 会指向随文件带进来的另一个 Scene（无相机）；把它改回当前场景并指定当前视图层，再赋给 `scene.compositing_node_group`。不启用合成器也能渲染，但观感更暗（示例的辉光来自合成器）。
  - 自查：遍历 `scene.compositing_node_group.nodes` 里的 `CompositorNodeRLayers`，确认 `node.scene is bpy.context.scene`。
  - 实测版本：5.2.0 LTS
- **F9 曲线宿主：按卡片 example.curve 对齐（bevel_depth 等）**
  - 类型：行为（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：卡片 `host.types` 含 `CURVE`（曲线类资产）
  - 曲线类资产的示例宿主是曲线对象，示例曲线的 `dimensions` / `bevel_depth` / `bevel_resolution` / `fill_mode` / `resolution_u` / 曲线数据上的材质槽都记在卡片 `example.curve` 与 `example.data_materials`。给已有曲线应用时先按示例值对齐；实测有曲线资产在 `bevel_depth > 0` 时渲染无输出（全黑）。
  - 自查：对照 `example.curve` 逐项比当前曲线的 `data.bevel_depth` 等；必要时同时检查 `data.materials`。
  - 实测版本：5.2.0 LTS
- **F10 库条目：追加后只 make_local()，绝不手动删 bpy.data.libraries**
  - 类型：行为（按版本自查） · 适用范围：5.2+ · 实测：5.2.0 LTS
  - 触发：卡片 `node_group.external_library_refs > 0`，或要把工程做成可拷走的自包含文件
  - 资产的子节点组可能带 `library` 指针（指向作者本机的库路径，用户机上不存在）；追加后 `.blend` 里会留下若干 `bpy.data.libraries` 条目。**不本地化不影响使用**（保存、重开、渲染都正常）；要自包含就对带 `library` 的节点组循环 `ID.make_local()` 直到没有 `g.library`。**本地化之后（或追加之后）绝对不要手动 `bpy.data.libraries.remove(...)`**：手动删库条目，保存重开后模拟实例会冻在原地（当次会话正常），只删不本地化更糟，保存/重开可能直接卡死。只 `make_local()` 不删库时，保存重开 Blender 会自己把空库条目清成 0。已手动删过库的工程在内存里救不回来：重新追加 → 只 `make_local()` → 不再碰 `bpy.data.libraries`。
  - 自查：自检模拟/粒子是否真在动：用 `depsgraph.object_instances` 过滤 `inst.is_instance and inst.parent.original == 宿主`，比较相邻两帧（如第 60/61 帧）的 `inst.matrix_world.translation` 是否变化；只看实例数量或缩放会误判。
  - 实测版本：5.2.0 LTS
