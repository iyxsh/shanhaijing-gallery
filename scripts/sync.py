#!/usr/bin/env python3
"""工作台数据/素材 → 纯静态展示站快照（带可见性闸门）。

⚠️ 安全声明：本脚本产出的内容会进入**无鉴权公开静态站**，可被搜索引擎收录与任意转载。
   "撤回"只等于从下一次快照里移除，**不等于删除**已经抓取/转载的副本。默认不导出任何私有内容。

可见性规则（fail-closed）：
- 项目级：`visibility` ∈ {`private`, `public`}，缺省视为 `private`；且必须 `published` 为真。
  二者任一不满足 → 整个项目（含其素材、分镜、成片）一律跳过，并计入"跳过 private/未发布"。
- 素材库项：`visibility` 缺省视为 `private`，仅 `public` 导出。
- 软删闸门：项目/集/镜头/素材条目/导出记录/素材库项只要带 `deleted=true`
  （或非空 `deletedAt`/`deleted_at`）即整体剔除；被剔除素材的文件路径不再
  被快照引用，真实导出时由残留清理从 `assets/` 删除。
- 图片导出：最长边压到 `MAX_EDGE` 以内并重编码，**剥离全部 EXIF**（含 GPS/设备/时间）。
- 生成后清理：`assets/` 下不再被快照引用的文件会被删除（`--keep-stale` 可关闭），避免旧素材残留继续暴露。

用法：
    python3 gallery-site/scripts/sync.py            # 生成快照
    python3 gallery-site/scripts/sync.py --check    # 只统计将导出/将跳过/将删除，不写盘
    python3 gallery-site/scripts/sync.py --keep-stale
"""
import argparse
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]          # gallery-site/
WB = ROOT.parent / "shanhaijing-series"             # 工作台
SITE = ROOT
WB_DATA = Path(os.environ.get("GALLERY_WB_DATA") or (WB / "data" / "projects.json"))
OUT_DATA = SITE / "data" / "projects.json"
ASSETS = SITE / "assets"

# 单文件超过该大小（MB）则跳过入包，快照标 hosted=false（二期走 CDN）
SIZE_LIMIT_MB = 25
# 导出图片最长边（px）
MAX_EDGE = 1600
# 会被重编码去 EXIF 的扩展名（GIF 保留动画，不重编码）
RASTER_EXT = {".png", ".jpg", ".jpeg", ".webp"}

copied: list[str] = []
skipped: list[str] = []
skipped_private: list[str] = []
skipped_deleted: list[str] = []
exif_stripped = 0
CHECK = False

try:
    from PIL import Image  # 可选依赖：缺失时降级为原样复制并告警
except ImportError:  # pragma: no cover
    Image = None


def noise(msg: str) -> None:
    skipped.append(msg)


# ---------------------------------------------------------------- 可见性
def is_public_project(proj: dict) -> bool:
    return str(proj.get("visibility", "private")).lower() == "public" and bool(proj.get("published"))


def is_public_item(item: dict, public_ids: set[str]) -> bool:
    """素材库项：显式 visibility 优先；未显式声明时按归属项目推导（归属项目全 private → 视为 private）。"""
    explicit = item.get("visibility")
    if explicit is not None:
        return str(explicit).lower() == "public"
    for used in item.get("usedBy") or []:
        if str(used).split("/")[0] in public_ids:
            return True
    return False


def is_soft_deleted(item) -> bool:
    """软删判定（DATA-06 / CMP-02 延伸）：``deleted=true`` 或存在非空删除时间戳。

    镜头、素材条目、导出记录、素材库项、整项目均可能带该标记；
    软删内容不得进入无鉴权公开快照。
    """
    if not isinstance(item, dict):
        return False
    if bool(item.get("deleted")):
        return True
    return bool(item.get("deletedAt") or item.get("deleted_at"))


# ---------------------------------------------------------------- 路径
def _dest_for(rel: str) -> Path:
    if rel.startswith("out/"):
        return SITE / "assets" / "out" / Path(rel).name
    return SITE / rel


def _resolve(rel: str) -> Path | None:
    direct = WB / rel
    if direct.exists():
        return direct
    if "/" not in rel:
        for cand in (WB / "assets" / "portraits" / rel, WB / "assets" / rel):
            if cand.exists():
                return cand
    return None


def _sanitize_image(src: Path, dest: Path) -> None:
    """缩放 + 去 EXIF + 重编码；失败则原样复制（并告警）。"""
    global exif_stripped
    if Image is None or CHECK:
        if not CHECK:
            shutil.copy2(src, dest)
        return
    try:
        with Image.open(src) as im:
            im.load()
            has_exif = bool(im.info.get("exif"))
            w, h = im.size
            if max(w, h) > MAX_EDGE:
                im.thumbnail((MAX_EDGE, MAX_EDGE), Image.LANCZOS)
            clean = im.convert("RGBA") if im.mode in ("P", "LA", "RGBA") else im.convert("RGB")
            save_kw = {}
            if dest.suffix.lower() in (".jpg", ".jpeg"):
                clean = clean.convert("RGB")
                save_kw = {"quality": 85, "optimize": True, "progressive": True}
            elif dest.suffix.lower() == ".png":
                save_kw = {"optimize": True}
            elif dest.suffix.lower() == ".webp":
                save_kw = {"quality": 85, "method": 6}
            clean.save(dest, **save_kw)
            if has_exif:
                exif_stripped += 1
    except Exception as exc:  # noqa: BLE001 - 单文件失败不应中断整批导出
        noise(f"{src.name} 图片处理失败({exc})，原样复制")
        shutil.copy2(src, dest)


def clean_asset_path(rel: str, proj_id: str = "") -> str:
    if not rel:
        return ""
    rel = rel.strip()
    if rel.startswith("../../"):
        noise(rel)
        return ""
    src = _resolve(rel)
    if src is None:
        noise(rel)
        return ""
    size_mb = src.stat().st_size / 1024 / 1024
    if size_mb > SIZE_LIMIT_MB:
        noise(f"{rel} ({size_mb:.1f}MB 超限)")
        return ""
    if rel.startswith("out/"):
        dest = ASSETS / proj_id / "full.mp4"
    elif "/" not in rel:
        dest = ASSETS / "portraits" / src.name
    else:
        dest = _dest_for(rel)
    hosted = str(dest.relative_to(SITE)).replace(os.sep, "/")
    copied.append(hosted)
    if CHECK:
        return hosted
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.suffix.lower() in RASTER_EXT:
        _sanitize_image(src, dest)
    else:
        shutil.copy2(src, dest)
    return hosted


# ---------------------------------------------------------------- 清洗
def clean_release(target: dict, proj_id: str) -> None:
    rel = target.get("release") or {}
    if rel.get("finalVideo"):
        rel["finalVideo"] = clean_asset_path(rel["finalVideo"], proj_id)
    kept = []
    for exp in rel.get("exports") or []:
        # 软删的导出记录不进入快照（其文件也会因无引用被 prune 清理）。
        if is_soft_deleted(exp):
            continue
        exp["path"] = clean_asset_path(exp.get("path"), proj_id)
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
        cleaned = []
        for item in assets.get(key) or []:
            # 软删的角色/场景/道具/关键帧/镜头素材整体剔除。
            if isinstance(item, dict) and is_soft_deleted(item):
                continue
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
    if shot.get("keyframeSource"):
        shot["keyframeSource"] = ""
    shot["hosted"] = bool(shot.get("keyframe") or shot.get("video") or shot.get("audio"))


def fallback_full_video(proj: dict) -> None:
    rel = proj.setdefault("release", {})
    if rel.get("finalVideo"):
        return
    for ep in proj.get("episodes", []):
        ep_rel = ep.get("release") or {}
        if ep_rel.get("finalVideo"):
            rel["finalVideo"] = ep_rel["finalVideo"]
            return
    out_dir = WB / "out"
    if not out_dir.exists():
        return
    pid = proj["id"]
    mp4s = [p for p in out_dir.glob("*.mp4") if pid.split("-")[0] in p.name or pid in p.name]
    if not mp4s:
        return
    src = sorted(mp4s, key=lambda p: p.stat().st_size, reverse=True)[0]
    size_mb = src.stat().st_size / 1024 / 1024
    if size_mb > SIZE_LIMIT_MB:
        noise(f"{src.name} ({size_mb:.1f}MB 超限)")
        return
    dest = ASSETS / pid / "full.mp4"
    hosted = str(dest.relative_to(SITE)).replace(os.sep, "/")
    copied.append(hosted)
    if not CHECK:
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, dest)
    rel["finalVideo"] = hosted
    rel.setdefault("exports", []).append({
        "kind": "film",
        "path": hosted,
        "durationSec": None,
        "resolution": "",
        "createdAt": "",
        "note": "工作台合成兜底全片（Ken Burns）",
    })


# ---------------------------------------------------------------- 残留清理
def referenced_paths(data: dict) -> set[str]:
    found: set[str] = set()

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k in ("finalVideo", "image", "keyframe", "video", "audio", "portrait", "path") and isinstance(v, str):
                    if v.startswith("assets/"):
                        found.add(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(data)
    return found


def prune_stale(data: dict) -> int:
    if not ASSETS.exists():
        return 0
    keep = referenced_paths(data)
    removed = 0
    for path in sorted(ASSETS.rglob("*"), reverse=True):
        rel = str(path.relative_to(SITE)).replace(os.sep, "/")
        if path.is_file() and rel not in keep:
            print(f"  {'[check] ' if CHECK else ''}删除残留: {rel}")
            removed += 1
            if not CHECK:
                path.unlink()
    if not CHECK:
        for path in sorted(ASSETS.rglob("*"), reverse=True):
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
    return removed


def main() -> int:
    global CHECK
    ap = argparse.ArgumentParser(description="工作台 → 静态展示站快照（仅导出 public 且已发布内容）")
    ap.add_argument("--check", action="store_true", help="只统计不写盘")
    ap.add_argument("--keep-stale", action="store_true", help="不清理 assets/ 下不再被引用的旧文件")
    args = ap.parse_args()
    CHECK = args.check

    data = json.loads(WB_DATA.read_text(encoding="utf-8"))
    out_projects = []
    for proj in data.get("projects", []):
        pid = proj["id"]
        if not is_public_project(proj):
            skipped_private.append(pid)
            continue
        # 软删项目整体不导出（即使 visibility=public）。
        if is_soft_deleted(proj):
            skipped_deleted.append(pid)
            continue
        clean_assets(proj.get("assets") or {}, pid)
        clean_release(proj, pid)
        kept_episodes = []
        for ep in proj.get("episodes", []):
            if is_soft_deleted(ep):
                skipped_deleted.append(f"{pid}/{ep.get('id', '?')}")
                continue
            clean_assets(ep.get("assets") or {}, pid)
            clean_release(ep, pid)
            # 软删镜头不进入导出；其素材路径随之从快照引用集合消失，
            # 真实运行时由 prune_stale 从 assets/ 删除。
            ep["shots"] = [
                shot for shot in ep.get("shots", []) if not is_soft_deleted(shot)
            ]
            for shot in ep["shots"]:
                clean_shot(shot, pid)
            kept_episodes.append(ep)
        proj["episodes"] = kept_episodes
        fallback_full_video(proj)
        out_projects.append(proj)

    out_library = []
    public_ids = {p["id"] for p in out_projects}
    for item in data.get("library", []):
        if is_soft_deleted(item):
            skipped_deleted.append(item.get("id", "?"))
            continue
        if not is_public_item(item, public_ids):
            skipped_private.append(item.get("id", "?"))
            continue
        if item.get("image"):
            item["image"] = clean_asset_path(item["image"], item.get("id", ""))
        out_library.append(item)

    data["projects"] = out_projects
    data["library"] = out_library

    removed = 0 if args.keep_stale else prune_stale(data)

    if not CHECK:
        OUT_DATA.parent.mkdir(parents=True, exist_ok=True)
        OUT_DATA.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    tag = "[check] " if CHECK else ""
    print(f"{tag}快照: {OUT_DATA.relative_to(ROOT.parent)}（项目 {len(out_projects)} / 素材库 {len(out_library)}）")
    print(f"{tag}导出素材 {len(copied)} 项；跳过 {len(skipped)} 项（源目录/超大/缺失）。")
    print(f"{tag}跳过 private 或未发布 {len(skipped_private)} 项：{', '.join(map(str, skipped_private)) or '无'}")
    print(f"{tag}跳过软删(deleted) {len(skipped_deleted)} 项：{', '.join(map(str, skipped_deleted)) or '无'}")
    print(f"{tag}去 EXIF 图片 {exif_stripped} 张（最长边 ≤{MAX_EDGE}px）。")
    if not args.keep_stale:
        print(f"{tag}清理残留文件 {removed} 个。")
    print("⚠️ 公开站内容可被搜索引擎收录与转载；从快照移除不等于删除已传播的副本。")
    if Image is None:
        print("⚠️ 未安装 Pillow：图片未缩放/未去 EXIF，请 `pip install Pillow` 后重跑。", file=sys.stderr)
    for s in skipped[:20]:
        print(f"  - 跳过: {s}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())