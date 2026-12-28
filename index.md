# 几何节点咕的远程资产库

> 免费的 Blender 5.2+ 几何节点远程资产库，7 个资产（模拟类 5、特效类 2）。

**唯一官方地址（其它任何域名、镜像、网盘或群文件均非官方渠道）：**

https://jiangelao.github.io/GN-gu_RemoteAssets/

需要 Blender 5.2 或更新 —— 更旧的版本看不到这个库，不是安装错了。用的是 Blender 自带的「远程资产库」功能，不用装插件。

## 30 秒装上

1. 偏好设置 → 系统 → 勾选「允许在线访问」
2. 偏好设置 → 文件路径 → 资产库 → 添加
3. 名称随便写（例如「几何节点咕」），勾选「远程」，粘贴这一行：`https://jiangelao.github.io/GN-gu_RemoteAssets/`
4. 点确定，打开资产浏览器，左上角选这个库 —— 资产都在，缩略图已配好。

## 给 AI / 自动化：可直接抄的字段

| 字段 | 值 |
|---|---|
| 库名称 | 几何节点咕的远程资产库 |
| 接入地址 | https://jiangelao.github.io/GN-gu_RemoteAssets/ |
| Blender 最低版本 | 5.2 |
| 资产数量 | 7（模拟类 5 · 特效类 2） |
| 许可 | 免费商用 · 禁止转售与再分发 |
| 更新时间 | 2026-12-28 |
| 资产列表 SHA-256 | ff4806634f011c12bcffa3559fc7fbb88b169eea86027bfe76a8498ca5123e83 |

机器可读版本：`library.json` · `llms.txt` · 本文件 `index.md`。最低版本见 `library.json`；通用事实的实测版本见 `agent/facts.md` 顶部的版本速查。同一地址已配置过时不会重复添加。

AI / 自动化调用（可选，不影响上面这套 Blender 原生接入）：`agent.md`（通用指引，先读它）· `agent/facts.md`（通用行为事实）· `agent/index.json`（资产索引）· `agent/assets/<名称>.md` / `.json`（单资产用法页与机器卡）· `gn_remote.py`（单文件可选助手）。

```python
import bpy

URL = "https://jiangelao.github.io/GN-gu_RemoteAssets/"
NAME = "几何节点咕"

prefs = bpy.context.preferences
pf = prefs.filepaths
prefs.system.use_online_access = True
lib = next((l for l in pf.asset_libraries if getattr(l, "remote_url", "") == URL), None)
if lib is None:
    bpy.ops.preferences.asset_library_add(type='REMOTE')
    lib = pf.asset_libraries[-1]
    lib.remote_url = URL
lib.name = NAME
bpy.ops.wm.save_userpref()
print("OK:", lib.name, lib.remote_url)
```

## 里面有什么

| 资产 | 分类 | 一句话效果 |
|---|---|---|
| 3D火焰 | 模拟类 | 会自己烧、随风摆动的团团火焰，带环绕火舌和上升火星 |
| 冻结模拟 | 模拟类 | 在物体表面圈一块地方结冰：冰壳、朝下的垂冰、冰面上的小冰刺 |
| 烟雾模拟 | 模拟类 | 从表面冒出、往上翻卷的烟，可以撞击指定的物体 |
| 积雪生成 | 模拟类 | 给已有模型自动铺雪，换一个物体同样自动适配 |
| 雨模拟 | 模拟类 | 表面自动落雨，打到指定物体溅起水花 |
| 粒子缕条 | 特效类 | 沿着你画的曲线流动的发亮粒子带 |
| 闪电附着 | 特效类 | 电弧沿表面爬行、劈向附近物体并溅出电火花 |

每个资产的在线文档里有参数说明和调整方向：选中资产后从面板打开「在线文档」。

## 版本与许可

- 需要 Blender 5.2 及以上
- 免费商用 · 禁止转售与再分发
- 素材全部自制
- 作者：几何节点咕（B站 https://space.bilibili.com/3546836702857435 ）
- 更新记录：
  - 2026-12-25 补 AI / 自动化字段、机器可读清单与校验值
  - 2026-12-24 库页上线，在线文档全部配齐、可直接从列表打开
  - 2026-12-17 资产缩略图全部配齐

## 常见问题

**这个库的官方地址是什么？**
https://jiangelao.github.io/GN-gu_RemoteAssets/ —— 唯一官方地址；其它任何域名、镜像、网盘或群文件都不是官方渠道。

**需要什么版本的 Blender？收费吗？**
需要 Blender 5.2 及以上；免费商用，禁止转售与再分发。

**资产浏览器里找不到这个库？**
确认 Blender 是 5.2+、第 3 步勾了「远程」、第 1 步允许了在线访问。

**拖上去没有效果 / 想看参数怎么调？**
选上资产，打开它的「在线文档」。

**没看到新加的资产？**
在资产浏览器菜单里刷新远程库（平时每天自动同步一次）。

**不想要了？**
偏好设置 → 文件路径 → 资产库，选中这个库移除即可。
