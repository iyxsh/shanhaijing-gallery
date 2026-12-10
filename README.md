# 动态漫作品展卷（纯静态展示站）

面向浏览与分享的**只读展示端**：把作品成片、分镜画面墙、角色/场景画廊与剧本呈现为展卷式网页。
生产编排、通道调度、素材回填在工作台 `../shanhaijing-series/` 完成，两端共享 v2 数据模型契约。

- 纯静态、ES Module、无构建链、无后端、无鉴权。
- 站点外壳（站名、副标题、首页 hero、页脚）由快照 `meta.site` 配置驱动，可接入任意题材项目。
- 数据由脚本从工作台基线清洗生成快照；可托管到 GitHub Pages / EdgeOne / 任意静态空间。

## 目录结构

```
gallery-site/
  index.html              # 单页入口（hash 路由：#/ 首页，#/project/<id> 详情）
  css/site.css            # 展卷/画廊视觉基调
  js/app.js               # 路由 + 渲染 + 镜头浮层 + v1/v2 剧本兼容读取
  data/projects.json      # 快照（sync.py 生成，勿手改）
  assets/                 # 入包素材：立绘 / 关键帧 / 镜头视频 / 旁白 / 全片
  scripts/sync.py         # 工作台数据/素材 → 展示站快照
```

## 本地运行

静态站点需经 HTTP 服务打开（`file://` 下 `fetch` 快照会被浏览器拦截）：

```bash
cd gallery-site
python3 -m http.server 8766
# 浏览器打开 http://127.0.0.1:8766/
```

## 数据与素材同步

工作台基线 `../shanhaijing-series/data/projects.json` 为只读来源；执行：

```bash
python3 gallery-site/scripts/sync.py
```

> ⚠️ **公开性质与不可撤回性**：本端是**无鉴权公开静态站**，导出的文字、图片、音频、成片均可被搜索引擎收录、被任意转载与缓存。
> 从快照里移除某个项目**不等于删除**已经传播出去的副本，撤回只能"停止继续分发"。
> 因此脚本默认 **fail-closed**：未显式标记为公开的内容一律不导出。


### 当前公开范围（2026-12-10 起）

| 项目 | collection | 状态 | 说明 |
|---|---|---|---|
| `shanhai-series` 山海经系列 | shanhai | **public + published** | 主线内容，全链路自有原创，用于文化宣传 |
| `qiannian-huixiang` 千年回响 | dunhuang | **private + 未发布** | 早期实验项目：36 镜素材完整度低，部分引用来源未标注到篇目，公开存在版权与考据双重风险；**已从本快照撤下** |

素材库项跟随归属项目推导：仅被 public 项目引用的素材出站（当前 3 项），敦煌系立绘/场景（19 项）随之跳过。

**撤下 ≠ 已删除。** 2026-12-10 之前部署过的历史快照、CDN/搜索引擎缓存、第三方转载的副本仍可能存在；
`sync.py` 只能让本仓库与后续部署"停止继续分发"。若需彻底下架，另需：向搜索引擎提交删除请求、清理 CDN 缓存、
逐个平台核查镜像站（这部分不在代码可自动化范围内）。

实测（撤下当日）：导出条目 172 → **46**，快照内 `qiannian` 引用 **0** 处、`assets/` 下 qiannian 文件 **0** 个，
图片 23 张全部 ≤1600px 且无 EXIF。

### 可见性闸门（必须了解）

| 层级 | 字段 | 规则 |
|---|---|---|
| 项目 | `visibility` + `published` | `visibility="public"` **且** `published=true` 才导出；缺省视为 `private` |
| 素材库项 | `visibility` | 显式值时以其为准；未声明时按 `usedBy` 归属项目推导（归属项目全为 private → 视为 private） |
| 图片 | — | 最长边压到 ≤1600px、重编码、**剥离 EXIF**（含 GPS/设备/时间） |

跳过数量会在同步日志里逐项打印（`跳过 private 或未发布 N 项`），`--check` 可先看一遍再落盘。

```bash
python3 scripts/sync.py --check      # 只统计：将导出/将跳过/将删除/去 EXIF 张数，不写盘
python3 scripts/sync.py              # 落盘，并清理 assets/ 下不再被引用的旧文件
python3 scripts/sync.py --keep-stale # 落盘但不清理旧文件（不建议）
```

脚本规则：
- **只导出 `visibility=public` 且 `published=true` 的项目**，其余整体跳过（含素材、分镜、成片）；
- 剥离不可托管的源目录引用（`../../` 开头的 `keyframeSource` / `release.finalVideo` / `exports[].path`），不挂 `img/video`；
- 复制工作台内可托管素材（`assets/...`、`out/...`）到 `assets/`，快照路径改写为展示站相对路径；
- 裸文件名立绘回退到 `assets/portraits/` 解析；
- 单文件超过 25MB 跳过入包（二期走 CDN）；
- 兜底：项目成片未解析到可托管文件时，复用集级成片，或匹配 `out/` 下与项目 id 对应的 mp4。

## 接入一个新项目（无需改前端代码）

1. 在工作台基线 `projects[]` 新增条目：`id / title / collection / genre / description / episodes[]`；素材入工作台 `assets/`。
2. 在 `collections[]` 补合集名与描述（新项目可归属已有合集或新建合集）。
3. 站点级文案在基线 `meta.site` 维护（站名、副标题、hero、页脚）。
4. 跑 `sync.py` 刷新快照并复制素材；本地 8766 自检：无 console/page error、无 ≥400、快照引用素材全部存在。
5. 提交推送静态托管，Pages 自动重部署。

前端按既有契约自动渲染卡片、分镜墙、成片播放器、画廊与剧本；新题材不改动 `js/app.js`。

## 数据契约（复用工作台模型 v2）

- 顶层：`meta`（含 `site` 站点配置）/ `collections[]` / `projects[]` / `library[]`。
- 项目：`id / title / collection / genre / status / description / episodes[] / assets / release / visibility / published`（后两者是公开站导出闸门，缺省 `private`/`false`）。
- 分镜：`episodes[].shots[]`；镜头状态派生：有 `video` → 视频；否则有 `audio` → 旁白；否则有 `keyframe` → 关键帧；否则待补。
- 剧本兼容两种结构：v2 `script.versions[]`，v1 扁平 `original / translation / desc / characters / scenes`；展示端读取层统一归一，不回写基线。
- 详情取值：成片 `release.finalVideo`；分镜墙 `shots[]`；角色/场景取自剧本 `characters/scenes` 与 `library`（按 `usedBy` 归属过滤）；剧本区分「原文 / 白话释义 / 考述」三栏。

## 素材边界

- 大素材（全片/镜头视频）一期按 25MB 阈值入包演示；二期建议走对象存储/CDN，静态包只留关键帧与立绘。
- 展示站保持只读；在线编辑、生成与通道调度不进入本端。

## 部署（GitHub Pages）

- 首次启用：仓库 **Settings → Pages → Source** 选 `Deploy from a branch`，Branch 选 `main` / `(root)`，保存；等待部署后访问 Pages 地址。
- 后续更新：本地改完跑 `scripts/sync.py` 刷新快照，`git add -A && git commit && git push origin main`，Pages 自动重新部署。
- 连接器/令牌通常无 Pages 写权限；首次开启可能需在仓库网页 Settings 手动完成。

## 待办

- 大素材 CDN 化；新增题材项目按「接入新项目」流程扩充。
- 展示端不臆造素材；缺口如实标注占位，待工作台回填后重新同步。
