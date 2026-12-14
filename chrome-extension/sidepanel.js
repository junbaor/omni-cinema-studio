// [INPUT]: 依赖 Omni Cinema Studio v2 REST API 与 sidepanel_render.js
// [OUTPUT]: 驱动侧边栏服务连接、项目切换、图文复制、拖拽上传、抽卡恢复、配音清理与 1080p 异步合成轮询
// [POS]: chrome-extension/ 侧边栏主控制器（零网页注入）
// [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

(() => {
  const { escapeHtml, renderAnchorsTab, renderShotsTab, renderAssembleTab } = window.OmniRender;
  const $ = (id) => document.getElementById(id);

  const state = {
    baseUrl: "http://127.0.0.1:8765",
    projects: [],
    currentProjectId: "",
    runbook: null,
    activeTab: "shots",
    pendingOnly: false,
    job: { state: "idle", message: "" },
    pollTimer: null,
    cacheBust: Date.now(),
  };

  function showToast(msg, ms = 2500) {
    const t = $("toast");
    t.textContent = msg;
    t.classList.remove("hidden");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => t.classList.add("hidden"), ms);
  }

  function normalizeBaseUrl(raw) {
    let u = (raw || "").trim().replace(/\/+$/, "");
    u = u.replace(/\/(runbook\.json|api\/projects)$/i, "");
    if (!/^https?:\/\//i.test(u)) u = "http://" + u;
    return u;
  }

  function resolveAssetUrl(relPath, bust = false) {
    if (!relPath) return "";
    const base = /^https?:\/\//i.test(relPath) ? relPath : `${state.baseUrl}/${relPath.replace(/^\/+/, "")}`;
    return bust ? `${base}${base.includes("?") ? "&" : "?"}t=${state.cacheBust}` : base;
  }

  async function storageGet(key, fallback) {
    if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
      const res = await chrome.storage.local.get(key);
      return res[key] !== undefined ? res[key] : fallback;
    }
    try {
      const v = localStorage.getItem(key);
      return v !== null ? JSON.parse(v) : fallback;
    } catch {
      return fallback;
    }
  }

  async function storageSet(key, val) {
    if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
      await chrome.storage.local.set({ [key]: val });
      return;
    }
    localStorage.setItem(key, JSON.stringify(val));
  }

  async function copyText(text, label = "内容") {
    await navigator.clipboard.writeText(text);
    showToast(`已复制 ${label}`);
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
      showToast(`已复制图片「${label}」`);
    } catch {
      showToast("复制图片失败，请在大屏工作台下载");
    }
  }

  function stopPolling() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function startPolling(pid) {
    stopPolling();
    state.pollTimer = setInterval(async () => {
      if (state.currentProjectId !== pid) {
        stopPolling();
        return;
      }
      try {
        const resp = await fetch(`${state.baseUrl}/api/projects/${encodeURIComponent(pid)}/status`, { cache: "no-store" });
        if (!resp.ok) return;
        state.job = await resp.json();
        if (state.job.state !== "running") {
          stopPolling();
          state.cacheBust = Date.now();
          await refreshProjects(false);
          await loadRunbook(pid);
          showToast(state.job.message || "任务完成", 3000);
        } else {
          render();
        }
      } catch {}
    }, 1500);
  }

  function bindDropZone(el, accept, onFile) {
    const inp = document.createElement("input");
    inp.type = "file";
    inp.accept = accept;
    inp.style.display = "none";
    el.appendChild(inp);
    el.addEventListener("click", () => inp.click());
    inp.addEventListener("change", () => {
      if (inp.files && inp.files[0]) onFile(inp.files[0]);
      inp.value = "";
    });
    el.addEventListener("dragover", (e) => { e.preventDefault(); el.classList.add("dragover"); });
    el.addEventListener("dragleave", () => el.classList.remove("dragover"));
    el.addEventListener("drop", (e) => {
      e.preventDefault();
      el.classList.remove("dragover");
      const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (f) onFile(f);
    });
  }

  async function uploadBinary(endpoint, file, okMsg) {
    try {
      const resp = await fetch(`${state.baseUrl}${endpoint}`, {
        method: "POST",
        headers: { "Content-Type": file.type || "application/octet-stream" },
        body: file,
      });
      const data = await resp.json();
      if (!resp.ok || !data.ok) throw new Error(data.error || `HTTP ${resp.status}`);
      state.cacheBust = Date.now();
      await refreshProjects(false);
      await loadRunbook(state.currentProjectId);
      showToast(okMsg(data));
    } catch (err) {
      showToast(`上传失败：${err.message}`, 3200);
    }
  }

  function updateBanner() {
    const rb = state.runbook;
    if (!rb) return;
    $("project-banner").classList.remove("hidden");
    const anchorsReady = (rb.anchors || []).filter((a) => a.exists).length;
    const clipsReady = (rb.shots || []).filter((s) => s.clip_exists).length;
    const total = (rb.shots || []).length;
    $("project-title").textContent = rb.title;
    $("project-spec").textContent = `${rb.style_label || "自定义风格"} · ${rb.aspect} · ${rb.total_duration_sec}s`;
    $("progress-badge").textContent = `${clipsReady}/${total}`;
    $("tab-badge-anchors").textContent = `${anchorsReady}/${(rb.anchors || []).length}`;
    $("tab-badge-shots").textContent = `${clipsReady}/${total}`;
    $("tab-badge-assemble").textContent = state.job && state.job.state === "running" ? "处理中" : `${clipsReady}/${total}`;

    $("flow-link").href = rb.flow_project_url || "https://flow.google.com/";
    $("flow-link").classList.remove("hidden");
    $("btn-toggle-flow-bind").classList.remove("hidden");
    $("project-console-link").href = `${state.baseUrl}/#/project/${encodeURIComponent(state.currentProjectId)}`;
    $("project-console-link").classList.remove("hidden");
    $("shots-toolbar").classList.toggle("hidden", state.activeTab !== "shots");
    $("btn-quick-ingest").classList.remove("hidden");
  }

  function render() {
    const root = $("content");
    if (!state.runbook) return;
    updateBanner();
    const ctx = { pendingOnly: state.pendingOnly, job: state.job, resolveAssetUrl };
    if (state.activeTab === "anchors") root.innerHTML = renderAnchorsTab(state.runbook, ctx);
    else if (state.activeTab === "shots") root.innerHTML = renderShotsTab(state.runbook, ctx);
    else root.innerHTML = renderAssembleTab(state.runbook, ctx);
    bindContentEvents();
  }

  function bindContentEvents() {
    const root = $("content");
    const rb = state.runbook;
    const pid = encodeURIComponent(state.currentProjectId);

    root.querySelectorAll("[data-lb-src]").forEach((img) => {
      img.addEventListener("click", () => {
        $("lb-img").src = img.dataset.lbSrc;
        $("lb-cap").textContent = img.dataset.lbCap || "";
        $("lightbox").classList.remove("hidden");
      });
    });
    root.querySelectorAll("[data-copy-img]").forEach((btn) => {
      btn.addEventListener("click", () => copyImage(btn.dataset.copyImg, btn.dataset.copyLabel));
    });
    root.querySelectorAll("[data-copy-anchor]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const a = (rb.anchors || []).find((x) => x.id === btn.dataset.copyAnchor);
        if (a) copyText(a.prompt, `${a.label} 生图词`);
      });
    });
    root.querySelectorAll("[data-copy-shot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const s = (rb.shots || []).find((x) => x.id === btn.dataset.copyShot);
        if (s) copyText(s.prompt, `${s.id} Prompt`);
      });
    });
    root.querySelectorAll("[data-upload-anchor]").forEach((z) => {
      const fn = z.dataset.uploadAnchor;
      bindDropZone(z, "image/*", (f) =>
        uploadBinary(`/api/projects/${pid}/upload-anchor?filename=${encodeURIComponent(fn)}`, f, () => `资产 ${fn} 已上传`)
      );
    });
    root.querySelectorAll("[data-upload-clip]").forEach((z) => {
      const sid = z.dataset.uploadClip;
      bindDropZone(z, "video/mp4,video/*", (f) =>
        uploadBinary(`/api/projects/${pid}/upload-clip?shot=${encodeURIComponent(sid)}`, f, (d) =>
          d.archived_take ? `${sid} 已更新（旧版留存 ${d.archived_take}）` : `${sid} 已归档`
        )
      );
    });
    root.querySelectorAll("[data-restore-shot]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await fetch(`${state.baseUrl}/api/projects/${pid}/restore-take?shot=${encodeURIComponent(btn.dataset.restoreShot)}&take=${encodeURIComponent(btn.dataset.restoreTake)}`, { method: "POST" });
        state.cacheBust = Date.now();
        await loadRunbook(state.currentProjectId);
        showToast("已恢复历史版本");
      });
    });
    root.querySelectorAll("[data-extract-frame]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const r = await fetch(`${state.baseUrl}/api/projects/${pid}/extract-frame?shot=${encodeURIComponent(btn.dataset.extractFrame)}&where=last&link_next=1`, { method: "POST" });
        const d = await r.json();
        showToast(d.ok ? (d.linked_next_shot ? `已抽尾帧接 ${d.linked_next_shot}` : "已提取尾帧") : d.error);
        state.cacheBust = Date.now();
        await loadRunbook(state.currentProjectId);
      });
    });
    root.querySelectorAll("[data-synth-shot]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        btn.textContent = "合成中...";
        const r = await fetch(`${state.baseUrl}/api/projects/${pid}/synth?shot=${encodeURIComponent(btn.dataset.synthShot)}`, {
          method: "POST", headers: { "Content-Type": "application/json" }, body: "{}",
        });
        const d = await r.json();
        state.cacheBust = Date.now();
        await loadRunbook(state.currentProjectId);
        showToast(d.ok ? `${btn.dataset.synthShot} 旁白已完成 (${d.narration_dur}s)` : d.error);
      });
    });

    const bindPost = (id, path, msg, poll = false) => {
      const el = $(id);
      if (!el) return;
      el.addEventListener("click", async () => {
        const r = await fetch(`${state.baseUrl}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" });
        const d = await r.json();
        if (!r.ok || !d.ok) { showToast(d.error || "操作失败", 3200); return; }
        showToast(msg);
        state.cacheBust = Date.now();
        await loadRunbook(state.currentProjectId);
        if (poll) startPolling(state.currentProjectId);
      });
    };
    bindPost("btn-sp-synth-all", `/api/projects/${pid}/synth`, "已开始全片旁白合成", true);
    bindPost("btn-sp-clear-audio", `/api/projects/${pid}/clear-audio`, "已清理全部合成音频", false);
    bindPost("btn-sp-preview-bgm", `/api/projects/${pid}/preview-bgm`, "已生成配乐试听", false);
    bindPost("btn-sp-assemble-partial", `/api/projects/${pid}/assemble?partial=1`, "已开始合成预览版", true);
    bindPost("btn-sp-assemble-full", `/api/projects/${pid}/assemble?partial=0`, "已开始合成 1080p 双母版", true);

    const btnMute = $("btn-sp-toggle-mute");
    if (btnMute) {
      btnMute.addEventListener("click", async () => {
        await fetch(`${state.baseUrl}/api/projects/${pid}/update`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mute_clip_audio: !rb.mute_clip_audio }),
        });
        await loadRunbook(state.currentProjectId);
        showToast("已切换原视频静音设置");
      });
    }
    const bgmDrop = $("sp-drop-bgm");
    if (bgmDrop) {
      bindDropZone(bgmDrop, "audio/mpeg,audio/wav,.mp3,.wav", (f) => {
        const ext = (f.name.split(".").pop() || "mp3").toLowerCase();
        uploadBinary(`/api/projects/${pid}/upload-bgm?ext=${encodeURIComponent(ext)}`, f, () => `已上传 BGM ${f.name}`);
      });
    }
  }

  async function loadRunbook(pid) {
    if (!pid) return;
    const resp = await fetch(`${state.baseUrl}/api/projects/${encodeURIComponent(pid)}/runbook.json`, { cache: "no-store" });
    if (!resp.ok) throw new Error(`加载项目失败 HTTP ${resp.status}`);
    state.runbook = await resp.json();
    state.job = state.runbook.job || { state: "idle", message: "" };
    render();
    if (state.job.state === "running") startPolling(pid);
  }

  async function refreshProjects(autoLoad = true) {
    const resp = await fetch(`${state.baseUrl}/api/projects`, { cache: "no-store" });
    if (!resp.ok) throw new Error(`无法连接服务 HTTP ${resp.status}`);
    const data = await resp.json();
    state.projects = data.projects || [];
    $("project-switcher-row").classList.remove("hidden");
    $("hub-link").href = `${state.baseUrl}/#/`;
    $("hub-link").classList.remove("hidden");
    $("wizard-link").href = `${state.baseUrl}/#/wizard`;
    $("wizard-link").classList.remove("hidden");

    const sel = $("project-select");
    if (!state.projects.length) {
      sel.innerHTML = `<option value="">暂无项目 · 点上方「新建向导」创建</option>`;
      $("project-banner").classList.add("hidden");
      $("content").innerHTML = `<div class="empty-state">工作区暂无项目，点击右上角「新建向导 ↗」在浏览器四步创建你的第一部微电影。</div>`;
      return;
    }
    if (!state.projects.some((p) => p.id === state.currentProjectId)) {
      state.currentProjectId = state.projects[0].id;
    }
    sel.innerHTML = state.projects
      .map((p) => `<option value="${escapeHtml(p.id)}" ${p.id === state.currentProjectId ? "selected" : ""}>${escapeHtml(p.title)} (${p.clips_ready}/${p.shots_total})</option>`)
      .join("");
    if (autoLoad) await loadRunbook(state.currentProjectId);
  }

  async function connect() {
    state.baseUrl = normalizeBaseUrl($("server-url").value);
    $("server-url").value = state.baseUrl;
    await storageSet("omni_server_url", state.baseUrl);
    $("status-text").textContent = "正在连接...";
    $("status-text").className = "status";
    try {
      await refreshProjects(true);
      $("status-text").textContent = `已连接 (${state.projects.length} 个项目)`;
      $("status-text").className = "status ok";
    } catch (err) {
      $("status-text").textContent = `连接失败：${err.message}`;
      $("status-text").className = "status err";
    }
  }

  $("btn-connect").addEventListener("click", connect);
  $("btn-refresh-projects").addEventListener("click", () => refreshProjects(true));
  $("project-select").addEventListener("change", async (e) => {
    state.currentProjectId = e.target.value;
    await storageSet("omni_last_project", state.currentProjectId);
    await loadRunbook(state.currentProjectId);
  });
  document.querySelectorAll(".tab").forEach((t) => {
    t.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((x) => x.classList.remove("active"));
      t.classList.add("active");
      state.activeTab = t.dataset.tab;
      render();
    });
  });
  $("chk-pending-only").addEventListener("change", (e) => { state.pendingOnly = e.target.checked; render(); });
  $("btn-quick-ingest").addEventListener("click", async () => {
    const pid = encodeURIComponent(state.currentProjectId);
    const r = await fetch(`${state.baseUrl}/api/projects/${pid}/ingest?since_minutes=360`, { method: "POST" });
    const d = await r.json();
    showToast(d.count ? `已自动归档 ${d.count} 个视频` : "下载目录未发现新视频");
    if (d.count) await loadRunbook(state.currentProjectId);
  });
  $("btn-toggle-flow-bind").addEventListener("click", () => $("flow-bind-row").classList.toggle("hidden"));
  $("btn-bind-flow").addEventListener("click", async () => {
    const pid = encodeURIComponent(state.currentProjectId);
    await fetch(`${state.baseUrl}/api/projects/${pid}/bind-flow`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ flow_url: $("flow-url-input").value }),
    });
    $("flow-bind-row").classList.add("hidden");
    await loadRunbook(state.currentProjectId);
    showToast("已保存链接");
  });
  $("lightbox").addEventListener("click", () => $("lightbox").classList.add("hidden"));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") $("lightbox").classList.add("hidden");
  });

  (async () => {
    state.baseUrl = await storageGet("omni_server_url", "http://127.0.0.1:8765");
    state.currentProjectId = await storageGet("omni_last_project", "");
    $("server-url").value = state.baseUrl;
    connect();
  })();
})();
