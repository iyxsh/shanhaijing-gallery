# 山海灵怪 · 神话漫剧展卷（纯静态展示站）

方向 A「双前端分离」中的**展示端**：面向浏览与分享，只读呈现作品成片、分镜画面墙、角色/场景画廊与剧本。生产编排、通道调度、素材回填仍在工作台 `../shanhaijing-series/` 完成。

- 纯静态、ES Module、无构建链、无后端、无鉴权。
- 数据由脚本从工作台基线 JSON 清洗生成快照；可托管到 GitHub Pages / EdgeOne / 任意静态空间。

## 目录结构

```
gallery-site/
  index.html              # 单页入口（hash 路由：#/ 首页，#/project/<id> 详情）
  css/site.css            # 展卷/画廊视觉基调
  js/app.js               # 路由 + 渲染 + 镜头浮层
  data/projects.json      # 快照（sync.py 生成，勿手改）
  assets/                 # 入包素材（立绘 / 关键帧 / 视频 / 旁白 / 全片）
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

脚本规则：
- 剥离不可托管的源目录引用（`../../` 开头的 `keyframeSource` / `release.finalVideo` / `exports[].path`），不挂 `img/video`；
- 复制工作台内可托管素材（`assets/...`、`out/...`）到 `assets/`，并把快照路径改写为展示站相对路径；
- 单文件超过 25MB 跳过入包（二期走 CDN）；
- 兜底：项目成片未解析到可托管文件时，复用集级成片，或匹配 `out/` 下与项目名对应的 mp4。

## 数据契约（复用工作台模型 v2）

- `collections[]`：合集分组；`projects[]`：项目；`episodes[]`：分集；`shots[]`：分镜条目；`library[]`：全局资产。
- 镜头状态派生：有 `video` → 视频；否则有 `audio` → 旁白；否则有 `keyframe` → 关键帧；否则待补。
- 详情页取值：成片 `release.finalVideo`；分镜墙 `episodes[].shots[]`；角色/场景取自剧本 `script.versions[0].characters/scenes` 与 `library`（按 `usedBy` 归属过滤）。

## 素材边界

- 全片 21MB、两条镜头视频共 18MB 一期入包演示；二期大素材（视频/全片）建议走对象存储/CDN，静态包只留关键帧与立绘。
- 山海经三集目前仅 3 张立绘；精卫 8 镜无关键帧、九尾狐/刑天 0 镜，页面如实显示占位与「分镜待补」。

## 部署（GitHub Pages）

- 仓库：`iyxsh/shanhaijing-gallery`（公开，main 分支根目录）。
- 首次启用：仓库 **Settings → Pages → Source** 选 `Deploy from a branch`，Branch 选 `main` / `(root)`，保存；等待部署后访问 `https://iyxsh.github.io/shanhaijing-gallery/`。
- 后续更新：本地改完跑 `scripts/sync.py` 刷新快照，`git add -A && git commit && git push origin main` 即可，Pages 自动重新部署。

## 二期 / 待办

- 山海经三集素材补齐后回填快照；大素材后续 CDN 化。
- 展示站保持只读；在线编辑与生成不进入本端。
