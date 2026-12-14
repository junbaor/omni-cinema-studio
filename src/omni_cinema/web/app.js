// [INPUT]: 依赖 window.OmniApi、window.OmniWizard 与 window.OmniStudio
// [OUTPUT]: 驱动全局 Hash 路由、多项目总控台（覆盖骨架屏/空态/错误态）、快速 JSON 导入弹窗与可选模型设置弹窗
// [POS]: src/omni_cinema/web/ 应用主入口控制器
// [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

(() => {
  const { api, icon, escapeHtml, showToast } = window.OmniApi;
  const root = document.getElementById("app-root");

  function openModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.remove("hidden");
  }

  function closeModal(id) {
    const el = document.getElementById(id);
    if (el) el.classList.add("hidden");
  }

  function navigate(hash) {
    if (window.location.hash !== hash) {
      window.location.hash = hash;
    } else {
      handleRoute();
    }
  }

  function renderHomeSkeleton() {
    const cards = Array.from({ length: 3 }, (_, i) => `
      <div class="skeleton-card" style="animation-delay:${i * 90}ms">
        <div class="skel-thumb"></div>
        <div class="skel-line" style="width:72%;"></div>
        <div class="skel-line" style="width:45%;"></div>
      </div>
    `).join("");
    root.innerHTML = `<div class="projects-grid">${cards}</div>`;
  }

  async function renderHome() {
    window.OmniStudio.stopPolling();
    renderHomeSkeleton();
    try {
      const [projData, caps] = await Promise.all([api.listProjects(), api.getCapabilities()]);
      const projects = projData.projects || [];

      const heroHtml = `
        <section class="hero-band reveal">
          <div>
            <div class="hero-eyebrow">Omni Cinema Studio · v${escapeHtml(caps.studio_version || "2.0")}</div>
            <h1 class="hero-title">微电影导演工作台</h1>
          </div>
          <div class="hero-cta-row" style="justify-content:flex-end;">
            <button class="btn primary lg" id="btn-hero-wizard" type="button">${icon("plus")} 新建作品向导</button>
            <button class="btn lg" id="btn-hero-import" type="button">导入标准剧本</button>
          </div>
        </section>
      `;

      let listSection;
      if (!projects.length) {
        listSection = `
          <section class="empty-state reveal">
            <div class="state-icon">${icon("film")}</div>
            <h3 style="margin:0;">暂无项目</h3>
            <p class="field-hint" style="margin:0;"><code>${escapeHtml(caps.workspace || "")}</code></p>
            <div class="pill-row" style="margin-top:8px;">
              <button class="btn primary" id="btn-empty-wizard" type="button">${icon("plus")} 新建作品</button>
              <button class="btn" id="btn-empty-import" type="button">导入 JSON</button>
            </div>
          </section>
        `;
      } else {
        const cardsHtml = projects
          .map((p, idx) => {
            const pct = p.shots_total ? Math.round((p.clips_ready / p.shots_total) * 100) : 0;
            return `
              <article class="project-card reveal" style="animation-delay:${Math.min(idx * 50, 250)}ms">
                <div class="project-thumb">
                  ${p.cover_url ? `<img src="${escapeHtml(p.cover_url)}" alt="${escapeHtml(p.title)}" />` : ""}
                  <div class="project-thumb-overlay">
                    <div class="pill-row">
                      <span class="pill accent">${escapeHtml(p.style_label || "自定义风格")}</span>
                      ${p.has_final ? `<span class="pill ok">1080p 成片已出</span>` : ""}
                    </div>
                    <div class="pill-row">
                      <span class="pill">${escapeHtml(p.aspect)} · ${p.total_duration_sec}s</span>
                      ${p.mute_clip_audio ? `<span class="pill">原视频静音</span>` : ""}
                    </div>
                  </div>
                </div>
                <div class="project-body">
                  <h2 class="project-title" title="${escapeHtml(p.title)}">${escapeHtml(p.title)}</h2>
                  <div class="field-hint">资产 ${p.anchors_ready}/${p.anchors_total} · 视频 ${p.clips_ready}/${p.shots_total} · 旁白 ${p.audio_ready}/${p.shots_total}</div>
                  <div class="progress-track"><div class="progress-fill" style="width:${pct}%;"></div></div>
                  <div class="card-foot">
                    <span class="field-hint" style="font-family:var(--font-mono);font-size:11px;">${escapeHtml(p.slug)}</span>
                    <button class="btn primary sm" data-open-project="${escapeHtml(p.id)}" type="button">进入导演工作台 →</button>
                  </div>
                </div>
              </article>
            `;
          })
          .join("");
        listSection = `
          <section>
            <div class="section-bar">
              <h2 class="section-heading">工作区项目（${projects.length}）</h2>
              <span class="field-hint" style="font-family:var(--font-mono);font-size:11.5px;">${escapeHtml(caps.workspace || "")}</span>
            </div>
            <div class="projects-grid">${cardsHtml}</div>
          </section>
        `;
      }

      root.innerHTML = heroHtml + listSection;

      const bindWizard = (id) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener("click", () => navigate("#/wizard"));
      };
      const bindImport = (id) => {
        const el = document.getElementById(id);
        if (el) el.addEventListener("click", () => openModal("modal-import"));
      };
      bindWizard("btn-hero-wizard");
      bindWizard("btn-empty-wizard");
      bindImport("btn-hero-import");
      bindImport("btn-empty-import");

      root.querySelectorAll("[data-open-project]").forEach((btn) => {
        btn.addEventListener("click", () => navigate(`#/project/${encodeURIComponent(btn.dataset.openProject)}`));
      });
    } catch (err) {
      root.innerHTML = `
        <div class="error-state">
          <div class="state-icon">${icon("alert")}</div>
          <h3>无法连接本地工作台服务</h3>
          <p class="field-hint">${escapeHtml(err.message)}</p>
          <button class="btn primary" id="btn-home-retry" type="button">重新连接</button>
        </div>
      `;
      const retry = document.getElementById("btn-home-retry");
      if (retry) retry.addEventListener("click", renderHome);
    }
  }

  let onSettingsSavedCallback = null;
  async function openSettingsModal(onSaved = null) {
    onSettingsSavedCallback = onSaved;
    const testBox = document.getElementById("cfg-test-result");
    if (testBox) {
      testBox.classList.add("hidden");
      testBox.classList.remove("ok", "err");
      testBox.textContent = "";
    }
    openModal("modal-settings");
    try {
      const [cfg, caps] = await Promise.all([api.getSettings(), api.getCapabilities()]);
      const llm = cfg.llm || {};
      document.getElementById("cfg-base-url").value = llm.base_url || "";
      document.getElementById("cfg-model").value = llm.model || "";
      document.getElementById("cfg-api-key").value = "";
      document.getElementById("cfg-key-hint").textContent = llm.has_api_key
        ? `当前已保存密钥：${llm.api_key_masked}（留空则保持不变）`
        : "尚未设置密钥（本地 Ollama 通常无需填写 Key）";

      const ttsLines = Object.entries(caps.tts || {})
        .map(([k, v]) => `<div><strong>TTS · ${escapeHtml(k)}</strong>：${v.available ? "可用" : "未就绪"} — ${escapeHtml(v.detail)}</div>`)
        .join("");
      document.getElementById("settings-env-info").innerHTML = `
        <div><strong>工作区路径</strong>：<code>${escapeHtml(caps.workspace || "")}</code></div>
        ${ttsLines}
      `;
    } catch (err) {
      showToast(`读取设置失败：${err.message}`, 3200);
    }
  }

  function handleRoute() {
    // Support direct links from legacy /projects/<slug>/index.html
    const pathMatch = window.location.pathname.match(/^\/projects\/([^/]+)\//);
    if (pathMatch && !window.location.hash) {
      const pid = decodeURIComponent(pathMatch[1]);
      window.OmniStudio.mount(root, pid, { onBack: () => navigate("#/") });
      return;
    }

    const hash = window.location.hash || "#/";
    if (hash.startsWith("#/wizard")) {
      window.OmniWizard.mount(root, {
        onCreated: (id) => navigate(`#/project/${encodeURIComponent(id)}`),
        onOpenSettings: openSettingsModal,
      });
      return;
    }
    const projMatch = hash.match(/^#\/project\/(.+)$/);
    if (projMatch) {
      const pid = decodeURIComponent(projMatch[1]);
      window.OmniStudio.mount(root, pid, { onBack: () => navigate("#/") });
      return;
    }
    renderHome();
  }

  // Global Header & Modal Bindings
  document.getElementById("btn-nav-home").addEventListener("click", () => navigate("#/"));
  document.getElementById("btn-nav-wizard").addEventListener("click", () => navigate("#/wizard"));
  document.getElementById("btn-open-import").addEventListener("click", () => openModal("modal-import"));
  document.getElementById("btn-open-settings").addEventListener("click", () => openSettingsModal());

  document.querySelectorAll("[data-close-modal]").forEach((btn) => {
    btn.addEventListener("click", () => closeModal(btn.dataset.closeModal));
  });
  document.querySelectorAll(".modal-backdrop").forEach((bd) => {
    bd.addEventListener("click", (e) => {
      if (e.target === bd) bd.classList.add("hidden");
    });
  });

  document.getElementById("lightbox").addEventListener("click", () => {
    document.getElementById("lightbox").classList.add("hidden");
  });

  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    const lb = document.getElementById("lightbox");
    if (lb && !lb.classList.contains("hidden")) {
      lb.classList.add("hidden");
      return;
    }
    const openModals = Array.from(document.querySelectorAll(".modal-backdrop:not(.hidden)"));
    if (openModals.length) {
      openModals[openModals.length - 1].classList.add("hidden");
    }
  });

  // Quick Import Modal actions
  document.getElementById("btn-quick-validate").addEventListener("click", async () => {
    const text = document.getElementById("quick-import-text").value;
    const box = document.getElementById("quick-import-preview");
    box.classList.remove("hidden", "ok", "err");
    try {
      const res = await api.validateScriptJson(text);
      box.classList.add(res.ok ? "ok" : "err");
      box.innerHTML = `<strong>${res.ok ? "标准剧本校验通过" : "存在告警"}</strong> · ${escapeHtml(res.project.title)} · 风格「${escapeHtml(res.project.style.name)}」· ${res.project.anchors.length} 资产 / ${res.project.shots.length} 镜`;
    } catch (err) {
      box.classList.add("err");
      box.textContent = `解析失败：${err.message}`;
    }
  });

  document.getElementById("btn-quick-create").addEventListener("click", async () => {
    const text = document.getElementById("quick-import-text").value;
    try {
      const res = await api.createProject({ raw_text: text });
      closeModal("modal-import");
      document.getElementById("quick-import-text").value = "";
      document.getElementById("quick-import-preview").classList.add("hidden");
      showToast(`已导入项目「${res.project.title}」`);
      navigate(`#/project/${encodeURIComponent(res.id)}`);
    } catch (err) {
      showToast(`导入失败：${err.message}`, 3600);
    }
  });

  // Settings Modal actions
  document.querySelectorAll("#llm-presets [data-base]").forEach((chip) => {
    chip.addEventListener("click", () => {
      document.getElementById("cfg-base-url").value = chip.dataset.base;
      document.getElementById("cfg-model").value = chip.dataset.model;
    });
  });

  document.getElementById("btn-test-llm").addEventListener("click", async () => {
    const btn = document.getElementById("btn-test-llm");
    const box = document.getElementById("cfg-test-result");
    btn.disabled = true;
    btn.textContent = "测试中...";
    box.classList.remove("hidden", "ok", "err");
    box.textContent = "正在请求模型接口...";
    try {
      const res = await api.testLlm({
        base_url: document.getElementById("cfg-base-url").value,
        model: document.getElementById("cfg-model").value,
        api_key: document.getElementById("cfg-api-key").value,
      });
      box.classList.add("ok");
      box.innerHTML = `<strong>连接成功</strong> · ${escapeHtml(res.model)} · ${res.latency_ms}ms · 回复：${escapeHtml(res.reply)}`;
    } catch (err) {
      box.classList.add("err");
      box.textContent = `测试失败：${err.message}`;
    } finally {
      btn.disabled = false;
      btn.textContent = "测试连接";
    }
  });

  document.getElementById("btn-save-settings").addEventListener("click", async () => {
    try {
      await api.saveSettings({
        base_url: document.getElementById("cfg-base-url").value,
        model: document.getElementById("cfg-model").value,
        api_key: document.getElementById("cfg-api-key").value,
      });
      closeModal("modal-settings");
      showToast("模型配置已保存到本机");
      if (onSettingsSavedCallback) await onSettingsSavedCallback();
    } catch (err) {
      showToast(`保存失败：${err.message}`, 3200);
    }
  });

  document.getElementById("btn-clear-llm-key").addEventListener("click", async () => {
    await api.saveSettings({
      base_url: document.getElementById("cfg-base-url").value,
      model: document.getElementById("cfg-model").value,
      clear_api_key: true,
    });
    document.getElementById("cfg-api-key").value = "";
    document.getElementById("cfg-key-hint").textContent = "密钥已清除";
    showToast("已清除本机保存的 API Key");
  });

  window.addEventListener("hashchange", handleRoute);
  handleRoute();
})();
