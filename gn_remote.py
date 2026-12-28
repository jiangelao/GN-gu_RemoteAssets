#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""gn_remote.py — 几何节点咕远程资产库的通用取用助手（单文件，零第三方依赖）。

它只是「可选工具」：机器可读事实来源是站点上的 `agent/index.json`（资产索引）与
`agent/assets/<名称>.json`（单资产机器卡，由 .blend 自动导出）；本文件把其中重复的
机械动作（下载校验、追加节点组、接示例材质/对象、模拟预热、出预览图）包成函数，
方便任何能跑 Python / Blender 的 Agent 或脚本调用。
不强制任何使用方式，可整份复制、只抄其中一段，或完全不用它。

两种用法
--------
1) 在 Blender 的 Python 环境里（交互控制台 / MCP execute_code / 自己的脚本）：

    import sys; sys.path.insert(0, r"<本文件所在目录>")
    import gn_remote
    gn_remote.list_assets()
    r = gn_remote.apply_asset("积雪生成", target=bpy.data.objects["Suzanne"])
    r = gn_remote.make_demo("积雪生成", "snow.png")

2) 命令行（不需要先把文件放进 Blender；只有 apply/demo 才需要 Blender）：

    python gn_remote.py list
    python gn_remote.py cards 积雪生成
    python gn_remote.py download 积雪生成 --out ./assets
    blender -b --factory-startup --python gn_remote.py -- demo 积雪生成 --out snow.png
    blender -b --python gn_remote.py -- install        # 把远程库装进当前用户偏好（给资产浏览器用）

公开函数返回纯 dict / list（方便直接 json.dumps）。
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

__version__ = "1.1.0"

BASE_URL = (os.environ.get("GN_REMOTE_BASE") or "https://jiangelao.github.io/GN-gu_RemoteAssets/").rstrip("/") + "/"
LIBRARY_URL = BASE_URL + "library.json"
INDEX_URL = BASE_URL + "agent/index.json"
USER_AGENT = "gn-remote-helper/" + __version__

try:
    import bpy  # type: ignore
    from mathutils import Vector  # type: ignore
except Exception:  # 纯 Python 环境（只 list/download 时可用）
    bpy = None
    Vector = None

_cache = {}


# ----------------------------------------------------------------------------
# HTTP / 数据读取
# ----------------------------------------------------------------------------
def _http_get(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _get_json(url, refresh=False):
    if not refresh and url in _cache:
        return _cache[url]
    data = json.loads(_http_get(url).decode("utf-8"))
    _cache[url] = data
    return data


def _abs_url(rel):
    if not rel:
        return rel
    if rel.startswith("http://") or rel.startswith("https://"):
        return rel
    # 资产名含中文：路径必须 percent-encode，否则 urllib 在 HTTP 下会抛 UnicodeEncodeError
    return BASE_URL + urllib.parse.quote(rel.lstrip("/"), safe="/")


def get_library(refresh=False):
    """站点 library.json 的全部字段。"""
    return _get_json(LIBRARY_URL, refresh=refresh)


def get_index(refresh=False):
    """agent/index.json：资产索引（每资产一行摘要 + card/usage 相对路径）。"""
    return _get_json(INDEX_URL, refresh=refresh)


def _index_entry(asset):
    """把名称 / 序号 / 索引条目 / 机器卡 统一成一条索引条目。"""
    entries = get_index().get("assets", [])
    if isinstance(asset, int):
        return entries[asset]
    if isinstance(asset, dict) and "name" in asset and ("card" in asset or "inputs" in asset):
        if "card" in asset:
            return asset
        # 已经是机器卡：回到索引里找同名条目
        for e in entries:
            if e["name"] == asset["name"]:
                return e
    s = str(asset).strip()
    for e in entries:
        if e["name"] == s:
            return e
    low = s.casefold()
    for e in entries:
        if e["name"].casefold() == low:
            return e
    hits = [e for e in entries
            if low in e["name"].casefold()
            or low in (e.get("summary") or "").casefold()
            or any(low in str(t).casefold() for t in (e.get("tags") or []))]
    names = "、".join(e["name"] for e in entries)
    if len(hits) == 1:
        return hits[0]
    if hits:
        raise ValueError(f"“{asset}” 匹配到多个资产：{'、'.join(e['name'] for e in hits)}；可用名称：{names}")
    raise ValueError(f"找不到资产 “{asset}”；可用名称：{names}")


def get_card(asset, refresh=False):
    """单资产机器卡（agent/assets/<名称>.json）；asset 可为名称、序号、索引条目或机器卡本身。"""
    if isinstance(asset, dict) and "inputs" in asset and "node_group" in asset:
        return asset
    entry = _index_entry(asset)
    return _get_json(_abs_url(entry["card"]), refresh=refresh)


def list_assets():
    """资产摘要列表（来自 agent/index.json：名称、一句话、分类、标签、宿主类型、是否模拟/体积、卡与用法页 URL）。"""
    idx = get_index()
    out = []
    for e in idx.get("assets", []):
        out.append({
            "name": e["name"],
            "summary": e.get("summary", ""),
            "category": e.get("category", ""),
            "tags": e.get("tags", []),
            "host_types": e.get("host_types", []),
            "simulation": e.get("simulation", False),
            "volume": e.get("volume", False),
            "card": _abs_url(e.get("card", "")),
            "usage": _abs_url(e.get("usage", "")),
        })
    return out


def find_asset(asset):
    """按名称（精确、忽略大小写、唯一子串 / 标签）或序号取一张资产机器卡（agent/assets/<名称>.json）。"""
    return get_card(asset)


def _numeric_version(v):
    """把 '5.2.0 LTS' / '5.2' / '5.2.0' 统一成 (5, 2, 0) 这种可比较的元组。"""
    parts = []
    for p in str(v).split("."):
        m = "".join(ch for ch in p if ch.isdigit())
        parts.append(int(m) if m else 0)
        if len(parts) == 3:
            break
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts)


def check_blender():
    """对比当前 Blender 与 library.json：{ok, current, required, verified_on, verified, hint}。

    - ok：当前版本 >= blender_version_min
    - verified：当前版本在 facts_verified_on（已实测过通用事实的版本）里
    - 不在里面 → hint 提示先读 agent/facts.md 的版本速查、逐条跑自查
    - 不在 Blender 里时 current/ok/verified 为 None
    - 测试用：环境变量 GN_REMOTE_FAKE_VERSION 可覆盖 current（如 5.3.0）
    """
    lib = get_library()
    req = str(lib.get("blender_version_min", ""))
    verified_on = list((lib.get("agent") or {}).get("facts_verified_on") or [])
    if os.environ.get("GN_REMOTE_FAKE_VERSION"):
        cur = os.environ["GN_REMOTE_FAKE_VERSION"].strip()
    else:
        cur = ".".join(str(x) for x in bpy.app.version[:3]) if bpy is not None else None
    ok = None
    verified = None
    hint = ""
    if cur and req:
        ok = _numeric_version(cur) >= _numeric_version(req)
        verified = any(_numeric_version(cur) == _numeric_version(v) for v in verified_on)
        if not ok:
            hint = f"当前 Blender {cur} 低于最低版本 {req}：停，告诉用户先升级 Blender（见 library.json.blender_version_min）。"
        elif not verified:
            hint = (f"当前 Blender {cur} 不在已实测列表 {verified_on or '（空）'} 里："
                    "只信 agent/facts.md 里的规则/数据类条目；接口/行为类条目先跑该条「自查」，"
                    "有「版本变体」时按你的版本选对应段，仍对不上就报告差异。")
    return {"ok": ok, "current": cur, "required": req,
            "verified_on": verified_on, "verified": verified, "hint": hint}


def _inputs_api(mod):
    """取 mod.properties.inputs；拿不到时抛结构化错误（指向 agent/facts.md 的 F3 与版本速查）。"""
    props = getattr(mod, "properties", None)
    ins = getattr(props, "inputs", None) if props is not None else None
    if ins is None:
        raise RuntimeError(
            "当前 Blender 的修改器参数接口不是 mod.properties.inputs（本助手按实测版接口写）。"
            "先读 agent/facts.md 的「版本速查」与 F3（或用 mod.node_group.interface.items_tree 自查）；"
            "若接口已变，请按 F3 更新 gn_remote.py。"
        )
    return ins


# ----------------------------------------------------------------------------
# 下载（带 SHA-256 校验 + 本地缓存）
# ----------------------------------------------------------------------------
def cache_dir():
    env = os.environ.get("GN_REMOTE_CACHE")
    p = Path(env) if env else Path(tempfile.gettempdir()) / "gn_remote_cache"
    p.mkdir(parents=True, exist_ok=True)
    return p


def download_asset(asset, dest_dir=None):
    """下载资产 .blend 并校验 SHA-256；返回本地路径。同一版本命中缓存不重复下载。"""
    card = find_asset(asset)
    sha = card["sha256"]
    d = Path(dest_dir) if dest_dir else cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{sha[:16]}.blend"
    if path.exists() and path.stat().st_size == card.get("size_bytes", -1):
        h = hashlib.sha256(path.read_bytes()).hexdigest()
        if h == sha:
            return str(path)
    url = BASE_URL + card["asset_url"]
    raw = _http_get(url, timeout=120)
    h = hashlib.sha256(raw).hexdigest()
    if h != sha:
        raise RuntimeError(f"下载校验失败：{card['name']} sha256 {h[:12]}… != 卡片 {sha[:12]}…（{url}）")
    tmp = path.with_suffix(".part")
    tmp.write_bytes(raw)
    os.replace(tmp, path)
    return str(path)


# ----------------------------------------------------------------------------
# 给人类用户：把远程库装进 Blender 偏好（和 index.md 里那段脚本等价，幂等）
# ----------------------------------------------------------------------------
def install_remote_library(name="几何节点咕"):
    """把官方远程库加进当前 Blender 用户偏好（已配置过不会重复添加）。返回安装结果。"""
    if bpy is None:
        raise RuntimeError("install_remote_library 需要在 Blender 的 Python 环境里运行")
    prefs = bpy.context.preferences
    pf = prefs.filepaths
    prefs.system.use_online_access = True
    lib = next((l for l in pf.asset_libraries if getattr(l, "remote_url", "") == BASE_URL), None)
    added = False
    if lib is None:
        bpy.ops.preferences.asset_library_add(type="REMOTE")
        lib = pf.asset_libraries[-1]
        lib.remote_url = BASE_URL
        added = True
    lib.name = name
    bpy.ops.wm.save_userpref()
    return {"added": added, "name": lib.name, "remote_url": lib.remote_url, "path": lib.path,
            "online_access": bool(prefs.system.use_online_access)}


# ----------------------------------------------------------------------------
# 通用小工具（bpy 环境）
# ----------------------------------------------------------------------------
def _need_bpy():
    if bpy is None:
        raise RuntimeError("这个函数需要在 Blender 的 Python 环境里运行（bpy 不可用）")


def _plain(v):
    """把 bpy ID / 向量等转成可 JSON 序列化的值。"""
    if v is None or isinstance(v, (bool, int, float, str)):
        return v
    if bpy is not None and isinstance(v, bpy.types.ID):
        return v.name
    if hasattr(v, "__len__"):
        try:
            return [_plain(x) for x in v]
        except Exception:
            pass
    return str(v)


def _strip_private(d):
    if isinstance(d, dict):
        return {k: _strip_private(v) for k, v in d.items() if not str(k).startswith("_")}
    if isinstance(d, list):
        return [_strip_private(x) for x in d]
    return d


def _append(path, kind, names):
    with bpy.data.libraries.load(str(path), link=False) as (df, dt):
        setattr(dt, kind, list(names))


def _link_new(objs_before, cols_before):
    """把刚 append 进来、还没挂到任何场景里的对象 / 集合挂进当前场景。"""
    scene = bpy.context.scene
    linked = []
    for o in list(bpy.data.objects):
        if o.name in objs_before:
            continue
        if len(o.users_collection) == 0:
            try:
                scene.collection.objects.link(o)
                linked.append(o.name)
            except Exception:
                pass
    for c in list(bpy.data.collections):
        if c.name in cols_before:
            continue
        in_scene = any(c.name in sc.collection.children for sc in bpy.data.scenes)
        if not in_scene:
            try:
                scene.collection.children.link(c)
                linked.append("collection:" + c.name)
            except Exception:
                pass
    return linked


def _ensure_id(path, kind, name):
    """确保 bpy.data 里有这个 ID；没有就从资产 blend 追加。返回该 ID 或 None。"""
    coll = {"material": bpy.data.materials, "object": bpy.data.objects,
            "collection": bpy.data.collections}.get(kind)
    if coll is None:
        return None
    got = coll.get(name)
    if got is not None:
        return got
    before = {x.name for x in coll}
    objs_before = {o.name for o in bpy.data.objects}
    cols_before = {c.name for c in bpy.data.collections}
    try:
        _append(path, kind + "s", [name])
    except Exception:
        return None
    if kind == "object":
        _link_new(objs_before, cols_before)
    elif kind == "collection":
        _link_new(objs_before, cols_before)
    got = coll.get(name)
    if got is None:
        # append 时可能因重名被改名（如 Cube -> Cube.001）
        new = [x for x in coll if x.name not in before]
        got = new[0] if new else None
    return got


def _volume_material(name):
    m = bpy.data.materials.get(name)
    if m is not None:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    vol = nt.nodes.new("ShaderNodeVolumePrincipled")
    vol.inputs["Color"].default_value = (0.82, 0.85, 0.92, 1.0)
    vol.inputs["Density"].default_value = 1.2
    nt.links.new(vol.outputs["Volume"], out.inputs["Volume"])
    return m


def _label_map(card):
    m = {}
    for inp in card.get("inputs", []):
        if inp.get("role") != "param":
            continue
        m.setdefault(inp["label"], []).append(inp["key"])
    return m


def _resolve_override_key(card, key_or_label):
    keys = {i["key"] for i in card.get("inputs", [])}
    if key_or_label in keys:
        return key_or_label
    lm = _label_map(card)
    hits = lm.get(key_or_label)
    if hits and len(hits) == 1:
        return hits[0]
    if hits and len(hits) > 1:
        raise ValueError(f"标签“{key_or_label}”在 {card['name']} 里对应多个参数 {hits}，请用 key（如 {hits[0]}）指定")
    raise ValueError(f"{card['name']} 没有参数 “{key_or_label}”；可用 key：{sorted(keys)}")


# ----------------------------------------------------------------------------
# 核心：把资产应用到对象（或从示例场景建一份可用的宿主）
# ----------------------------------------------------------------------------
def apply_asset(asset, target=None, overrides=None, match_example_host=True,
                prewarm=False, frame=None, scene=None):
    """把资产接到 Blender 场景里。

    参数
    ----
    asset : 名称 / 资产卡 dict / 序号
    target : 目标对象（bpy Object 或名字）。None = 直接追加作者示例物体（自带示例几何与配置，适合做演示）。
             给了 target 时：校验宿主类型、新建 Geometry Nodes 修改器并接到这个对象上。
    overrides : {key 或唯一 label: 值}，例如 {"Socket_5": 0.2} 或 {"积雪厚度": 0.2}；
                material/object/collection 类可传名字字符串或 bpy ID。
    match_example_host : True 时，按资产示例补齐宿主数据上的设置（示例的 data 材质槽、示例曲线的 bevel_depth 等）。
    prewarm : True 时在 apply 后按帧步进（对含模拟区的资产建立模拟缓存），配合 frame 用。
    frame : 可选，步进/定位到的帧。

    返回纯 dict（另带 `_bpy` 键存 bpy 对象引用，供交互式调用继续使用；json 序列化前用 _strip_private）。
    """
    _need_bpy()
    card = find_asset(asset)
    path = download_asset(card)
    scene = scene or bpy.context.scene
    group_name = card["node_group"]["name"]
    ex_obj_name = (card.get("example") or {}).get("object")
    warnings, changes, appended = [], [], []

    objs_before = {o.name for o in bpy.data.objects}
    cols_before = {c.name for c in bpy.data.collections}
    mats_before = {m.name for m in bpy.data.materials}

    if target is None:
        if not ex_obj_name:
            raise RuntimeError(f"{card['name']} 的卡片没有示例物体，无法自动建宿主；请传入 target")
        _append(path, "objects", [ex_obj_name])
        new_objs = [o for o in bpy.data.objects if o.name not in objs_before]
        # 优先找名字相同、其次找挂着该节点组修改器的对象
        host = next((o for o in new_objs if o.name == ex_obj_name), None)
        if host is None:
            host = next((o for o in new_objs
                         if any(m.type == "NODES" and m.node_group and m.node_group.name == group_name
                                for m in o.modifiers)), None)
        if host is None and new_objs:
            host = new_objs[0]
        if host is None:
            raise RuntimeError(f"追加示例物体 {ex_obj_name} 失败")
        linked = _link_new(objs_before, cols_before)
        appended.extend(linked)
        # 找/建修改器
        mod = next((m for m in host.modifiers
                    if m.type == "NODES" and m.node_group and m.node_group.name == group_name), None)
        if mod is None:
            if group_name not in bpy.data.node_groups:
                _append(path, "node_groups", [group_name])
                appended.append("node_group:" + group_name)
            mod = host.modifiers.new("GN_" + group_name, "NODES")
            mod.node_group = bpy.data.node_groups[group_name]
            warnings.append("示例物体上没有找到资产修改器，已新建一个（节点参数按界面默认值）")
        host_created = True
    else:
        host = bpy.data.objects.get(target) if isinstance(target, str) else target
        if host is None:
            raise ValueError(f"找不到目标对象 {target!r}")
        allowed = (card.get("host") or {}).get("types") or []
        if allowed and host.type not in allowed:
            raise ValueError(f"{card['name']} 的示例宿主类型是 {allowed}，当前对象 “{host.name}” 是 {host.type}；"
                             f"请换一个 {('/'.join(allowed))} 类型对象")
        if group_name not in bpy.data.node_groups:
            _append(path, "node_groups", [group_name])
            appended.append("node_group:" + group_name)
        ng0 = bpy.data.node_groups.get(group_name)
        if ng0 is None:
            raise RuntimeError(f"追加节点组 {group_name} 失败")
        mod = host.modifiers.new("GN_" + group_name, "NODES")
        mod.node_group = ng0
        host_created = False

    ng = mod.node_group
    if ng is None:
        raise RuntimeError(f"对象 {host.name} 的修改器没有绑定节点组")
    # 宿主数据设置（仅对已有目标对象；示例宿主本身就是原样）
    ex = card.get("example") or {}
    if not host_created and hasattr(host, "data") and host.data is not None:
        if match_example_host:
            dm = ex.get("data_materials") or []
            if dm and hasattr(host.data, "materials") and len(host.data.materials) == 0:
                for mn in dm:
                    if not mn:
                        continue
                    mat = _ensure_id(path, "material", mn)
                    if mat is not None:
                        host.data.materials.append(mat)
                        changes.append(f"data.materials += {mat.name}")
            if host.type == "CURVE" and ex.get("curve") is not None:
                exb = ex["curve"].get("bevel_depth")
                if exb is not None and abs(host.data.bevel_depth - exb) > 1e-9:
                    old = host.data.bevel_depth
                    host.data.bevel_depth = exb
                    changes.append(f"curve.bevel_depth {old} -> {exb}（示例宿主值）")

    # 接参数：先 ID 接线（wiring），再 overrides
    props = _inputs_api(mod)
    inputs_meta = card.get("inputs", [])
    by_key = {i["key"]: i for i in inputs_meta}
    final = {}
    created_materials = []

    def _set(key, value):
        try:
            getattr(props, key).value = value
        except Exception as e:
            raise RuntimeError(f"设置参数 {key} 失败: {e!r}")

    # 已有值（示例宿主 append 后自带作者配置；新修改器则是界面默认值）
    for i in inputs_meta:
        if i.get("role") != "param":
            continue
        try:
            final[i["key"]] = getattr(getattr(props, i["key"]), "value", None)
        except Exception:
            final[i["key"]] = None

    overrides = dict(overrides or {})
    ov_keys = {}
    for k, v in overrides.items():
        ov_keys[_resolve_override_key(card, k)] = v

    wiring = card.get("wiring") or {}
    unwired_vol_mat = []
    for i in inputs_meta:
        if i.get("role") != "param":
            continue
        key, typ = i["key"], i.get("type")
        # 1) 示例接线（对已有对象总是套用；对示例宿主只有值为空时才补）
        if typ in ("material", "object", "collection") and key not in ov_keys:
            cur = final.get(key)
            if host_created and cur is not None:
                continue
            w = wiring.get(key)
            if w:
                obj = _ensure_id(path, w["kind"], w["name"])
                if obj is not None:
                    _set(key, obj)
                    final[key] = obj
                else:
                    warnings.append(f"示例接线 {w['label']} -> {w['kind']} “{w['name']}” 未能载入")
            elif typ == "material" and cur is None:
                unwired_vol_mat.append(i)
        # 2) overrides
        if key in ov_keys:
            v = ov_keys[key]
            if isinstance(v, str) and typ in ("material", "object", "collection"):
                got = bpy.data.materials.get(v) if typ == "material" else (
                    bpy.data.objects.get(v) if typ == "object" else bpy.data.collections.get(v))
                if got is None:
                    raise ValueError(f"override {key}={v!r} 找不到对应 {typ}（可传 bpy 对象或已存在的名字）")
                v = got
            _set(key, v)
            final[key] = v

    # 未接材质的体积类资产：建一个默认体积材质（让开箱即用）
    if (ng_nodes_volume(card)) and unwired_vol_mat:
        vol = _volume_material("GN_DefaultVolume")
        if "GN_DefaultVolume" not in bpy.data.materials:
            pass
        for i in unwired_vol_mat:
            if final.get(i["key"]) is None and i["key"] not in ov_keys:
                _set(i["key"], vol)
                final[i["key"]] = vol
                created_materials.append(vol.name)
        if created_materials:
            warnings.append("资产有未在示例里接线、但输出为体积的材质输入；已创建体积材质 GN_DefaultVolume 并接上（可 override 换掉）")

    # 可选：预热模拟
    prewarm_info = None
    if frame is not None or prewarm:
        prewarm_info = _prewarm(scene, card, frame)

    # 未接的 ID 参数与警告汇总
    unset = []
    for i in inputs_meta:
        if i.get("role") == "param" and i.get("type") in ("material", "object", "collection"):
            v = final.get(i["key"])
            if v is None:
                unset.append({"key": i["key"], "label": i["label"], "kind": i["type"]})

    # 最终可序列化参数
    out_params = {}
    for i in inputs_meta:
        if i.get("role") != "param":
            continue
        out_params[i["key"]] = {"label": i["label"], "panel": i.get("panel", ""),
                                "type": i.get("type"), "value": _plain(final.get(i["key"]))}
    result = {
        "asset": card["name"],
        "object": host.name,
        "host_type": host.type,
        "host_created": host_created,
        "modifier": mod.name,
        "node_group": group_name,
        "params": out_params,
        "created_materials": created_materials,
        "changes": changes,
        "appended": appended,
        "unset_id_inputs": unset,
        "warnings": warnings,
        "prewarm": prewarm_info,
        "_bpy": {"object": host, "modifier": mod, "node_group": ng},
    }
    return result


def ng_nodes_volume(card):
    return (card.get("node_group") or {}).get("points_to_volume_nodes", 0) > 0


def _prewarm(scene, card, frame=None):
    """逐帧步进到目标帧（建立模拟缓存）。"""
    fps = (card.get("scene") or {}).get("fps") or scene.render.fps or 30
    scene.render.fps = fps
    target = frame if frame is not None else _default_frame(card, scene)
    start = scene.frame_start or 1
    if target < start:
        target = start
    t0 = time.time()
    for f in range(start, target + 1):
        scene.frame_set(f)
    scene.frame_set(target)
    return {"from": start, "to": target, "frames": target - start + 1,
            "seconds": round(time.time() - t0, 2)}


def _default_frame(card, scene):
    sc = card.get("scene") or {}
    fc = sc.get("frame_current") or 0
    if fc and fc > 0:
        return int(fc)
    fps = sc.get("fps") or scene.render.fps or 30
    sim = (card.get("node_group") or {}).get("simulation_zones", 0)
    want = round(fps * (3 if sim else 2))
    return int(min(sc.get("frame_end") or max(60, want), max(1, want)))


# ----------------------------------------------------------------------------
# 一键演示：建示例宿主 + 简单布光 + 可选模拟预热 + 渲染一张图
# ----------------------------------------------------------------------------
def _append_link_new(path, objects=None, node_groups=None):
    """append 指定 objects / node_groups，并把它们挂进当前场景，返回新增对象名。"""
    objs_before = {o.name for o in bpy.data.objects}
    cols_before = {c.name for c in bpy.data.collections}
    groups_before = {g.name for g in bpy.data.node_groups}
    with bpy.data.libraries.load(str(path), link=False) as (df, dt):
        if objects:
            dt.objects = list(objects)
        if node_groups:
            dt.node_groups = list(node_groups)
    _link_new(objs_before, cols_before)
    return ([o.name for o in bpy.data.objects if o.name not in objs_before],
            [g.name for g in bpy.data.node_groups if g.name not in groups_before])


def _eval_world_bbox(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objs:
        try:
            ev = o.evaluated_get(dg)
            for c in ev.bound_box:
                pts.append(ev.matrix_world @ Vector(c))
        except Exception:
            pass
    if not pts:
        return None, None
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return mn, mx


def make_demo(asset, output_path, frame=None, resolution=512, prewarm=None,
              samples=None, overrides=None, scene=None, use_example_camera=True):
    """在【当前场景】里复现一个资产的最小演示渲染，返回纯 dict。

    会向当前场景添加对象（示例宿主、示例灯光/相机、必要时自建相机/灯光/世界）；
    不会删除已有对象。想从空场景开始：
      命令行 `blender -b --factory-startup --python gn_remote.py -- demo <名称> --out out.png`
      或自己先 `bpy.ops.wm.read_factory_settings(use_empty=True)`。
    """
    _need_bpy()
    card = find_asset(asset)
    path = download_asset(card)
    scene = scene or bpy.context.scene
    t0 = time.time()
    sc_info = card.get("scene") or {}

    applied = apply_asset(asset, target=None, overrides=overrides, scene=scene)
    host = applied["_bpy"]["object"]
    warnings = list(applied.get("warnings", []))
    sim = (card.get("node_group") or {}).get("simulation_zones", 0)
    vol_nodes = (card.get("node_group") or {}).get("points_to_volume_nodes", 0)

    scene.render.fps = sc_info.get("fps") or 30
    target = int(frame) if frame is not None else _default_frame(card, scene)
    do_prewarm = bool(sim) if prewarm is None else bool(prewarm)
    prewarm_info = None
    if do_prewarm:
        prewarm_info = _prewarm(scene, card, target)
    else:
        scene.frame_set(target)

    # 世界
    w = scene.world or bpy.data.worlds.new("GN_DemoWorld")
    scene.world = w
    try:
        w.use_nodes = True
        bg = w.node_tree.nodes.get("Background")
        if bg:
            bg.inputs[0].default_value = (0.06, 0.075, 0.11, 1.0)
            bg.inputs[1].default_value = 1.0
    except Exception:
        pass

    # 作者示例里的灯光 / 相机（有就沿用；没有就自建）
    example_lights = [l["name"] for l in (sc_info.get("lights") or [])]
    added_lights = []
    if example_lights:
        try:
            new_objs, _ = _append_link_new(path, objects=example_lights)
            added_lights = [n for n in new_objs if bpy.data.objects.get(n) and bpy.data.objects[n].type == "LIGHT"]
        except Exception:
            added_lights = []
    # 取景对象：宿主 + 示例接线里离它不远的参照物（如闪电的目标球）
    targets = [host]
    try:
        hmn, hmx = _eval_world_bbox([host])
        hc = (hmn + hmx) * 0.5
        hr = max(0.05, (hmx - hmn).length * 0.5)
        for wv in (card.get("wiring") or {}).values():
            cand = []
            if wv.get("kind") == "object":
                o = bpy.data.objects.get(wv.get("name"))
                if o is not None:
                    cand = [o]
            elif wv.get("kind") == "collection":
                col = bpy.data.collections.get(wv.get("name"))
                if col is not None:
                    cand = list(col.all_objects)
            for o in cand:
                omn, omx = _eval_world_bbox([o])
                if omn is None:
                    continue
                oc = (omn + omx) * 0.5
                if (oc - hc).length <= hr * 4.0:
                    targets.append(o)
    except Exception:
        targets = [host]
    mn, mx = _eval_world_bbox(targets)
    if mn is None:
        d = Vector(host.dimensions)
        c = Vector(host.matrix_world.translation)
        mn, mx = c - d * 0.5, c + d * 0.5
    corners = [Vector((x, y, z)) for x in (mn.x, mx.x) for y in (mn.y, mx.y) for z in (mn.z, mx.z)]

    # 是否沿用作者示例相机：默认尝试，但取景过小/过远（如火焰在示例相机里只占一小块）就改用自建取景
    cam = None
    use_ex_cam = bool(use_example_camera and sc_info.get("camera"))
    ex_cam_meets_framing = False
    if use_ex_cam:
        try:
            new_objs, _ = _append_link_new(path, objects=[sc_info["camera"]])
            cam = next((bpy.data.objects[n] for n in new_objs
                        if bpy.data.objects.get(n) and bpy.data.objects[n].type == "CAMERA"), None)
            if cam is not None:
                try:
                    bpy.context.view_layer.update()
                except Exception:
                    pass
                cd = cam.data
                hf = cd.sensor_width / (2.0 * cd.lens)
                vf = cd.sensor_height / (2.0 * cd.lens) if cd.sensor_fit == "VERTICAL" else hf
                inv = cam.matrix_world.inverted()
                ux = uy = 0.0
                ok = True
                for p in corners:
                    c = inv @ p
                    if c.z >= -1e-4:
                        ok = False
                        break
                    ux = max(ux, abs(c.x / (-c.z) / hf))
                    uy = max(uy, abs(c.y / (-c.z) / vf))
                cover = max(ux, uy)
                ex_cam_meets_framing = ok and cover >= 0.70
        except Exception:
            cam = None
            ex_cam_meets_framing = False
        if cam is not None and not ex_cam_meets_framing:
            try:
                bpy.data.objects.remove(cam, do_unlink=True)
            except Exception:
                pass
            cam = None
    if cam is None:
        center = (mn + mx) * 0.5
        radius = max(0.05, (mx - mn).length * 0.5)
        if sim and vol_nodes:
            # 体积类模拟会往上/外扩，预留空间
            radius *= 1.9
            center.z += radius * 0.35
        cam_data = bpy.data.cameras.new("GN_DemoCam")
        cam_data.lens = 50
        cam = bpy.data.objects.new("GN_DemoCam", cam_data)
        scene.collection.objects.link(cam)
        direction = Vector((1.0, -1.25, 0.62)).normalized()
        half_fov = math.atan(36.0 / (2.0 * cam_data.lens))
        dist = radius / math.sin(half_fov) * 0.9
        cam.location = center + direction * dist
        cam.rotation_euler = (center - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    if not added_lights:
        # 主光 + 跟随相机方向的补光（有作者示例灯光时沿用作者的）
        key = bpy.data.lights.new("GN_DemoKey", "SUN")
        key.energy = 2.8
        ko = bpy.data.objects.new("GN_DemoKey", key)
        scene.collection.objects.link(ko)
        ko.rotation_euler = (math.radians(52), 0.0, math.radians(28))
        fill = bpy.data.lights.new("GN_DemoFill", "SUN")
        fill.energy = 1.8
        fo = bpy.data.objects.new("GN_DemoFill", fill)
        scene.collection.objects.link(fo)
        fo.rotation_euler = cam.rotation_euler
    used_ex_cam = bool(cam.name != "GN_DemoCam")

    # 示例的合成器（有就启用，例如辉光；失败不影响）
    comp_on = False
    comp_name = sc_info.get("compositor_group")
    if comp_name:
        try:
            if comp_name not in bpy.data.node_groups:
                _append_link_new(path, node_groups=[comp_name])
            ngc = bpy.data.node_groups.get(comp_name)
            if ngc is not None:
                # 跨文件追加后 Render Layers 指向的是随文件带进来的旧 Scene（没有相机），改回当前场景
                vl_name = scene.view_layers[0].name if len(scene.view_layers) else "ViewLayer"
                for n in ngc.nodes:
                    if n.bl_idname == "CompositorNodeRLayers":
                        try:
                            n.scene = scene
                            n.layer = vl_name
                        except Exception:
                            pass
                scene.compositing_node_group = ngc
                comp_on = True
        except Exception:
            comp_on = False

    # 渲染设置
    scene.render.engine = "BLENDER_EEVEE"
    scene.render.resolution_x = int(resolution)
    scene.render.resolution_y = int(resolution)
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    try:
        if sc_info.get("view_transform"):
            scene.view_settings.view_transform = sc_info["view_transform"]
    except Exception:
        pass
    if samples:
        try:
            scene.eevee.taa_render_samples = int(samples)
        except Exception:
            pass
    outp = str(Path(output_path).resolve())
    Path(outp).parent.mkdir(parents=True, exist_ok=True)
    scene.render.filepath = outp
    scene.frame_set(target)
    bpy.ops.render.render(write_still=True)

    return _strip_private({
        "asset": card["name"],
        "output": outp,
        "frame": target,
        "fps": scene.render.fps,
        "engine": scene.render.engine,
        "host_object": host.name,
        "params": applied["params"],
        "created_materials": applied["created_materials"],
        "changes": applied["changes"],
        "prewarm": prewarm_info,
        "unset_id_inputs": applied["unset_id_inputs"],
        "warnings": warnings,
        "used_example_camera": used_ex_cam,
        "used_example_lights": added_lights,
        "used_example_compositor": comp_on,
        "seconds": round(time.time() - t0, 2),
        "has_compositor_in_example": bool(sc_info.get("has_compositor")),
    })


# ----------------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------------
def _print_json(obj):
    txt = json.dumps(_strip_private(obj), ensure_ascii=False, indent=2)
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    print(txt)


def _cli(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd = argv[0]
    rest = argv[1:]

    def opt(name, default=None):
        if name in rest:
            i = rest.index(name)
            if i + 1 < len(rest):
                return rest[i + 1]
        return default

    if cmd in ("info", "library"):
        _print_json(get_library()); return 0
    if cmd == "check":
        _print_json(check_blender()); return 0
    if cmd == "index":
        _print_json(get_index()); return 0
    if cmd == "list":
        _print_json(list_assets()); return 0
    if cmd in ("cards", "card"):
        if rest and not rest[0].startswith("-"):
            _print_json(find_asset(rest[0]))
        else:
            _print_json(get_index())
        return 0
    if cmd == "download":
        out = opt("--out")
        p = download_asset(rest[0], out)
        _print_json({"asset": find_asset(rest[0])["name"], "path": p, "sha256": find_asset(rest[0])["sha256"]})
        return 0
    if cmd == "install":
        _print_json(install_remote_library(opt("--name", "几何节点咕")))
        return 0
    if cmd == "demo":
        if bpy is None:
            print("demo 需要在 Blender 里运行：blender -b --factory-startup --python gn_remote.py -- demo <名称> --out out.png")
            return 2
        asset = rest[0]
        outp = opt("--out", "gn_demo.png")
        frame = opt("--frame")
        res = opt("--res", "512")
        # 在空白场景里做演示，避免默认 Cube 等干扰
        try:
            bpy.ops.wm.read_factory_settings(use_empty=True)
        except Exception:
            pass
        r = make_demo(asset, outp, frame=int(frame) if frame is not None else None,
                      resolution=int(res))
        _print_json(r)
        return 0
    print(f"未知子命令 {cmd!r}；可用：list / index / card [名称] / check / download <名称> --out DIR / install / demo <名称> --out PNG [--frame N] [--res N]")
    return 2


def _bpy_argv():
    """Blender 用 `--python script.py -- args` 时取 -- 之后的参数；普通 python 取 sys.argv[1:]。"""
    if "--" in sys.argv:
        return sys.argv[sys.argv.index("--") + 1:]
    return sys.argv[1:]


if __name__ == "__main__":
    try:
        sys.exit(_cli(_bpy_argv()))
    except SystemExit:
        raise
    except Exception as e:  # 给 Agent 消费：失败也给一行可解析 JSON（可用名称等已在消息里）
        _print_json({"ok": False, "error": f"{type(e).__name__}: {e}"})
        sys.exit(1)
