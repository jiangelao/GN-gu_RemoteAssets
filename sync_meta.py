#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""sync_meta.py — 把 Blender 资产列表的真实情况，同步进站点里手写的元数据。

同步哪些字段（全部从 _v1/ 列表读出来算，不靠手填）：
  - 资产列表 SHA-256（_v1/asset-index.json 的实算值）
  - 资产总数、各分类数量、最低 Blender 版本
  - 更新日期（默认今天，可用 --date 覆盖）

落在哪些文件：
  index.html（字段表 4 行 + JSON-LD 的资产描述）
  index.md（顶部描述 + 字段表 4 行）
  README.md（当前数量）
  library.json（asset_count / categories / blender_version_min / updated / api.v1.sha256）
  sitemap.xml（lastmod）

用法：
  python sync_meta.py                 # 只改文件
  python sync_meta.py --push          # 改完 → git add/commit/push
  python sync_meta.py --date 2026-12-31
  python sync_meta.py --repo <别的目录>   # 默认就是本脚本所在目录（测试用）

一键流程：双击 publish.bat（先让 Blender 重生成列表，再调本脚本 --push）。
前置：_v1/asset-index.json 的实算哈希必须等于 _asset-library-meta.json 里记的值，
否则报错并提示先跑 generateList.bat —— 不在列表不一致的情况下改页面。
"""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from collections import Counter
from datetime import date
from pathlib import Path


def die(msg):
    print("[FAIL] " + msg)
    sys.exit(1)


def sub_once(text, pattern, repl, label, flags=0):
    new, n = re.subn(pattern, repl, text, flags=flags)
    if n != 1:
        die(f"{label}: 期望匹配 1 处，实际 {n} 处 —— 页面结构变了，先看一眼再改脚本")
    return new


def run_git(repo, *args):
    r = subprocess.run(["git", *args], cwd=str(repo), capture_output=True, text=True, encoding="utf-8", errors="replace")
    return r.returncode, (r.stdout or "").strip(), (r.stderr or "").strip()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--repo", default=str(Path(__file__).resolve().parent))
    ap.add_argument("--date", default=None, help="覆盖更新日期，默认今天 YYYY-MM-DD")
    ap.add_argument("--push", action="store_true", help="改完提交并推送")
    ap.add_argument("--no-commit", action="store_true", help="只改文件，不碰 git")
    args = ap.parse_args()

    repo = Path(args.repo).resolve()
    meta_path = repo / "_asset-library-meta.json"
    idx_path = repo / "_v1" / "asset-index.json"
    for p in (meta_path, idx_path):
        if not p.exists():
            die(f"找不到 {p.relative_to(repo)}（是不是不在资产库仓库目录里？）")

    meta = json.loads(meta_path.read_text("utf-8"))
    raw = idx_path.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    expect = meta.get("api_versions", {}).get("v1", {}).get("hash", "").split(":")[-1].lower()
    if expect and sha != expect:
        die("资产列表和 _asset-library-meta.json 对不上 —— 先跑 generateList.bat（blender -b -c asset_listing generate .），再同步")

    idx = json.loads(raw.decode("utf-8"))
    pages = idx.get("pages") or []
    if not pages:
        die("asset-index.json 里没有 pages")
    assets_path = repo / pages[0]["url"]
    asset_page = json.loads(assets_path.read_text("utf-8"))
    assets = asset_page.get("assets", [])
    if not assets:
        die(f"{pages[0]['url']} 里没有 assets")

    # 校验 agent 指引层与当前资产列表一致（不一致说明资产增删/改名/更新后没重导卡片或没重建索引）
    index_path = repo / "agent" / "index.json"
    if not index_path.exists():
        die("缺少 agent/index.json —— 先跑 build_agent_index.py（publish.bat 会自动跑）")
    agent_index = json.loads(index_path.read_text("utf-8"))
    if not str(agent_index.get("schema", "")).startswith("gn-gu-remote-agent-index/"):
        die("agent/index.json 的 schema 不对 —— 先重跑 build_agent_index.py")
    inames = [x.get("name") for x in (agent_index.get("assets") or [])]
    anames = [a.get("name") for a in assets]
    if inames != anames:
        die("agent/index.json 与资产列表的资产名/顺序不一致（资产有增删/改名）—— 先重跑 build_agent_cards.py + build_agent_index.py")
    file_hash = {f["path"]: (f.get("hash", "").split(":")[-1].lower()) for f in (asset_page.get("files") or [])}
    for a in assets:
        name = a.get("name")
        cp = repo / "agent" / "assets" / f"{name}.json"
        if not cp.exists():
            die(f"缺少 agent/assets/{name}.json —— 先重跑 build_agent_cards.py")
        c = json.loads(cp.read_text("utf-8"))
        if not str(c.get("schema", "")).startswith("gn-gu-remote-asset-card/"):
            die(f"agent/assets/{name}.json 的 schema 不对 —— 先重跑 build_agent_cards.py")
        for rel in a.get("files", []):
            if c.get("asset_file") != rel or c.get("sha256") != file_hash.get(rel):
                die(f"{name} 的 agent/assets 卡片已过期（.blend 哈希与资产列表不一致）—— 先重跑 build_agent_cards.py")

    # 通用事实的实测版本（写进 library.json.agent.facts_verified_on）—— 从 facts.json 的 versions[] 派生
    facts_verified = []
    cards_extracted_with = []
    fp = repo / "agent" / "facts.json"
    if fp.exists():
        fdoc = json.loads(fp.read_text("utf-8"))
        for v in fdoc.get("versions") or []:
            b = v.get("blender")
            if b and v.get("status") in ("verified", "partial") and b not in facts_verified:
                facts_verified.append(b)
    for a in assets:
        c = json.loads((repo / "agent" / "assets" / f"{a['name']}.json").read_text("utf-8"))
        ew = c.get("extracted_with")
        if ew and ew not in cards_extracted_with:
            cards_extracted_with.append(ew)

    # 资产清单里 catalog_id → 分类名（跳过根目录 catalog）
    uuid_name, order = {}, []
    for c in idx.get("catalogs", []):
        p = c["path"]
        if "/" in p:
            name = p.split("/")[-1]
            uuid_name[c["uuids"][0]] = name
            order.append(name)
    cnt = Counter(uuid_name.get(a.get("meta", {}).get("catalog_id"), "其他") for a in assets)
    order = [k for k in order if cnt.get(k)] + ([k for k in cnt if k not in order])

    n = len(assets)
    cats_dot = " · ".join(f"{k} {cnt[k]}" for k in order)
    cats_dun = "、".join(f"{k} {cnt[k]}" for k in order)
    cell_count = f"{n}（{cats_dot}）" if cats_dot else str(n)
    sentence = f"{n} 个资产（{cats_dun}）" if cats_dun else f"{n} 个资产"
    vers = [a.get("bl_versions", {}).get("min") for a in assets if a.get("bl_versions", {}).get("min")]
    if not vers:
        die("资产里没有读到 bl_versions.min")
    min_ver = max(vers, key=lambda v: tuple(int(t) for t in v.split(".")))
    day = args.date or date.today().isoformat()

    changed = []

    def save(name, old, new):
        if old != new:
            (repo / name).write_text(new, encoding="utf-8", newline="\n")
            changed.append(name)

    # 版本只同步表格单元；正文不再写死版本，也不把最低版本当"实测版本"整段替换

    # ---- index.html ----
    p = repo / "index.html"
    t0 = p.read_text("utf-8")
    t = t0
    t = sub_once(t, r"(<tr><th>资产数量</th><td>)[^<]*(</td></tr>)", lambda m: m.group(1) + cell_count + m.group(2), "index.html 资产数量")
    t = sub_once(t, r"(<tr><th>Blender 最低版本</th><td>)[^<]*(</td></tr>)", lambda m: m.group(1) + min_ver + m.group(2), "index.html 最低版本")
    t = sub_once(t, r"(<tr><th>更新时间</th><td>)[^<]*(</td></tr>)", lambda m: m.group(1) + day + m.group(2), "index.html 更新时间")
    t = sub_once(t, r"(<tr><th>资产列表 SHA-256</th><td><code>)[0-9a-f]{64}(</code></td></tr>)", lambda m: m.group(1) + sha + m.group(2), "index.html SHA-256")
    if re.search(r'"description": "[^"]*个资产（[^）]*）', t):
        t = sub_once(t, r'("description": "[^"]*?\d+ 个资产（)[^）]*(）)', lambda m: m.group(1) + cats_dun + m.group(2), "index.html JSON-LD 描述")
    save("index.html", t0, t)

    # ---- index.md ----
    p = repo / "index.md"
    t0 = p.read_text("utf-8")
    t = t0
    if re.search(r"\d+ 个资产（[^）]*）", t):
        t = sub_once(t, r"\d+ 个资产（[^）]*）", lambda m: sentence, "index.md 顶部描述")
    t = sub_once(t, r"(\| 资产数量 \| )[^|\n]+( \|)", lambda m: m.group(1) + cell_count + m.group(2), "index.md 资产数量")
    t = sub_once(t, r"(\| Blender 最低版本 \| )[^|\n]+( \|)", lambda m: m.group(1) + min_ver + m.group(2), "index.md 最低版本")
    t = sub_once(t, r"(\| 更新时间 \| )[^|\n]+( \|)", lambda m: m.group(1) + day + m.group(2), "index.md 更新时间")
    t = sub_once(t, r"(\| 资产列表 SHA-256 \| )[0-9a-f]{64}( \|)", lambda m: m.group(1) + sha + m.group(2), "index.md SHA-256")
    save("index.md", t0, t)

    # ---- README.md ----
    p = repo / "README.md"
    if p.exists():
        t0 = p.read_text("utf-8")
        t = sub_once(t0, r"(当前数量：)\d+( 个)", lambda m: m.group(1) + str(n) + m.group(2), "README 当前数量")
        save("README.md", t0, t)

    # ---- library.json ----
    p = repo / "library.json"
    if p.exists():
        t0 = p.read_text("utf-8")
        lib = json.loads(t0)
        lib["asset_count"] = n
        lib["categories"] = {k: cnt[k] for k in order}
        lib["blender_version_min"] = min_ver
        lib["updated"] = day
        v1 = lib.setdefault("api", {}).setdefault("v1", {})
        v1["index_url"] = lib.get("official_url", "").rstrip("/") + "/_v1/asset-index.json"
        v1["sha256"] = sha
        base = lib.get("official_url", "https://jiangelao.github.io/GN-gu_RemoteAssets/").rstrip("/") + "/"
        lib["agent"] = {
            "guide": base + "agent.md",
            "facts": base + "agent/facts.md",
            "index": base + "agent/index.json",
            "assets_dir": base + "agent/assets/",
            "index_schema": agent_index.get("schema"),
            "card_schema": "gn-gu-remote-asset-card/1.0",
            "generated": agent_index.get("generated"),
            "facts_verified_on": facts_verified,
            "cards_extracted_with": cards_extracted_with,
            "helper": base + "gn_remote.py",
            "note": "指引分四层：agent.md（通用）→ agent/facts.md（通用行为事实）→ agent/index.json（资产索引）→ "
                    "agent/assets/<名称>.{md,json}（单资产用法页 / 机器卡，由 .blend 自动导出）；"
                    "gn_remote.py 是可选助手；Blender 原生远程库流程不变。",
        }
        save("library.json", t0, json.dumps(lib, ensure_ascii=False, indent=2) + "\n")

    # ---- sitemap.xml ----
    p = repo / "sitemap.xml"
    if p.exists():
        t0 = p.read_text("utf-8")
        # sitemap 有多个 <url> 条目（首页 / agent.md / agent-cards.json / gn_remote.py），全部更新 lastmod
        # 注意别用 n 当计数：main() 里的 n 是资产数量，会被 f-string 提交消息用掉
        t, cnt = re.subn(r"(<lastmod>)[^<]*(</lastmod>)", lambda m: m.group(1) + day + m.group(2), t0)
        if cnt == 0:
            die("sitemap.xml 里没找到 <lastmod> —— 看一眼再改脚本")
        save("sitemap.xml", t0, t)

    print(f"[ok] {sentence} · 最低 Blender {min_ver} · sha256 {sha[:12]}…{sha[-4:]} · 更新 {day}")
    if changed:
        for c in changed:
            print("  [changed] " + c)
    else:
        print("  [unchanged] 所有文件都已是最新，无需提交")

    if args.no_commit or not changed:
        return
    if not (repo / ".git").exists():
        print("  [skip] 没有 .git，跳过提交")
        return

    rc, out, err = run_git(repo, "add", "-A")
    if rc:
        die("git add 失败：" + err)
    msg = f"sync metadata: {n} assets, sha256 {sha[:8]}, {day}"
    rc, out, err = run_git(repo, "commit", "-q", "-m", msg)
    if rc:
        die("git commit 失败：" + (err or out))
    print("  [commit] " + msg)
    if args.push:
        rc, out, err = run_git(repo, "push")
        if rc:
            die("git push 失败（本地已提交，未上线）：\n" + (err or out))
        print("  [push] 已推送，GitHub Pages 约 1–2 分钟后生效")
    else:
        print("  [tip] 加 --push 或跑 publish.bat 才会推送到线上")


if __name__ == "__main__":
    main()
