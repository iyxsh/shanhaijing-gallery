#!/usr/bin/env python3
"""工作台数据/素材 → 纯静态展示站快照。

- 读取 `../shanhaijing-series/data/projects.json`（只读基线，不改工作台）。
- 剥离不可托管的源目录引用（`../../` 开头）：这些路径仅作回填/精修备注，不挂 img/video。
- 复制工作台内可托管素材（`assets/...`、`out/...`）到展示站 `assets/...`，并把快照路径改写为展示站相对路径。
- 输出清洗后的 `gallery-site/data/projects.json`。

用法：
    python3 gallery-site/scripts/sync.py
"""
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # gallery-site/
WB = ROOT.parent / "shanhaijing-series"             # 工作台
SITE = ROOT
WB_DATA = WB / "data" / "projects.json"
OUT_DATA = SITE / "data" / "projects.json"

# 单文件超过该大小（MB）则跳过入包，快照标 hosted=false（二期走 CDN）
SIZE_LIMIT_MB = 25

copied = []
skipped = []


def _dest_for(rel: str) -> Path:
    """工作台内相对路径 → 展示站内目标路径。"""
    if rel.startswith("out/"):
        # out/<file> → assets/<proj-stem>/<file>，proj 由调用方兜底时单独处理
        return SITE / "assets" / "out" / Path(rel).name
    return SITE / rel


def _resolve(rel: str) -> Path | None:
    """在工作台内解析素材文件；裸文件名回退到 portraits / assets 目录。"""
    direct = WB / rel
    if direct.exists():
        return direct
    if "/" not in rel:
        for cand in (WB / "assets" / "portraits" / rel, WB / "assets" / rel):
            if cand.exists():
                return cand
    return None


def clean_asset_path(rel: str, proj_id: str = "") -> str:
    """清洗单条素材路径；返回展示站可托管相对路径，不可托管返回 ''。"""
    if not rel:
        return ""
    rel = rel.strip()
    # 源目录原件：不托管
    if rel.startswith("../../"):
        skipped.append(rel)
        return ""
    src = _resolve(rel)
    if src is None:
        skipped.append(rel)
        return ""
    size_mb = src.stat().st_size / 1024 / 1024
    if size_mb > SIZE_LIMIT_MB:
        skipped.append(f"{rel} ({size_mb:.1f}MB 超限)")
        return ""
    if rel.startswith("out/"):
        dest = SITE / "assets" / proj_id / "full.mp4"
    elif "/" not in rel:
        # 裸文件名回退：按实际所在目录归位到 portraits
        dest = SITE / "assets" / "portraits" / src.name
    else:
        dest = _dest_for(rel)
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    hosted = str(dest.relative_to(SITE)).replace(os.sep, "/")
    copied.append(hosted)
    return hosted


def clean_release(target: dict, proj_id: str) -> None:
    rel = target.get("release") or {}
    if rel.get("finalVideo"):
        rel["finalVideo"] = clean_asset_path(rel["finalVideo"], proj_id)
    kept = []
    for exp in rel.get("exports") or []:
        p = exp.get("path")
        exp["path"] = clean_asset_path(p, proj_id)
        if exp["path"]:
            kept.append(exp)
    rel["exports"] = kept


def clean_assets(assets: dict, proj_id: str) -> None:
    if not isinstance(assets, dict):
        return
    for key in ("portrait", "video"):
        if assets.get(key):
            assets[key] = clean_asset_path(assets[key], proj_id)
    for key in ("characters", "scenes", "props", "keyframes", "frames"):
        arr = assets.get(key) or []
        cleaned = []
        for item in arr:
            if isinstance(item, str):
                cleaned.append(clean_asset_path(item, proj_id))
            elif isinstance(item, dict) and item.get("image"):
                item["image"] = clean_asset_path(item["image"], proj_id)
                cleaned.append(item)
            else:
                cleaned.append(item)
        assets[key] = cleaned


def clean_shot(shot: dict, proj_id: str) -> None:
    for key in ("keyframe", "video", "audio"):
        if shot.get(key):
            shot[key] = clean_asset_path(shot[key], proj_id)
    # 源目录大图备注剥离
    if shot.get("keyframeSource"):
        shot["keyframeSource"] = ""
    shot["hosted"] = bool(shot.get("keyframe") or shot.get("video") or shot.get("audio"))


def fallback_full_video(proj: dict) -> None:
    """兜底：若成片未解析到可托管文件，复用集级成片，或扫描 out/ 匹配 mp4 入包。"""
    rel = proj.setdefault("release", {})
    if rel.get("finalVideo"):
        return
    # 复用任一集级已托管成片
    for ep in proj.get("episodes", []):
        ep_rel = ep.get("release") or {}
        if ep_rel.get("finalVideo"):
            rel["finalVideo"] = ep_rel["finalVideo"]
            return
    out_dir = WB / "out"
    if not out_dir.exists():
        return
    pid = proj["id"]
    # 仅采用文件名含项目 id 前缀的产物，避免把别的项目成片误配进来
    mp4s = [p for p in out_dir.glob("*.mp4") if pid.split("-")[0] in p.name or pid in p.name]
    if not mp4s:
        return
    src = sorted(mp4s, key=lambda p: p.stat().st_size, reverse=True)[0]
    size_mb = src.stat().st_size / 1024 / 1024
    if size_mb > SIZE_LIMIT_MB:
        skipped.append(f"{src.name} ({size_mb:.1f}MB 超限)")
        return
    dest = SITE / "assets" / pid / "full.mp4"
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dest)
    rel["finalVideo"] = str(dest.relative_to(SITE)).replace(os.sep, "/")
    copied.append(rel["finalVideo"])
    rel.setdefault("exports", []).append({
        "kind": "film",
        "path": rel["finalVideo"],
        "durationSec": None,
        "resolution": "",
        "createdAt": "",
        "note": "工作台合成兜底全片（Ken Burns）",
    })


def main() -> None:
    data = json.loads(WB_DATA.read_text(encoding="utf-8"))

    for proj in data.get("projects", []):
        pid = proj["id"]
        clean_assets(proj.get("assets") or {}, pid)
        clean_release(proj, pid)
        for ep in proj.get("episodes", []):
            clean_assets(ep.get("assets") or {}, pid)
            clean_release(ep, pid)
            for shot in ep.get("shots", []):
                clean_shot(shot, pid)
        fallback_full_video(proj)

    for item in data.get("library", []):
        if item.get("image"):
            item["image"] = clean_asset_path(item["image"], item.get("id", ""))

    OUT_DATA.parent.mkdir(parents=True, exist_ok=True)
    OUT_DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"快照写入: {OUT_DATA.relative_to(ROOT.parent)}")
    print(f"入包素材 {len(copied)} 项；跳过 {len(skipped)} 项。")
    for s in skipped:
        print(f"  - 跳过: {s}")


if __name__ == "__main__":
    main()
