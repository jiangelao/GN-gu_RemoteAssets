#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_agent_index.py — 把单资产卡片 + 手写说明 + 通用事实，组装成 Agent 指引层。

纯 Python（不需要 Blender），在 build_agent_cards.py 之后、sync_meta.py 之前跑。
输入（手写源）：
  agent.md                  通用指引（手写；不含资产名/数量/版本号，脚本校验）
  agent/notes/<资产名>.md   单资产手写说明（front matter: summary/tags/pitfalls + 正文小节）
  agent/facts.json          通用事实（与资产无关，带 verified_on）
输入（生成源，build_agent_cards.py 产出）：
  agent/assets/<资产名>.json   每资产一张机器卡
  _v1/asset-index.json + 资产页  资产顺序与 .blend 哈希（校验用）
输出（生成物，勿手改）：
  agent/index.json              L2 资产索引（每资产一行摘要）
  agent/assets/<资产名>.md       L3 单资产用法页（自动事实 + 手写说明）
  agent/facts.md                L1b 通用行为事实（由 facts.json 渲染）
  agent/assets/<资产名>.json    回写 notes 摘要（summary/tags/pitfalls）

用法：
  python build_agent_index.py            # 生成 + 校验
  python build_agent_index.py --check    # 只校验，不写文件
  python build_agent_index.py --quiet

退出码：0 通过（可带 warn）；1 校验失败（禁词 / 一致性）。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

INDEX_SCHEMA = "gn-gu-remote-agent-index/1.0"
FACTS_BEGIN = "<!-- FACTS:BEGIN -->"
FACTS_END = "<!-- FACTS:END -->"

BUDGETS = {
    "llms.txt": 3 * 1024,
    "agent.md": 6 * 1024,
    "facts.md": 12 * 1024,
    "index_per_entry": 450,
    "card": 20 * 1024,
    "usage_page": 8 * 1024,
}

VERSION_RE = re.compile(r"\b\d+\.\d+\b")
COUNT_RE = re.compile(r"\d+\s*个资产")


# ---------------------------------------------------------------------------
# 手写说明解析
# ---------------------------------------------------------------------------

def parse_notes(text):
    """解析 agent/notes/<名称>.md：返回 (meta, sections)。

    front matter（--- 之间）只支持本项目用到的三种写法：
      summary: 一句话
      tags: [a, b, c]
      pitfalls:
        - 一条
        - 另一条
    正文按 `## 标题` 切节；`## ` 之前的文字忽略。
    """
    meta = {"summary": "", "tags": [], "pitfalls": []}
    body = text
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n?", text, re.S)
    if m:
        fm = m.group(1)
        body = text[m.end():]
        cur_list = None
        for raw in fm.splitlines():
            line = raw.rstrip()
            if not line.strip():
                continue
            if line.lstrip().startswith("- ") and cur_list is not None:
                meta[cur_list].append(line.lstrip()[2:].strip())
                continue
            if ":" in line:
                k, v = line.split(":", 1)
                k, v = k.strip(), v.strip()
                if k == "summary":
                    meta["summary"] = v
                    cur_list = None
                elif k == "tags":
                    v = v.strip()
                    if v.startswith("[") and v.endswith("]"):
                        v = v[1:-1]
                    meta["tags"] = [x.strip() for x in v.split(",") if x.strip()]
                    cur_list = None
                elif k == "pitfalls":
                    cur_list = "pitfalls"
                else:
                    cur_list = None
    sections = {}
    cur = None
    buf = []
    for line in body.splitlines():
        if line.startswith("## "):
            if cur is not None:
                sections[cur] = "\n".join(buf).strip()
            cur = line[3:].strip()
            buf = []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        sections[cur] = "\n".join(buf).strip()
    return meta, sections


# ---------------------------------------------------------------------------
# 值格式化
# ---------------------------------------------------------------------------

def fmt_val(v):
    if v is None:
        return "—"
    if isinstance(v, bool):
        return "是" if v else "否"
    if isinstance(v, float):
        return str(round(v, 4))
    if isinstance(v, (list, tuple)):
        if all(isinstance(x, (int, float)) and not isinstance(x, bool) for x in v):
            return "[" + ", ".join(str(round(float(x), 3)) for x in v) + "]"
        return "[" + ", ".join(str(x) for x in v) + "]"
    s = str(v).replace("\n", " ").replace("|", "\\|")
    return s if s else "—"


def md_cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ").strip() or "—"


# ---------------------------------------------------------------------------
# 读输入
# ---------------------------------------------------------------------------

def load_v1(repo):
    idx_path = repo / "_v1" / "asset-index.json"
    if not idx_path.exists():
        die(f"缺少 {idx_path} —— 先跑 generateList（asset_listing generate）")
    idx = json.loads(idx_path.read_text("utf-8"))
    pages = idx.get("pages") or []
    if not pages:
        die("asset-index.json 没有 pages")
    page = json.loads((repo / pages[0]["url"]).read_text("utf-8"))
    assets = page.get("assets") or []
    files = {f["path"]: f for f in (page.get("files") or [])}
    cat_name = {}
    for c in idx.get("catalogs", []):
        p = c.get("path", "")
        if "/" in p:
            cat_name[c["uuids"][0]] = p.split("/")[-1]
    return assets, files, cat_name


def load_json(path):
    return json.loads(path.read_text("utf-8"))


def die(msg):
    print("[FAIL] " + msg)
    sys.exit(1)


# ---------------------------------------------------------------------------
# 渲染：单资产用法页
# ---------------------------------------------------------------------------

def render_usage_page(card, notes_meta, notes_sections, today):
    name = card["name"]
    ng = card["node_group"]
    host = (card.get("host") or {}).get("types") or []
    sim = ng.get("simulation_zones", 0)
    vol = ng.get("points_to_volume_nodes", 0)
    docs_url = (card.get("docs") or {}).get("url")
    summary = notes_meta.get("summary") or card.get("description") or ""

    L = []
    L.append(f"<!-- 自动生成：build_agent_index.py · 源：agent/assets/{name}.json + agent/notes/{name}.md · {today} · 勿手改 -->")
    L.append("")
    L.append(f"# {name}")
    L.append("")
    L.append(f"> {summary}")
    L.append(">")
    attr = f"> 分类：{card.get('category') or '—'} · 宿主：{'/'.join(host) or '—'} · 模拟：{'有（%d 个模拟区）' % sim if sim else '无'} · 体积输出：{'是' if vol else '否'}"
    L.append(attr)
    L.append(f"> 机器卡 `agent/assets/{name}.json` · 在线文档：{docs_url or '（无）'}")
    L.append("")

    # 什么时候用
    L.append("## 什么时候用")
    L.append("")
    when = notes_sections.get("什么时候用")
    if when:
        L.append(when)
    else:
        L.append(f"{card.get('description') or summary}（作者尚未写这条资产的详细说明；以下为自动事实）")
    L.append("")

    # 怎么用
    L.append("## 怎么用")
    L.append("")
    ex = card.get("example") or {}
    L.append(f"- 宿主类型：{' / '.join(host) or '—'}（示例物体 `{ex.get('object') or '—'}`，尺寸 {fmt_val(ex.get('dimensions'))}）")
    wiring = card.get("wiring") or {}
    if wiring:
        L.append("- 作者示例里接好的输入（追加后材质/对象可能变空，按这张表接回）：")
        L.append("")
        L.append("| 界面名 | key | 类型 | 接到 |")
        L.append("|---|---|---|---|")
        for k, w in wiring.items():
            tgt = w.get("name", "")
            if w.get("kind") == "object" and w.get("target_type"):
                tgt = f"{tgt}（{w['target_type']}）"
            if w.get("kind") == "collection" and w.get("objects"):
                tgt = f"{tgt}（{', '.join(w['objects'])}）"
            L.append(f"| {md_cell(w.get('label', ''))} | `{k}` | {w.get('kind', '')} | {md_cell(tgt)} |")
        L.append("")
    else:
        L.append("- 作者示例里没有需要接的 ID 输入（wiring 为空）")
    unwired = card.get("unwired_id_inputs") or []
    if unwired:
        L.append("- 示例里空着的 ID 输入（不一定是必填）：" + "、".join(f"{u['label']}（`{u['key']}`，{u['kind']}）" for u in unwired))
    how = notes_sections.get("怎么用")
    if how:
        L.append("")
        L.append(how)
    L.append("")

    # 参数速查
    L.append("## 参数速查")
    L.append("")
    params = [i for i in card.get("inputs", []) if i.get("role") == "param"]
    if params:
        L.append("| 界面名 | key | 面板 | 类型 | 默认 | 示例值 | 说明 |")
        L.append("|---|---|---|---|---|---|---|")
        for i in params:
            L.append("| {label} | `{key}` | {panel} | {typ} | {default} | {ex} | {desc} |".format(
                label=md_cell(i.get("label", "")), key=i.get("key", ""),
                panel=md_cell(i.get("panel", "") or "—"), typ=i.get("type", ""),
                default=md_cell(fmt_val(i.get("default"))), ex=md_cell(fmt_val(i.get("example_value"))),
                desc=md_cell(i.get("description", ""))))
        L.append("")
    else:
        L.append("（该资产没有可调参数）")
        L.append("")
    tune = notes_sections.get("调参建议")
    if tune:
        L.append(tune)
        L.append("")

    # 常见坑
    L.append("## 常见坑")
    L.append("")
    pits = notes_meta.get("pitfalls") or []
    for p in pits:
        L.append(f"- {p}")
    auto = []
    if sim:
        auto.append(f"有 {sim} 个模拟区：要逐帧预热或烘焙，跳帧只得新生状态（见 `agent.md` F7）")
    if vol and (not wiring or any(u.get("kind") == "material" for u in (card.get("unwired_id_inputs") or []))):
        auto.append("输出体积且示例未接体积材质：需要自建带体积输出的材质并接上（见 `agent.md` F6）")
    if ng.get("external_library_refs"):
        auto.append(f"含 {ng['external_library_refs']} 个带外部库指针的子节点组：追加后只 `make_local()`，别手动删 `bpy.data.libraries`（见 `agent.md` F10）")
    dup = card.get("duplicate_labels") or {}
    if dup:
        auto.append("重复标签：" + "、".join(f"{k}×{v}" for k, v in dup.items()) + " —— 写参数用 `key`，别用 `label`（见 `agent.md` F3）")
    sc = card.get("scene") or {}
    if sc.get("has_compositor"):
        auto.append("示例带合成器：跨文件追加后 `Render Layers` 的 `scene` 要改回当前场景（见 `agent.md` F8）")
    if "CURVE" in host:
        auto.append("曲线宿主：按卡片 `example.curve` 对齐（`bevel_depth` 等，见 `agent.md` F9）")
    if not wiring and not auto and not pits:
        pass
    if auto:
        for a in auto:
            L.append(f"- （自动提示）{a}")
    extra_pit = notes_sections.get("常见坑")
    if extra_pit:
        L.append("")
        L.append(extra_pit)
    if not (pits or auto or extra_pit):
        L.append("- 暂无记录")
    L.append("")

    # 示例场景
    L.append("## 示例场景")
    L.append("")
    lights = sc.get("lights") or []
    light_s = "、".join(f"{l['name']}（{l['type']}）" for l in lights) if lights else "无"
    L.append(f"- 帧：当前 {sc.get('frame_current')}（范围 {sc.get('frame_start')}–{sc.get('frame_end')}） · fps {sc.get('fps')} · 分辨率 {fmt_val(sc.get('resolution'))}")
    L.append(f"- 引擎：{sc.get('engine')} · 色彩变换：{sc.get('view_transform')} · 相机：{sc.get('camera') or '无'}")
    L.append(f"- 合成器：{'有（' + str(sc.get('compositor_group')) + '）' if sc.get('has_compositor') else '无'} · 灯光：{light_s}")
    L.append("")

    # 更多
    L.append("## 更多")
    L.append("")
    if docs_url:
        L.append(f"- 在线文档（作者原文，飞书，可选查阅）：<{docs_url}>")
    L.append(f"- 机器卡：`agent/assets/{name}.json` · 资产文件：`{card.get('asset_file')}` · sha256：`{str(card.get('sha256', ''))[:16]}…`")
    L.append("")
    return "\n".join(L)


# ---------------------------------------------------------------------------
# 渲染：agent.md 的通用事实块
# ---------------------------------------------------------------------------

def render_facts_md(facts_doc, today):
    out = [
        f"<!-- 自动生成：build_agent_index.py · 源：agent/facts.json · {today} · 勿手改 -->",
        "",
        "# 通用行为事实（与具体资产无关）",
        "",
        "> 每条带「触发」（什么时候适用）、「正文」、「自查」（运行时可做）、「实测版本」。",
        "> 要动手（写 bpy / 调修改器 / 渲染）前读一遍；你的 Blender 版本比实测版本高时，先跑自查再依赖。",
        "> 资产级细节（哪个资产的坑、哪个参数怎么调）不在这里，在 `agent/assets/<名称>.md`。",
        "",
    ]
    for f in facts_doc.get("facts", []):
        ver = "、".join(f.get("verified_on") or [])
        out.append(f"- **{f['id']} {f['title']}**")
        out.append(f"  - 触发：{f.get('trigger', '—')}")
        out.append(f"  - {f.get('text', '')}")
        if f.get("check"):
            out.append(f"  - 自查：{f['check']}")
        out.append(f"  - 实测版本：{ver or '—'}")
    out.append("")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 校验
# ---------------------------------------------------------------------------

def validate(repo, assets, files, cards, index, agent_md, facts_doc, warns):
    fails = []

    names = [a["name"] for a in assets]

    # 1) agent.md（手写，通用）：资产名 / 版本号 / N 个资产 都不许出现
    for n in names:
        if n in agent_md:
            fails.append(f"agent.md 出现了资产名「{n}」——资产级信息请写进 agent/notes/<名称>.md")
    if VERSION_RE.search(agent_md):
        fails.append(f"agent.md 出现了版本号：{VERSION_RE.findall(agent_md)}")
    if COUNT_RE.search(agent_md):
        fails.append(f"agent.md 出现了资产数量写法：{COUNT_RE.findall(agent_md)}")

    # 1b) facts.json 正文（手写，通用）：不许出现资产名；版本号只允许在 verified_on 里（数据）
    for f in facts_doc.get("facts", []):
        prose = " ".join(str(f.get(k, "")) for k in ("title", "trigger", "text", "check"))
        for n in names:
            if n in prose:
                fails.append(f"agent/facts.json {f.get('id')} 出现了资产名「{n}」——资产级细节写到 agent/notes/")
        if VERSION_RE.search(prose):
            fails.append(f"agent/facts.json {f.get('id')} 正文出现了版本号：{VERSION_RE.findall(prose)}（版本只写进 verified_on）")

    # 3) 一致性：卡片 ↔ _v1 列表
    file_hash = {p: (f.get("hash", "").split(":")[-1].lower()) for p, f in files.items()}
    card_names = [c.get("name") for c in cards]
    if card_names != names:
        fails.append(f"agent/assets/ 卡片资产名/顺序与 _v1 列表不一致：{card_names} vs {names}")
    for a, c in zip(assets, cards):
        for rel in a.get("files", []):
            if c.get("asset_file") != rel or c.get("sha256") != file_hash.get(rel):
                fails.append(f"{a.get('name')} 的卡片已过期（.blend 哈希与 _v1 不一致）—— 先重跑 build_agent_cards.py")
        if c.get("blender_min") and a.get("bl_versions", {}).get("min") and c["blender_min"] != a["bl_versions"]["min"]:
            fails.append(f"{a.get('name')} 的 blender_min 与 _v1 不一致")

    # 4) 索引 ↔ 卡片
    if [x.get("name") for x in index.get("assets", [])] != names:
        fails.append("agent/index.json 的资产名/顺序与 _v1 列表不一致")

    # 5) 预算（超限只 warn）
    def size_of(p):
        return p.stat().st_size if p.exists() else 0

    if size_of(repo / "llms.txt") > BUDGETS["llms.txt"]:
        warns.append(f"llms.txt {size_of(repo / 'llms.txt')} B > 预算 {BUDGETS['llms.txt']} B")
    if size_of(repo / "agent.md") > BUDGETS["agent.md"]:
        warns.append(f"agent.md {size_of(repo / 'agent.md')} B > 预算 {BUDGETS['agent.md']} B")
    if size_of(repo / "agent" / "facts.md") > BUDGETS["facts.md"]:
        warns.append(f"agent/facts.md {size_of(repo / 'agent' / 'facts.md')} B > 预算 {BUDGETS['facts.md']} B")
    idx_bytes = len(json.dumps(index, ensure_ascii=False, separators=(",", ":")).encode("utf-8"))
    per = idx_bytes / max(1, len(index.get("assets", [])))
    if per > BUDGETS["index_per_entry"]:
        warns.append(f"agent/index.json 每条均摊 {per:.0f} B > 预算 {BUDGETS['index_per_entry']} B")
    for name in names:
        cp = repo / "agent" / "assets" / f"{name}.json"
        if size_of(cp) > BUDGETS["card"]:
            warns.append(f"agent/assets/{name}.json {size_of(cp)} B > 预算 {BUDGETS['card']} B")
        pp = repo / "agent" / "assets" / f"{name}.md"
        if size_of(pp) > BUDGETS["usage_page"]:
            warns.append(f"agent/assets/{name}.md {size_of(pp)} B > 预算 {BUDGETS['usage_page']} B")
    return fails


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--check", action="store_true", help="只校验，不写文件")
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--date", default=None)
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    today = args.date or date.today().isoformat()
    writes = not args.check
    warns = []

    assets, files, cat_name = load_v1(repo)
    names = [a["name"] for a in assets]

    lib = load_json(repo / "library.json") if (repo / "library.json").exists() else {}

    cards_dir = repo / "agent" / "assets"
    cards_dir.mkdir(parents=True, exist_ok=True)
    notes_dir = repo / "agent" / "notes"

    # 卡片（按 _v1 顺序）
    cards = []
    for a in assets:
        cp = cards_dir / f"{a['name']}.json"
        if not cp.exists():
            die(f"缺少 agent/assets/{a['name']}.json —— 先跑 build_agent_cards.py")
        c = load_json(cp)
        cards.append(c)
    # 多余卡片（资产已删）—— build_agent_cards.py 会清，这里只提示
    stale = [p.name for p in cards_dir.glob("*.json") if p.stem not in names]
    if stale:
        warns.append(f"agent/assets/ 有不在 _v1 列表里的卡片：{stale}（重跑 build_agent_cards.py 会清）")

    # notes
    notes = {}
    for name in names:
        np_ = notes_dir / f"{name}.md"
        if np_.exists():
            meta, secs = parse_notes(np_.read_text("utf-8"))
            notes[name] = (meta, secs)
            if not meta.get("summary"):
                warns.append(f"agent/notes/{name}.md 缺少 summary")
        else:
            notes[name] = ({"summary": "", "tags": [], "pitfalls": []}, {})
            warns.append(f"agent/notes/{name}.md 缺失：用法页只有自动事实（不阻塞发布）")

    # 回写卡片 notes（summary/tags/pitfalls）
    for c in cards:
        meta, _ = notes[c["name"]]
        notes_obj = {
            "summary": meta.get("summary") or c.get("description") or "",
            "tags": meta.get("tags") or [],
            "pitfalls": meta.get("pitfalls") or [],
        }
        if c.get("notes") != notes_obj and writes:
            c["notes"] = notes_obj
            (cards_dir / f"{c['name']}.json").write_text(
                json.dumps(c, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
        elif "notes" not in c:
            c["notes"] = notes_obj

    # index
    entries = []
    for c in cards:
        name = c["name"]
        meta, _ = notes[name]
        ng = c.get("node_group") or {}
        entries.append({
            "name": name,
            "category": c.get("category") or "",
            "summary": meta.get("summary") or c.get("description") or "",
            "tags": meta.get("tags") or [],
            "host_types": (c.get("host") or {}).get("types") or [],
            "simulation": bool(ng.get("simulation_zones", 0)),
            "volume": bool(ng.get("points_to_volume_nodes", 0)),
            "card": f"agent/assets/{name}.json",
            "usage": f"agent/assets/{name}.md",
        })
    index = {
        "schema": INDEX_SCHEMA,
        "generated": today,
        "library": {
            "name": lib.get("name", ""),
            "official_url": lib.get("official_url", ""),
            "blender_version_min": lib.get("blender_version_min", ""),
            "license": lib.get("license", ""),
            "asset_count": len(entries),
            "updated": lib.get("updated", ""),
        },
        "guide": "agent.md",
        "helper": "gn_remote.py",
        "about": "L2 资产索引：每资产一行摘要，供 Agent 选型；完整事实读 card，给人讲用法读 usage。"
                 "由 build_agent_index.py 生成，勿手改。",
        "assets": entries,
    }

    # 用法页
    usage_pages = {}
    for c in cards:
        name = c["name"]
        meta, secs = notes[name]
        usage_pages[name] = render_usage_page(c, meta, secs, today)

    # agent.md 是手写的（通用指引，不含资产级信息）；facts.md 由 facts.json 渲染
    agent_md_path = repo / "agent.md"
    if not agent_md_path.exists():
        die("缺少 agent.md（手写的通用指引）")
    agent_md = agent_md_path.read_text("utf-8")
    facts_path = repo / "agent" / "facts.json"
    if not facts_path.exists():
        die("缺少 agent/facts.json（通用事实源）")
    facts_doc = load_json(facts_path)
    facts_md = render_facts_md(facts_doc, today)

    # 校验（对即将写出的内容做，--check 时也能拦住）
    fails = validate(repo, assets, files, cards, index, agent_md, facts_doc, warns)

    if writes:
        (repo / "agent" / "index.json").write_text(
            json.dumps(index, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8", newline="\n")
        (repo / "agent" / "facts.md").write_text(facts_md, encoding="utf-8", newline="\n")
        for name, page in usage_pages.items():
            (cards_dir / f"{name}.md").write_text(page, encoding="utf-8", newline="\n")
        # 清理已删资产的旧用法页
        for old in cards_dir.glob("*.md"):
            if old.stem not in names:
                old.unlink()

    if not args.quiet:
        print(f"[agent-index] {len(entries)} assets · generated {today}")
        print(f"  agent/index.json {len(json.dumps(index, ensure_ascii=False).encode('utf-8'))} B · "
              f"agent.md {len(agent_md.encode('utf-8'))} B")
        for w in warns:
            print("  [warn] " + w)
        for f in fails:
            print("  [FAIL] " + f)
        if not fails:
            print("[ok] agent 指引层校验通过" + ("（--check 只校验未写盘）" if args.check else ""))

    if fails:
        sys.exit(1)


if __name__ == "__main__":
    main()
