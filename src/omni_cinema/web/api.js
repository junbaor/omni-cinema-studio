// [INPUT]: 依赖浏览器 fetch、Clipboard API 与 server.py 暴露的 REST API
// [OUTPUT]: 在 window.OmniApi 挂载统一接口请求、线框 SVG 图标库、图文复制、轻提示与 HTML 转义工具
// [POS]: src/omni_cinema/web/ 基础服务与工具层，被 wizard_ui.js、studio_ui.js 与 app.js 共同调用
// [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

(() => {
  const ICONS = {
    plus: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M12 5v14M5 12h14"/></svg>`,
    copy: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`,
    upload: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>`,
    download: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>`,
    film: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="M7 4v16M17 4v16M2 9h5M17 9h5M2 15h5M17 15h5"/></svg>`,
    sparkles: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="m12 3-1.9 5.8L4.3 10.7l5.8 1.9L12 18.4l1.9-5.8 5.8-1.9-5.8-1.9L12 3Z"/></svg>`,
    volumeOff: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><line x1="23" y1="9" x2="17" y2="15"/><line x1="17" y1="9" x2="23" y2="15"/></svg>`,
    volumeOn: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/><path d="M19 5a10 10 0 0 1 0 14"/></svg>`,
    mic: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2a3 3 0 0 0-3 3v7a3 3 0 0 0 6 0V5a3 3 0 0 0-3-3Z"/><path d="M19 10v2a7 7 0 0 1-14 0v-2"/><line x1="12" y1="19" x2="12" y2="22"/></svg>`,
    trash: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="3 6 5 6 21 6"/><path d="M19 6l-1 14a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2L5 6"/><path d="M10 11v6M14 11v6"/></svg>`,
    check: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>`,
    alert: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="10"/><line x1="12" y1="8" x2="12" y2="12"/><line x1="12" y1="16" x2="12.01" y2="16"/></svg>`,
    external: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/><polyline points="15 3 21 3 21 9"/><line x1="10" y1="14" x2="21" y2="3"/></svg>`,
    arrowLeft: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><line x1="19" y1="12" x2="5" y2="12"/><polyline points="12 19 5 12 12 5"/></svg>`,
    scissors: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><line x1="20" y1="4" x2="8.12" y2="15.88"/><line x1="14.47" y1="14.48" x2="20" y2="20"/><line x1="8.12" y1="8.12" x2="12" y2="12"/></svg>`,
    refresh: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><polyline points="23 4 23 10 17 10"/><path d="M20.49 15a9 9 0 1 1-2.12-9.36L23 10"/></svg>`,
    edit: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M11 4H4a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-7"/><path d="M18.5 2.5a2.121 2.121 0 0 1 3 3L12 15l-4 1 1-4 9.5-9.5z"/></svg>`,
    music: `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18V5l12-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="18" cy="16" r="3"/></svg>`,
  };

  function icon(name) {
    const raw = ICONS[name] || "";
    return raw ? raw.replace("<svg ", '<svg class="ui-icon" width="15" height="15" aria-hidden="true" ') : "";
  }

  function escapeHtml(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function showToast(msg, ms = 2600) {
    const el = document.getElementById("toast");
    if (!el) return;
    el.textContent = msg;
    el.classList.remove("hidden");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => el.classList.add("hidden"), ms);
  }

  function openLightbox(src, caption = "") {
    const lb = document.getElementById("lightbox");
    const img = document.getElementById("lb-img");
    const cap = document.getElementById("lb-cap");
    if (!lb || !img) return;
    img.src = src;
    if (cap) cap.textContent = caption;
    lb.classList.remove("hidden");
  }

  async function copyText(text, label = "内容") {
    try {
      await navigator.clipboard.writeText(text);
      showToast(`已复制 ${label}`);
    } catch {
      const ta = document.createElement("textarea");
      ta.value = text;
      document.body.appendChild(ta);
      ta.select();
      document.execCommand("copy");
      ta.remove();
      showToast(`已复制 ${label}`);
    }
  }

  async function copyImage(url, label = "图片") {
    try {
      const resp = await fetch(url, { cache: "no-store" });
      const blob = await resp.blob();
      const bmp = await createImageBitmap(blob);
      const canvas = document.createElement("canvas");
      canvas.width = bmp.width;
      canvas.height = bmp.height;
      canvas.getContext("2d").drawImage(bmp, 0, 0);
      const pngBlob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
      await navigator.clipboard.write([new ClipboardItem({ "image/png": pngBlob })]);
      showToast(`已复制图片「${label}」，可直接粘贴到生成工具`);
    } catch {
      showToast("浏览器限制了图片写入剪贴板，请直接点下载后拖入");
    }
  }

  async function requestJson(url, opts = {}) {
    const resp = await fetch(url, { cache: "no-store", ...opts });
    const text = await resp.text();
    let data = {};
    try {
      data = text ? JSON.parse(text) : {};
    } catch {
      data = { error: text || `HTTP ${resp.status}` };
    }
    if (!resp.ok) {
      throw new Error(data.error || `请求失败（HTTP ${resp.status}）`);
    }
    return data;
  }

  const api = {
    getCapabilities: () => requestJson("/api/capabilities"),
    getWizardMeta: () => requestJson("/api/wizard/meta"),
    getSettings: () => requestJson("/api/settings"),
    saveSettings: (payload) =>
      requestJson("/api/settings", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    testLlm: (payload) =>
      requestJson("/api/settings/test-llm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    listProjects: () => requestJson("/api/projects"),
    getRunbook: (id) => requestJson(`/api/projects/${encodeURIComponent(id)}/runbook.json`),
    getProjectJson: (id) => requestJson(`/api/projects/${encodeURIComponent(id)}/project.json`),
    getJobStatus: (id) => requestJson(`/api/projects/${encodeURIComponent(id)}/status`),
    buildWizardPrompt: (brief) =>
      requestJson("/api/wizard/prompt", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(brief),
      }),
    validateScriptJson: (raw_text) =>
      requestJson("/api/wizard/validate-json", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ raw_text }),
      }),
    generateScriptViaLlm: (brief) =>
      requestJson("/api/wizard/generate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(brief),
      }),
    streamWizardGenerate: async (brief, { onThinking, onContent, onDone, onError, signal } = {}) => {
      const resp = await fetch("/api/wizard/generate-stream", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(brief),
        signal,
      });
      if (!resp.ok) {
        const txt = await resp.text();
        let msg = `HTTP ${resp.status}`;
        try {
          msg = JSON.parse(txt).error || msg;
        } catch {}
        throw new Error(msg);
      }
      const reader = resp.body.getReader();
      const decoder = new TextDecoder("utf-8");
      let buf = "";
      let finished = false;
      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buf += decoder.decode(value, { stream: true });
        const frames = buf.split("\n\n");
        buf = frames.pop() || "";
        for (const frame of frames) {
          const line = frame
            .split("\n")
            .map((l) => l.trim())
            .find((l) => l.startsWith("data:"));
          if (!line) continue;
          let ev;
          try {
            ev = JSON.parse(line.slice(5).trim());
          } catch {
            continue;
          }
          if (ev.type === "thinking" && onThinking) onThinking(ev.delta || "");
          else if (ev.type === "content" && onContent) onContent(ev.delta || "");
          else if (ev.type === "done") {
            finished = true;
            if (onDone) onDone(ev.result);
          } else if (ev.type === "error") {
            finished = true;
            if (onError) onError(ev.error || "生成失败", ev.raw_output || "");
          }
        }
      }
      if (!finished && onError) {
        onError("连接提前结束，未收到完整结果");
      }
    },
    createProject: (payload) =>
      requestJson("/api/projects", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    updateProject: (id, payload) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/update`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    updateShot: (id, payload) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/update-shot`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    updateAnchor: (id, payload) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/update-anchor`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    bindFlow: (id, flow_url) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/bind-flow`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ flow_url }),
      }),
    synthAll: (id, payload = {}) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/synth`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    synthShot: (id, shotId, payload = {}) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/synth?shot=${encodeURIComponent(shotId)}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
    clearAudio: (id) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/clear-audio`, { method: "POST" }),
    previewBgm: (id) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/preview-bgm`, { method: "POST" }),
    ingestDownloads: (id) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/ingest?since_minutes=360`, { method: "POST" }),
    extractFrame: (id, shotId, where = "last", linkNext = true) =>
      requestJson(
        `/api/projects/${encodeURIComponent(id)}/extract-frame?shot=${encodeURIComponent(shotId)}&where=${where}&link_next=${linkNext ? 1 : 0}`,
        { method: "POST" }
      ),
    restoreTake: (id, shotId, take) =>
      requestJson(
        `/api/projects/${encodeURIComponent(id)}/restore-take?shot=${encodeURIComponent(shotId)}&take=${encodeURIComponent(take)}`,
        { method: "POST" }
      ),
    assemble: (id, partial = false) =>
      requestJson(`/api/projects/${encodeURIComponent(id)}/assemble?partial=${partial ? 1 : 0}`, { method: "POST" }),
    uploadBinary: (url, file) =>
      requestJson(url, {
        method: "POST",
        headers: { "Content-Type": file.type || "application/octet-stream" },
        body: file,
      }),
  };

  window.OmniApi = { api, icon, escapeHtml, showToast, openLightbox, copyText, copyImage };
})();
