/* 动态漫作品展卷 —— 纯静态通用展示站 */
const app = document.getElementById("app");
const modalRoot = document.getElementById("modal-root");

let DATA = null;

/* 站点级配置（快照 meta.site，缺省回退通用文案） */
const SITE_FALLBACK = {
  title: "动态漫作品展卷",
  subtitle: "系列动态漫作品与分镜画廊",
  heroTitle: "观卷中万象，览壁上生灵",
  heroDesc: "系列动态漫作品：以分镜画面墙呈现每一镜的构图与旁白，附成片预览、角色与场景画廊。",
  footer: "画面为基于文献意象的风格化再创作，非考古复原。",
};
const site = () => ({ ...SITE_FALLBACK, ...(DATA?.meta?.site || {}) });

/* 兼容 v2 versions[] 与 v1 扁平结构，统一取剧本字段 */
function resolveScript(ep) {
  const sc = ep.script || {};
  const v = sc.versions?.[sc.currentVersion ?? 0] || sc.versions?.[0] || null;
  return {
    text: v?.text || sc.original || "",
    translation: v?.translation || sc.translation || "",
    desc: v?.desc || sc.desc || "",
    characters: v?.characters || sc.characters || [],
    scenes: v?.scenes || sc.scenes || [],
  };
}

/* ---------- 工具 ---------- */
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

function shotStatus(shot) {
  if (shot.video) return "video";
  if (shot.audio) return "audio";
  if (shot.keyframe) return "keyframe";
  return "draft";
}
const STATUS_LABEL = { video: "视频", audio: "旁白", keyframe: "关键帧", draft: "待补" };

function collectionName(id) {
  const c = (DATA.collections || []).find((x) => x.id === id);
  return c?.name || id || "未分组";
}

function epShots(ep) {
  return ep.shots || [];
}

function projectCover(proj) {
  if (proj.assets?.portrait) return proj.assets.portrait;
  for (const ep of proj.episodes || []) {
    if (ep.assets?.portrait) return ep.assets.portrait;
    const kf = ep.shots?.find((s) => s.keyframe)?.keyframe;
    if (kf) return kf;
  }
  return "";
}

function shotCover(shot) {
  return shot.keyframe || "";
}

/* ---------- 占位图（内联 SVG data URI） ---------- */
function placeholderMark(text) {
  return `<span class="cover-mark">${esc(text || "卷")}</span>`;
}

/* ---------- 首页 ---------- */
function renderHome() {
  const grouped = {};
  for (const proj of DATA.projects) {
    (grouped[proj.collection || "other"] ||= []).push(proj);
  }

  const blocks = Object.entries(grouped)
    .map(([cid, projs]) => {
      const col = (DATA.collections || []).find((c) => c.id === cid);
      const cards = projs.map(projCard).join("");
      return `
        <section class="collection">
          <div class="collection-head">
            <span class="collection-name">${esc(collectionName(cid))}</span>
            <span class="collection-desc">${esc(col?.desc || "")}</span>
          </div>
          <div class="grid">${cards}</div>
        </section>`;
    })
    .join("");

  const s = site();
  app.innerHTML = `
    <section class="hero">
      <h1 class="hero-title">${esc(s.heroTitle)}</h1>
      <p class="hero-desc">${esc(s.heroDesc)}</p>
    </section>
    ${blocks}`;
}

function projCard(proj) {
  const cover = projectCover(proj);
  const shots = (proj.episodes || []).flatMap((e) => epShots(e));
  const kf = shots.filter((s) => s.keyframe).length;
  const vd = shots.filter((s) => s.video).length;
  const badges = `
        <div class="proj-badges">
          <span class="badge genre">${esc(proj.genre || "作品")}</span>
          <span class="badge">${esc(proj.status === "done" ? "已完成" : "制作中")}</span>
        </div>`;
  const coverHtml = cover
    ? `<div class="proj-cover" style="background-image:url('${esc(cover)}')">${badges}</div>`
    : `<div class="proj-cover placeholder">${placeholderMark(proj.title.slice(0, 1))}${badges}</div>`;
  return `
    <a class="proj-card" href="#/project/${esc(proj.id)}">
      ${coverHtml}
      <div class="proj-body">
        <div class="proj-title">${esc(proj.title)}</div>
        <p class="proj-desc">${esc(proj.description || "")}</p>
        <div class="proj-meta">
          <span>镜头 <strong>${shots.length}</strong></span>
          <span>关键帧 <strong>${kf}</strong></span>
          <span>视频 <strong>${vd}</strong></span>
        </div>
      </div>
    </a>`;
}

/* ---------- 详情 ---------- */
function renderProject(projId) {
  const proj = DATA.projects.find((p) => p.id === projId);
  if (!proj) {
    app.innerHTML = `<div class="empty-tip">未找到该作品。<a href="#/">返回卷目</a></div>`;
    return;
  }

  const episodesHtml = (proj.episodes || []).map((ep) => episodeBlock(proj, ep)).join("");
  const galleryHtml = galleryBlock(proj);
  const scriptHtml = scriptBlock(proj);

  // 项目级成片仅在没有任何集级成片时显示，避免与集级播放器重复
  const epHasFilm = (proj.episodes || []).some((e) => e.release?.finalVideo);
  const projFilm = !epHasFilm && proj.release?.finalVideo
    ? filmPlayer(proj.release.finalVideo)
    : "";

  app.innerHTML = `
    <button class="back-btn" type="button" onclick="location.hash='/'">← 返回卷目</button>
    <header class="detail-head">
      <div class="detail-sub">
        <span class="badge genre">${esc(proj.genre || "作品")}</span>
        <span class="badge">${esc(proj.status === "done" ? "已完成" : "制作中")}</span>
      </div>
      <h1 class="detail-title">${esc(proj.title)}</h1>
      <p class="detail-desc">${esc(proj.description || "")}</p>
      <div class="detail-source">题材：${esc(collectionName(proj.collection))}${proj.source?.platform ? ` · 同源平台 ${esc(proj.source.platform)}` : ""}</div>
    </header>
    ${projFilm ? `<section class="section"><h2 class="section-title">成片预览</h2>${projFilm}</section>` : ""}
    ${episodesHtml}
    ${galleryHtml}
    ${scriptHtml}`;
}

function filmPlayer(src) {
  return `
    <div class="film-player">
      <video controls preload="metadata" src="${esc(src)}"></video>
    </div>`;
}

function episodeBlock(proj, ep) {
  const meta = ep.meta || {};
  const shots = epShots(ep);
  const film = ep.release?.finalVideo ? filmPlayer(ep.release.finalVideo) : "";

  const shotCards = shots.length
    ? shots.map(shotCard).join("")
    : `<div class="empty-tip">本分镜待补，暂无镜头画面。</div>`;

  return `
    <section class="section">
      <h2 class="section-title">${esc(meta.title || "分镜")}${meta.classic ? ` · ${esc(meta.classic)}` : ""}</h2>
      ${film}
      <div class="shot-grid" style="margin-top:18px">${shotCards}</div>
    </section>`;
}

function shotCard(shot) {
  const st = shotStatus(shot);
  const cover = shotCover(shot);
  const thumb = cover
    ? `<div class="shot-thumb" style="background-image:url('${esc(cover)}')"></div>`
    : `<div class="shot-thumb placeholder">${placeholderMark("镜")}</div>`;
  const line = shot.subtitle || shot.dialogue || "";
  return `
    <div class="shot-card" data-shot="${esc(shot.no)}">
      ${thumb}
      <span class="shot-no">镜 ${String(shot.no).padStart(2, "0")}</span>
      <span class="shot-status pill ${st}">${STATUS_LABEL[st]}</span>
      <div class="shot-info">
        <div class="shot-scene">${esc(shot.scene || "")} · ${esc(shot.shotSize || "")}</div>
        <div class="shot-action">${esc(shot.action || "")}</div>
        ${line ? `<div class="shot-line">「${esc(line)}」</div>` : ""}
      </div>
    </div>`;
}

/* 角色 / 场景画廊：优先剧本角色，叠加全局 library 归属本项目的条目 */
function galleryBlock(proj) {
  const chars = [];
  const seen = new Set();
  for (const ep of proj.episodes || []) {
    const sc = resolveScript(ep);
    for (const c of sc.characters) {
      if (!c?.name || seen.has(c.name)) continue;
      seen.add(c.name);
      chars.push({ name: c.name, desc: [c.role, c.appearance].filter(Boolean).join("；"), source: "剧本设定" });
    }
  }
  const lib = (DATA.library || []).filter((x) =>
    (x.usedBy || []).some((u) => u.startsWith(proj.id + "/"))
  );
  const libCards = lib.map((x) => `
    <div class="gallery-card">
      ${x.image
        ? `<div class="gallery-img" style="background-image:url('${esc(x.image)}')"></div>`
        : `<div class="gallery-img placeholder">${placeholderMark("像")}</div>`}
      <div class="gallery-body">
        <div class="gallery-name">${esc(x.name)}</div>
        <div class="gallery-desc">${esc(x.desc || "")}</div>
        <div class="gallery-source">${esc(x.source || "")}</div>
      </div>
    </div>`).join("");
  const charCards = chars.map((c) => `
    <div class="gallery-card">
      <div class="gallery-img placeholder">${placeholderMark("人")}</div>
      <div class="gallery-body">
        <div class="gallery-name">${esc(c.name)}</div>
        <div class="gallery-desc">${esc(c.desc)}</div>
      </div>
    </div>`).join("");

  if (!lib.length && !chars.length) {
    return `<section class="section"><h2 class="section-title">角色与场景</h2><div class="empty-tip">角色与场景设定待补。</div></section>`;
  }
  return `
    <section class="section">
      <h2 class="section-title">角色与场景画廊</h2>
      <div class="gallery-grid">${charCards}${libCards}</div>
    </section>`;
}

function scriptBlock(proj) {
  const texts = [], translations = [], descs = [], chars = [];
  const charSeen = new Set();
  for (const ep of proj.episodes || []) {
    const sc = resolveScript(ep);
    if (sc.text) texts.push(sc.text);
    if (sc.translation) translations.push(sc.translation);
    if (sc.desc) descs.push(sc.desc);
    for (const c of sc.characters) {
      if (c?.name && !charSeen.has(c.name)) {
        charSeen.add(c.name);
        chars.push(c);
      }
    }
  }
  if (!texts.length && !translations.length && !descs.length && !chars.length) {
    return `<section class="section"><h2 class="section-title">剧本与人物</h2><div class="empty-tip">剧本待补。</div></section>`;
  }
  const charLineup = chars.map((c) => `
    <div class="char-item">
      <div class="char-name">${esc(c.name)}</div>
      <div class="char-role">${esc(c.role || "")}</div>
      <div class="char-appearance">${esc(c.appearance || "")}</div>
    </div>`).join("");
  return `
    <section class="section">
      <h2 class="section-title">剧本与人物</h2>
      <div class="script-panel">
        ${texts.length ? `<div class="script-text"><div class="script-label">原文</div>${texts.map(esc).join("<br/>")}</div>` : ""}
        ${translations.length ? `<div class="script-translation"><div class="script-label">白话释义</div>${translations.map(esc).join("<br/>")}</div>` : ""}
        ${descs.length ? `<div class="script-desc"><div class="script-label">考述</div>${descs.map(esc).join("<br/>")}</div>` : ""}
        ${charLineup ? `<div class="char-lineup">${charLineup}</div>` : ""}
      </div>
    </section>`;
}

/* ---------- 镜头浮层 ---------- */
function openShotModal(proj, shotNo) {
  let shot = null;
  for (const ep of proj.episodes || []) {
    shot = ep.shots?.find((s) => Number(s.no) === Number(shotNo)) || shot;
  }
  if (!shot) return;
  const st = shotStatus(shot);
  let media = "";
  if (shot.video) {
    media = `<video controls preload="metadata" src="${esc(shot.video)}"></video>`;
  } else if (shot.keyframe) {
    media = `<img src="${esc(shot.keyframe)}" alt="镜 ${esc(shot.no)}" />`;
  }
  if (shot.audio) {
    media += `<audio controls preload="metadata" src="${esc(shot.audio)}" style="width:100%;margin-top:10px"></audio>`;
  }
  modalRoot.innerHTML = `
    <div class="modal-mask" id="modalMask">
      <div class="modal" role="dialog" aria-modal="true">
        <button class="modal-close" id="modalClose" type="button" aria-label="关闭">×</button>
        <div class="modal-media">${media || placeholderMark("镜")}</div>
        <div class="modal-body">
          <h3 class="section-title" style="margin-top:0">镜 ${String(shot.no).padStart(2, "0")} · ${esc(shot.scene || "")}</h3>
          <div class="modal-meta">
            <div><b>景别</b>：${esc(shot.shotSize || "—")}　<b>时长</b>：${esc(shot.duration || "—")}</div>
            <div><b>动作 / 机位</b>：${esc(shot.camera || "")} ${esc(shot.action || "")}</div>
            ${shot.subtitle ? `<div><b>字幕</b>：${esc(shot.subtitle)}</div>` : ""}
            ${shot.dialogue ? `<div><b>对白</b>：${esc(shot.dialogue)}</div>` : ""}
            ${shot.sound ? `<div><b>音效</b>：${esc(shot.sound)}</div>` : ""}
            <div><b>状态</b>：${STATUS_LABEL[st]}</div>
          </div>
        </div>
      </div>
    </div>`;
  const close = () => (modalRoot.innerHTML = "");
  document.getElementById("modalClose").onclick = close;
  document.getElementById("modalMask").onclick = (e) => { if (e.target.id === "modalMask") close(); };
}

/* ---------- 路由 ---------- */
function route() {
  const hash = location.hash || "#/";
  const m = hash.match(/^#\/project\/(.+)$/);
  if (m) {
    const proj = DATA.projects.find((p) => p.id === decodeURIComponent(m[1]));
    renderProject(m[1]);
    if (proj) bindShotCards(proj);
  } else {
    renderHome();
  }
}

function bindShotCards(proj) {
  document.querySelectorAll(".shot-card").forEach((el) => {
    el.onclick = () => openShotModal(proj, el.dataset.shot);
  });
}

/* 回填站点外壳：标题、导航品牌、页脚（取快照 meta.site，缺省通用兜底） */
function applySiteChrome() {
  const s = site();
  document.title = s.title;
  const setText = (id, val) => { const el = document.getElementById(id); if (el) el.textContent = val; };
  setText("brandTitle", s.title);
  setText("brandSub", s.subtitle);
  setText("siteFooter", s.footer);
}

async function init() {
  const res = await fetch("data/projects.json");
  if (!res.ok) throw new Error(`projects.json HTTP ${res.status}`);
  DATA = await res.json();
  applySiteChrome();
  route();
  window.addEventListener("hashchange", route);
}

init().catch((err) => {
  app.innerHTML = `<div class="empty-tip">加载失败：${esc(err.message)}</div>`;
  console.error(err);
});
