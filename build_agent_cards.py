#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_agent_cards.py — 从资产 .blend 自动导出机器可读使用卡（每个资产一个 JSON）。

由 Blender 后台运行（需要 bpy）：

    blender -b --factory-startup --python build_agent_cards.py

输出：`agent/assets/<资产名>.json`（每个资产一张卡，schema = gn-gu-remote-asset-card/1.0）。
资产清单索引 `agent/index.json` 与用法页 `agent/assets/<资产名>.md` 由
`build_agent_index.py`（纯 Python，不需要 Blender）生成。

它不读任何人工维护的参数表：资产列表来自 `_v1/assets-*.json`（Blender 的
asset_listing 生成），接口/示例接线/场景事实全部从每个资产 .blend 现读现写。
新增资产只要进得了资产列表、文件里带作者示例物体（挂该资产节点组修改器），
就会自动出现在卡片里；缺示例物体等硬条件会直接退出非 0，让 publish.bat 停在上线前。

用法参数（可选，写在 `--` 后）：
    --repo <目录>        仓库目录，默认本脚本所在目录
    --out-dir <目录>     卡片输出目录（相对仓库），默认 agent/assets
    --no-write           只校验与打印摘要，不写文件
    --quiet              只打印最终一行结果

只读 .blend，不修改任何资产文件。
"""
import bpy
import json
import sys
import hashlib
from datetime import date
from pathlib import Path

SCHEMA = "gn-gu-remote-asset-card/1.0"
DEFAULT_OUT_DIR = "agent/assets"
ID_KINDS = {
    "NodeSocketMaterial": "material",
    "NodeSocketObject": "object",
    "NodeSocketCollection": "collection",
    "NodeSocketTexture": "texture",
    "NodeSocketImage": "image",
    "NodeSocketGeometry": "geometry",
}
TYPES = {
    "NodeSocketFloat": "float",
    "NodeSocketInt": "int",
    "NodeSocketBool": "bool",
    "NodeSocketVector": "vector",
    "NodeSocketColor": "color",
    "NodeSocketString": "string",
    "NodeSocketMenu": "menu",
    "NodeSocketMaterial": "material",
    "NodeSocketObject": "object",
    "NodeSocketCollection": "collection",
    "NodeSocketTexture": "texture",
    "NodeSocketImage": "image",
    "NodeSocketGeometry": "geometry",
    "NodeSocketRotation": "vector",
}


def parse_args():
    argv = sys.argv
    rest = argv[argv.index("--") + 1:] if "--" in argv else []
    opts = {"repo": None, "out_dir": DEFAULT_OUT_DIR, "write": True, "quiet": False}
    i = 0
    while i < len(rest):
        a = rest[i]
        if a == "--repo" and i + 1 < len(rest):
            opts["repo"] = rest[i + 1]; i += 2
        elif a == "--out-dir" and i + 1 < len(rest):
            opts["out_dir"] = rest[i + 1]; i += 2
        elif a == "--no-write":
            opts["write"] = False; i += 1
        elif a == "--quiet":
            opts["quiet"] = True; i += 1
        else:
            i += 1
    return opts


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def count_simulation_zones(tree, _memo=None, _stack=None):
    """递归统计节点组及其子节点组里的模拟区数量（每个 GeometryNodeSimulationInput 记 1 个）。

    只数资产主节点组的顶层节点会漏掉藏在子节点组里的嵌套模拟区：例如 `3D火焰`
    的主组里没有模拟节点，但子组 `粒子飘散系统`（火星粒子）与 `烟雾模拟`（烟雾）
    各含 1 个（2026-12-27 起改为递归统计）。同一子组被引用多次按多次计；带循环
    引用保护，按节点组名做记忆化。
    """
    if tree is None:
        return 0
    if _memo is None:
        _memo = {}
    if tree.name in _memo:
        return _memo[tree.name]
    if _stack is None:
        _stack = set()
    if tree.name in _stack:
        return 0
    _stack.add(tree.name)
    total = sum(1 for n in tree.nodes if n.bl_idname == "GeometryNodeSimulationInput")
    for n in tree.nodes:
        sub = getattr(n, "node_tree", None)
        if sub is not None and sub is not tree:
            total += count_simulation_zones(sub, _memo, _stack)
    _stack.discard(tree.name)
    _memo[tree.name] = total
    return total


def reachable_groups(tree):
    """从资产主节点组出发，收集所有能通过节点引用到达的子节点组（按名字去重，含主组自身）。"""
    seen = {}
    stack = [tree]
    while stack:
        t = stack.pop()
        if t is None or t.name in seen:
            continue
        seen[t.name] = t
        for n in t.nodes:
            sub = getattr(n, "node_tree", None)
            if sub is not None and sub is not t and sub.name not in seen:
                stack.append(sub)
    return list(seen.values())


def duplicate_labels(inputs):
    """同一资产里重复出现的界面标签（label 可重复，key 唯一）。"""
    from collections import Counter
    c = Counter(x["label"] for x in inputs if x.get("label"))
    return {k: v for k, v in c.items() if v > 1}


def safe_asset_filename(name):
    bad = set('/\\:*?"<>|\n\r\t')
    if not name or any(ch in bad for ch in name) or name.strip() != name:
        raise ValueError(f"资产名不能用作文件名：{name!r}")
    return name


def jsonable(v):
    if v is None or isinstance(v, (bool, int, float, str)):
        if isinstance(v, float):
            if v != v or v in (float("inf"), float("-inf")):
                return None
        return v
    if isinstance(v, bpy.types.ID):
        return {"kind": v.bl_rna.identifier.lower(), "name": v.name}
    if hasattr(v, "__len__"):
        try:
            return [jsonable(x) for x in v]
        except Exception:
            pass
    return str(v)[:200]


def panel_path(sock):
    """接口项所在的面板链（去掉根空名）。"""
    out = []
    cur = getattr(sock, "parent", None)
    while cur is not None and getattr(cur, "item_type", None) in ("PANEL", None):
        name = getattr(cur, "name", "")
        if name:
            out.append(name)
        cur = getattr(cur, "parent", None)
        if getattr(cur, "item_type", None) != "PANEL" and not getattr(cur, "parent", None):
            break
    return list(reversed(out))


def socket_panel_path(sock):
    """父链只沿 PANEL 向上，直到根。"""
    out = []
    cur = getattr(sock, "parent", None)
    seen = set()
    while cur is not None:
        try:
            ident = cur.as_pointer()
        except Exception:
            break
        if ident in seen:
            break
        seen.add(ident)
        if getattr(cur, "item_type", None) == "PANEL" and getattr(cur, "name", ""):
            out.append(cur.name)
        cur = getattr(cur, "parent", None)
    return list(reversed(out))


def serialize_id_value(v):
    if isinstance(v, bpy.types.ID):
        return v.name
    return v if v is None or isinstance(v, (bool, int, float, str)) or v is None else jsonable(v)


def _norm(v):
    """把 ID / vector / 标量统一成 JSON 值；ID 取 name（材质、对象、集合等）。"""
    if isinstance(v, bpy.types.ID):
        return v.name
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if hasattr(v, "__len__"):
        try:
            return [_norm(x) for x in v]
        except Exception:
            pass
    return str(v)[:200]


def extract_for_asset(asset_entry, group_name, blend_path):
    """在当前已打开的 blend（bpy.data）里抽取一个资产的卡。"""
    ng = None
    if group_name:
        ng = bpy.data.node_groups.get(group_name)
    if ng is None:
        # 退而求其次：找同名/唯一带 asset_data 的节点组
        cand = [g for g in bpy.data.node_groups if g.asset_data is not None]
        ng = next((g for g in cand if g.name == asset_entry["name"]), cand[0] if len(cand) == 1 else None)
    if ng is None:
        raise RuntimeError(f"找不到资产节点组 {asset_entry['name']!r}")

    # 示例宿主：带该节点组修改器的对象
    example_obj, example_mod = None, None
    for o in bpy.data.objects:
        for m in o.modifiers:
            if m.type == "NODES" and m.node_group == ng:
                example_obj, example_mod = o, m
                break
        if example_obj is not None:
            break

    # 节点特征
    node_types = [n.bl_idname for n in ng.nodes]
    groups = reachable_groups(ng)
    features = {
        "total_nodes": len(ng.nodes),
        "simulation_zones": count_simulation_zones(ng),
        "subgroups": max(0, len(groups) - 1),
        # 可达子组里带 .library 指针（指向作者本机路径）的个数：>0 时追加进别的工程会留下库条目，
        # 对应通用事实 F10「只 make_local()，绝不手动删 bpy.data.libraries」。
        "external_library_refs": sum(1 for g in groups if getattr(g, "library", None) is not None),
        "bake_nodes": node_types.count("GeometryNodeBake"),
        "points_to_volume_nodes": node_types.count("GeometryNodePointsToVolume"),
        "set_material_nodes": node_types.count("GeometryNodeSetMaterial"),
        "scene_time_nodes": node_types.count("GeometryNodeInputSceneTime"),
        "resample_curve_nodes": node_types.count("GeometryNodeResampleCurve"),
        "sample_curve_nodes": node_types.count("GeometryNodeSampleCurve"),
    }

    # 示例修改器上的实际值（作者示例接线）
    mod_values = {}
    if example_mod is not None:
        try:
            ins = example_mod.properties.inputs
            for it in ng.interface.items_tree:
                if it.item_type == "SOCKET" and it.in_out == "INPUT":
                    x = getattr(ins, it.identifier, None)
                    if x is not None:
                        mod_values[it.identifier] = getattr(x, "value", None)
        except Exception as e:
            raise RuntimeError(f"读取示例修改器参数失败：{e!r}")

    inputs, outputs, wiring = [], [], {}
    docs_url = None
    unwired_id_inputs = []
    for it in ng.interface.items_tree:
        if it.item_type != "SOCKET":
            continue
        st = getattr(it, "socket_type", "")
        t = TYPES.get(st, st.replace("NodeSocket", "").lower() or "unknown")
        if it.in_out == "OUTPUT":
            outputs.append({"label": it.name, "key": it.identifier, "type": t})
            continue
        default = _norm(getattr(it, "default_value", None))
        ex_val = _norm(mod_values.get(it.identifier)) if example_mod is not None else None
        row = {
            "key": it.identifier,
            "label": it.name,
            "type": t,
            "socket_type": st,
            "panel": " / ".join(socket_panel_path(it)),
            "description": getattr(it, "description", "") or "",
            "default": default,
            "example_value": ex_val,
        }
        for a_src, a_dst in (("min_value", "min"), ("max_value", "max")):
            if hasattr(it, a_src):
                try:
                    v = getattr(it, a_src)
                    if isinstance(v, (int, float)) and abs(v) < 1e30:
                        row[a_dst] = v
                except Exception:
                    pass
        if st == "NodeSocketMenu":
            row["menu"] = True
        if t == "geometry":
            row["role"] = "geometry"
        elif it.name == "在线文档" or (isinstance(default, str) and default.startswith("http")):
            row["role"] = "doc"
            if docs_url is None and isinstance(default, str) and default.startswith("http"):
                docs_url = default
        else:
            row["role"] = "param"
        # 记录示例里的 ID 接线
        if t in ("material", "object", "collection", "texture", "image") and isinstance(ex_val, str):
            w = {"key": it.identifier, "label": it.name, "kind": t, "name": ex_val}
            if t == "object":
                tgt = bpy.data.objects.get(ex_val)
                if tgt is not None:
                    w["target_type"] = tgt.type
            elif t == "collection":
                col = bpy.data.collections.get(ex_val)
                if col is not None:
                    w["objects"] = [o.name for o in col.objects]
            wiring[it.identifier] = w
        # 示例中为空的 ID 输入（仅记录事实）
        if t in ("material", "object", "collection") and ex_val is None:
            unwired_id_inputs.append({"key": it.identifier, "label": it.name, "kind": t})
        inputs.append(row)

    example = None
    host_types = []
    if example_obj is not None:
        host_types = [example_obj.type]
        data_mats = []
        if getattr(example_obj, "data", None) is not None and hasattr(example_obj.data, "materials"):
            data_mats = [m.name if m else None for m in example_obj.data.materials]
        ex = {
            "object": example_obj.name,
            "type": example_obj.type,
            "location": [round(v, 4) for v in example_obj.location],
            "scale": [round(v, 4) for v in example_obj.scale],
            "rotation_euler": [round(v, 4) for v in example_obj.rotation_euler],
            "dimensions": [round(v, 4) for v in example_obj.dimensions],
            "data_name": getattr(getattr(example_obj, "data", None), "name", None),
            "data_materials": data_mats,
            "modifier": example_mod.name if example_mod is not None else None,
        }
        if example_obj.type == "CURVE" and example_obj.data is not None:
            d = example_obj.data
            ex["curve"] = {
                "dimensions": d.dimensions,
                "bevel_depth": round(d.bevel_depth, 6),
                "bevel_resolution": d.bevel_resolution,
                "fill_mode": d.fill_mode,
                "splines": len(d.splines),
                "resolution_u": d.resolution_u,
            }
        if example_obj.type == "MESH" and example_obj.data is not None:
            ex["mesh"] = {
                "vertices": len(example_obj.data.vertices),
                "polygons": len(example_obj.data.polygons),
            }
        example = ex

    sc = bpy.context.scene
    scene_info = {
        "frame_current": sc.frame_current,
        "frame_start": sc.frame_start,
        "frame_end": sc.frame_end,
        "fps": sc.render.fps,
        "engine": sc.render.engine,
        "view_transform": sc.view_settings.view_transform,
        "resolution": [sc.render.resolution_x, sc.render.resolution_y],
        "camera": sc.camera.name if sc.camera else None,
        "has_compositor": bool(getattr(sc, "compositing_node_group", None)),
        "compositor_group": getattr(getattr(sc, "compositing_node_group", None), "name", None),
        "lights": [
            {
                "name": o.name,
                "type": o.data.type,
                "energy": o.data.energy,
                "location": [round(v, 4) for v in o.location],
                "rotation_euler": [round(v, 4) for v in o.rotation_euler],
            }
            for o in bpy.data.objects if o.type == "LIGHT"
        ],
    }

    card = {
        "name": asset_entry["name"],
        "description": (asset_entry.get("meta") or {}).get("description", ""),
        "asset_file": asset_entry["files"][0],
        "id_type": asset_entry.get("id_type", "NODETREE"),
        "blender_min": (asset_entry.get("bl_versions") or {}).get("min"),
        "thumbnail_url": (asset_entry.get("thumbnail") or {}).get("url"),
        "license": (asset_entry.get("meta") or {}).get("license", ""),
        "node_group": {"name": ng.name, **features},
        "docs": {"url": docs_url} if docs_url else None,
        "host": {"types": host_types, "example_object": example_obj.name if example_obj else None},
        "example": example,
        "wiring": wiring,
        "unwired_id_inputs": unwired_id_inputs,
        "materials_in_file": [m.name for m in bpy.data.materials],
        "collections_in_file": [c.name for c in bpy.data.collections],
        "scene": scene_info,
        "inputs": inputs,
        "outputs": outputs,
        "duplicate_labels": duplicate_labels(inputs),
        "usage_page": f"agent/assets/{asset_entry['name']}.md",
        # 导出这张卡所用的 Blender 版本（字段形状受版本影响；换版本重导后这里会变）
        "extracted_with": bpy.app.version_string,
    }
    return card


def main():
    opts = parse_args()
    repo = Path(opts["repo"]).resolve() if opts["repo"] else Path(__file__).resolve().parent
    if not repo.exists():
        print(f"[FAIL] repo not found: {repo}")
        sys.exit(1)

    idx_path = repo / "_v1" / "asset-index.json"
    if not idx_path.exists():
        print(f"[FAIL] missing {idx_path} — 先跑 generateList（asset_listing generate）")
        sys.exit(1)
    idx = json.loads(idx_path.read_text("utf-8"))
    pages = idx.get("pages") or []
    if not pages:
        print("[FAIL] asset-index.json 没有 pages"); sys.exit(1)
    page = json.loads((repo / pages[0]["url"]).read_text("utf-8"))
    assets = page.get("assets") or []
    files = {f["path"]: f for f in (page.get("files") or [])}
    if not assets:
        print("[FAIL] 资产列表为空"); sys.exit(1)

    # catalog uuid -> 分类名
    cat_name = {}
    for c in idx.get("catalogs", []):
        p = c.get("path", "")
        if "/" in p:
            cat_name[c["uuids"][0]] = p.split("/")[-1]

    lib_meta = {}
    lp = repo / "library.json"
    if lp.exists():
        lib_meta = json.loads(lp.read_text("utf-8"))

    cards, fatal, warns = [], [], []
    for a in assets:
        try:
            safe_asset_filename(a["name"])
        except ValueError as e:
            fatal.append(str(e))
            continue
        rel = a["files"][0]
        fpath = repo / rel
        if not fpath.exists():
            fatal.append(f"{a['name']}: 文件不存在 {rel}")
            continue
        meta_files = files.get(rel)
        if meta_files and meta_files.get("hash"):
            expect = meta_files["hash"].split(":")[-1].lower()
            got = sha256_file(fpath)
            if got != expect:
                fatal.append(f"{a['name']}: 文件哈希与资产列表不一致（{got[:10]}… != {expect[:10]}…）")
        try:
            bpy.ops.wm.open_mainfile(filepath=str(fpath))
            card = extract_for_asset(a, None, fpath)
        except Exception as e:
            fatal.append(f"{a['name']}: 读取失败 {e!r}")
            continue

        if not card["host"]["types"] or not card["example"]:
            fatal.append(f"{a['name']}: 没有找到挂着该节点组的示例物体（host.example_object 为空）——"
                         f"Agent 无法得知该资产适用于哪种宿主对象、示例材质/对象怎么接")
        elif card["host"]["types"][0] not in ("MESH", "CURVE", "SURFACE", "FONT", "POINTCLOUD", "VOLUME", "CURVES"):
            warns.append(f"{a['name']}: 示例宿主类型为 {card['host']['types'][0]}，gn_remote 的通用宿主检查可能不覆盖")
        if not card["docs"]:
            warns.append(f"{a['name']}: 未在接口里找到“在线文档”链接（docs 为空）")
        if card["unwired_id_inputs"]:
            labels = ", ".join(f"{x['label']}({x['kind']})" for x in card["unwired_id_inputs"])
            warns.append(f"{a['name']}: 示例里未接的 ID 输入: {labels}")

        # 合并索引里的 URL/分类/哈希
        fu = files.get(rel, {})
        card["asset_url"] = fu.get("url", rel)
        card["size_bytes"] = fu.get("size_in_bytes", fpath.stat().st_size)
        card["sha256"] = fu.get("hash", "SHA256:" + sha256_file(fpath)).split(":")[-1].lower()
        cid = (a.get("meta") or {}).get("catalog_id")
        card["category"] = cat_name.get(cid, "")
        cards.append(card)

    vers = [a.get("bl_versions", {}).get("min") for a in assets if a.get("bl_versions", {}).get("min")]
    if vers:
        min_ver = max(vers, key=lambda v: tuple(int(t) for t in v.split(".")))
    else:
        min_ver = lib_meta.get("blender_version_min") or ""
    if not min_ver:
        fatal.append("读不到最低 Blender 版本（资产列表 bl_versions 与 library.json.blender_version_min 都为空）")

    lib_header = {
        "name": lib_meta.get("name", "几何节点咕的远程资产库"),
        "official_url": lib_meta.get("official_url", "https://jiangelao.github.io/GN-gu_RemoteAssets/"),
        "official_statement": lib_meta.get("official_statement", ""),
        "blender_min": min_ver,
        "license": lib_meta.get("license", ""),
    }
    about = (
        "Facts extracted automatically from the asset's .blend by build_agent_cards.py. "
        "inputs[].key is the live socket identifier used by modifier.properties.inputs "
        "(the Blender version these facts were verified on is recorded in library.json agent.facts_verified_on); "
        "labels can repeat, keys do not (see duplicate_labels). example.wiring / inputs[].example_value come "
        "from the author's example object in the asset file. docs.url is the asset's own 在线文档 link. "
        "notes (hand-written) are merged in by build_agent_index.py; usage_page is the human-readable page."
    )
    generated = date.today().isoformat()

    if not opts["quiet"]:
        print(f"[cards] {len(cards)} assets · schema {SCHEMA}")
        for c in cards:
            feat = c["node_group"]
            print(f"  - {c['name']}: host={c['host']['types'] or '?'} inputs={len(c['inputs'])} "
                  f"wiring={len(c['wiring'])} sim={feat['simulation_zones']} vol={feat['points_to_volume_nodes']} "
                  f"subgroups={feat['subgroups']} librefs={feat['external_library_refs']} "
                  f"docs={'yes' if c['docs'] else 'no'}")
        for w in warns:
            print("  [warn] " + w)
        for f in fatal:
            print("  [FAIL] " + f)

    if fatal:
        print(f"[FAIL] {len(fatal)} 项硬条件未满足，未写卡片")
        sys.exit(1)

    if opts["write"]:
        out_dir = repo / opts["out_dir"]
        out_dir.mkdir(parents=True, exist_ok=True)
        for c in cards:
            doc = {"schema": SCHEMA, "generated": generated, "library": lib_header, "about": about}
            doc.update(c)
            outp = out_dir / (safe_asset_filename(c["name"]) + ".json")
            outp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        # 清掉已不在资产列表里的旧卡（资产被删/改名后遗留）
        keep = {safe_asset_filename(c["name"]) + ".json" for c in cards}
        for old in out_dir.glob("*.json"):
            if old.name not in keep:
                old.unlink()
                if not opts["quiet"]:
                    print(f"  [removed stale] {opts['out_dir']}/{old.name}")
        if not opts["quiet"]:
            print(f"[ok] wrote {len(cards)} cards -> {opts['out_dir']}/")
    else:
        print("[dry-run] --no-write，不写文件")


if __name__ == "__main__":
    main()
