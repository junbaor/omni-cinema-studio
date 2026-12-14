// [INPUT]: 依赖 window.OmniApi 提供的 REST 接口、图标与轻提示工具
// [OUTPUT]: 在 window.OmniStudio 挂载单项目交互式导演工作台（视觉资产、分镜编辑/复制/抽卡、配音清理与1080p合成、标准JSON编辑器）
// [POS]: src/omni_cinema/web/ 核心单项目制作视图层，让用户在浏览器端脱离 Agent 完成全部查看、复制、选择与合成闭环
// [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

(() => {
  const { api, icon, escapeHtml, showToast, openLightbox, copyText, copyImage } = window.OmniApi;

  const st = {
    projectId: "",
    runbook: null,
    rawProjectJson: null,
    activeTab: "shots",
    pendingOnly: false,
    editingShotId: null,
    editingAnchorId: null,
    pollTimer: null,
    cacheBust: Date.now(),
    mountEl: null,
    onBack: null,
  };

  function bustUrl(u) {
    if (!u) return "";
    return `${u}${u.includes("?") ? "&" : "?"}t=${st.cacheBust}`;
  }

  function stopPolling() {
    if (st.pollTimer) {
      clearInterval(st.pollTimer);
      st.pollTimer = null;
    }
  }

  function startPolling() {
    stopPolling();
    st.pollTimer = setInterval(async () => {
      if (!st.projectId) {
        stopPolling();
        return;
      }
      try {
        const job = await api.getJobStatus(st.projectId);
        if (st.runbook) st.runbook.job = job;
        if (job.state !== "running") {
          stopPolling();
          st.cacheBust = Date.now();
          await reload();
          showToast(job.message || "任务已完成", 3200);
        } else {
          render();
        }
      } catch {
        // Retry next tick
      }
    }, 1500);
  }

  function bindDropZone(zoneEl, acceptMime, onFile) {
    const input = document.createElement("input");
    input.type = "file";
    input.accept = acceptMime;
    input.style.display = "none";
    zoneEl.appendChild(input);

    zoneEl.addEventListener("click", (e) => {
      if (e.target.closest("button,a")) return;
      input.click();
    });
    input.addEventListener("change", () => {
      if (input.files && input.files[0]) onFile(input.files[0]);
      input.value = "";
    });
    zoneEl.addEventListener("dragover", (e) => {
      e.preventDefault();
      zoneEl.classList.add("dragover");
    });
    zoneEl.addEventListener("dragleave", () => zoneEl.classList.remove("dragover"));
    zoneEl.addEventListener("drop", (e) => {
      e.preventDefault();
      zoneEl.classList.remove("dragover");
      const file = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
      if (file) onFile(file);
    });
  }

  function renderBanner(rb) {
    const anchorsReady = rb.anchors.filter((a) => a.exists).length;
    const clipsReady = rb.shots.filter((s) => s.clip_exists).length;
    const audioReady = rb.shots.filter((s) => s.narration_url).length;
    const muteOn = Boolean(rb.mute_clip_audio);
    const hasFinal = Boolean(rb.outputs && (rb.outputs.captioned_mp4 || rb.outputs.clean_mp4));

    return `
      <section class="studio-banner">
        <div class="studio-banner-top">
          <div>
            <button class="btn ghost sm" id="btn-st-back" type="button" style="margin-bottom:8px;">
              ${icon("arrowLeft")} 返回全部项目
            </button>
            <h1 class="studio-title">${escapeHtml(rb.title)}</h1>
            <div class="pill-row" style="margin-top:10px;">
              <span class="pill accent">${escapeHtml(rb.style_label || "自定义风格")}</span>
              <span class="pill">${escapeHtml(rb.aspect)} · ${escapeHtml(rb.resolution)} · ${rb.total_duration_sec}s</span>
              <span class="pill ${muteOn ? "ok" : ""}">
                ${muteOn ? icon("volumeOff") + " 原视频静音" : icon("volumeOn") + " 保留视频环境音"}
              </span>
              <span class="pill">旁白音频 ${audioReady}/${rb.shots.length}</span>
              ${hasFinal ? `<span class="pill ok">${icon("check")} 已出 1080p 成片</span>` : ""}
            </div>
          </div>

          <div class="pill-row">
            <button class="btn sm" id="btn-st-toggle-mute" type="button" title="切换合成时是否静音原视频音轨">
              ${muteOn ? icon("volumeOn") + " 改为保留原声" : icon("volumeOff") + " 切换为视频静音"}
            </button>
            <a class="btn sm" href="${escapeHtml(rb.flow_project_url || "https://flow.google.com/")}" target="_blank" rel="noreferrer">
              ${icon("external")} 打开生成工具
            </a>
            <button class="btn sm" id="btn-st-refresh" type="button">${icon("refresh")} 刷新</button>
          </div>
        </div>

        <nav class="tab-bar" role="tablist">
          <button class="tab-btn ${st.activeTab === "anchors" ? "active" : ""}" data-tab="anchors" type="button">
            视觉资产 <span class="tab-count">${anchorsReady}/${rb.anchors.length}</span>
          </button>
          <button class="tab-btn ${st.activeTab === "shots" ? "active" : ""}" data-tab="shots" type="button">
            分镜制作 <span class="tab-count">${clipsReady}/${rb.shots.length}</span>
          </button>
          <button class="tab-btn ${st.activeTab === "assemble" ? "active" : ""}" data-tab="assemble" type="button">
            配音与 1080p 合成 <span class="tab-count">${hasFinal ? "成片就绪" : `${clipsReady}/${rb.shots.length}`}</span>
          </button>
          <button class="tab-btn ${st.activeTab === "script" ? "active" : ""}" data-tab="script" type="button">
            标准剧本与风格
          </button>
        </nav>
      </section>
    `;
  }

  function renderAnchorsTab(rb) {
    if (!rb.anchors.length) {
      return `<div class="empty-state"><h3>本项目未定义独立视觉资产</h3><p class="field-hint">可在「标准剧本与风格」页签中补充角色定妆照或场景母图。</p></div>`;
    }
    const cards = rb.anchors
      .map((a) => {
        const isEditing = st.editingAnchorId === a.id;
        const usedList = a.used_by || [];
        const fmtUsed = (u) => {
          const shortName = String(u.name || "").replace(/[（(][^）)]*[）)]/g, "").trim();
          const num = u.index ? `第${u.index}镜` : u.shot;
          const roleSuffix = u.usage === "首帧" || u.usage === "尾帧" ? `·${u.usage}` : "";
          return shortName ? `${num} ${shortName}${roleSuffix}` : `${num}${roleSuffix}`;
        };
        const usedText = usedList.length
          ? `用于 ${usedList.length} 镜：${usedList.map(fmtUsed).join("、")}`
          : "暂未在分镜中使用";
        const usedTitle = usedList.length ? usedList.map(fmtUsed).join("\n") : "暂未在分镜中使用";
        return `
          <article class="anchor-card">
            <div class="anchor-media">
              ${
                a.exists
                  ? `<img src="${escapeHtml(bustUrl(a.url))}" alt="${escapeHtml(a.label)}" data-lightbox-src="${escapeHtml(bustUrl(a.url))}" data-lightbox-cap="${escapeHtml(a.label)}" />`
                  : `<span class="field-hint">待生图 · ${escapeHtml(a.filename)}</span>`
              }
            </div>
            <div class="anchor-body">
              <div class="anchor-head">
                <strong class="anchor-title" title="${escapeHtml(a.label)} (${escapeHtml(a.filename)})">${escapeHtml(a.label)}</strong>
                <span class="pill accent">${escapeHtml(a.asset_type_label || a.role)}</span>
              </div>
              <div class="field-hint">${escapeHtml(a.model)} · ${escapeHtml(a.aspect)} · ${a.ref_filename ? `I2I：${escapeHtml(a.ref_filename)}` : "文生图 (T2I)"}</div>
              <div class="field-hint anchor-used" title="${escapeHtml(usedTitle)}">${escapeHtml(usedText)}</div>

              ${
                isEditing
                  ? `
                    <textarea id="edit-anchor-prompt-${escapeHtml(a.id)}" class="code-textarea" rows="6">${escapeHtml(a.prompt)}</textarea>
                    <div class="anchor-footer">
                      <div class="pill-row">
                        <button class="btn primary sm" data-save-anchor="${escapeHtml(a.id)}" type="button">保存 Prompt</button>
                        <button class="btn ghost sm" data-cancel-anchor type="button">取消</button>
                      </div>
                      <div class="drop-zone anchor-drop" data-upload-anchor="${escapeHtml(a.filename)}" title="覆盖 ${escapeHtml(a.filename)}">
                        ${icon("upload")} 拖拽或点击上传图片
                      </div>
                    </div>
                  `
                  : `
                    <pre class="prompt-pre anchor-prompt">${escapeHtml(a.prompt)}</pre>
                    <div class="anchor-footer">
                      <div class="pill-row">
                        <button class="btn primary sm" data-copy-anchor="${escapeHtml(a.id)}" type="button">${icon("copy")} 复制生图词</button>
                        ${a.exists ? `<button class="btn sm" data-copy-img="${escapeHtml(bustUrl(a.url))}" data-copy-img-label="${escapeHtml(a.label)}" type="button">复制图片</button>` : ""}
                        <button class="btn ghost sm" data-edit-anchor="${escapeHtml(a.id)}" type="button">${icon("edit")} 编辑</button>
                      </div>
                      <div class="drop-zone anchor-drop" data-upload-anchor="${escapeHtml(a.filename)}" title="覆盖 ${escapeHtml(a.filename)}">
                        ${icon("upload")} 拖拽或点击上传图片
                      </div>
                    </div>
                  `
              }
            </div>
          </article>
        `;
      })
      .join("");
    return `<section class="anchor-grid">${cards}</section>`;
  }

  function renderShotsTab(rb) {
    const list = st.pendingOnly ? rb.shots.filter((s) => !s.clip_exists) : rb.shots;
    const toolbar = `
      <div class="section-bar">
        <div class="pill-row">
          <label class="chip ${st.pendingOnly ? "active" : ""}" style="display:inline-flex;align-items:center;gap:6px;">
            <input type="checkbox" id="chk-st-pending" ${st.pendingOnly ? "checked" : ""} />
            仅看未上传视频的镜头
          </label>
          <span class="field-hint">显示 ${list.length} / ${rb.shots.length} 镜</span>
        </div>
        <div class="pill-row">
          <button class="btn sm" id="btn-st-ingest" type="button">${icon("download")} 从 ~/Downloads 自动归档新视频</button>
        </div>
      </div>
    `;

    if (!list.length) {
      return (
        toolbar +
        `<div class="empty-state"><div class="state-icon">${icon("check")}</div><h3>全部镜头视频已就位</h3><button class="btn primary" data-jump-tab="assemble" type="button">前往合成成片</button></div>`
      );
    }

    const cards = list
      .map((s) => {
        const isEdit = st.editingShotId === s.id;
        const refsHtml = (s.refs || [])
          .map(
            (r) => `
              <div class="ref-mini">
                <img src="${escapeHtml(bustUrl(r.url))}" alt="${escapeHtml(r.label)}" data-lightbox-src="${escapeHtml(bustUrl(r.url))}" data-lightbox-cap="${escapeHtml(r.role)} · ${escapeHtml(r.label)}" />
                <div class="ref-mini-foot">
                  <span class="ref-mini-name" title="${escapeHtml(r.label)}">${escapeHtml(r.label)}</span>
                  <button class="btn ghost sm" style="min-height:22px;padding:2px 4px;font-size:11px;" data-copy-img="${escapeHtml(bustUrl(r.url))}" data-copy-img-label="${escapeHtml(r.label)}" type="button">复制图</button>
                </div>
              </div>
            `
          )
          .join("");

        const takesHtml = (s.takes || []).length
          ? `
            <div class="stack-sm">
              <span class="field-hint">历史抽卡版本（点击切换为当前镜头）：</span>
              <div class="chip-row">
                ${s.takes
                  .map(
                    (t) =>
                      `<button class="chip" type="button" data-restore-shot="${escapeHtml(s.id)}" data-restore-take="${escapeHtml(t.name)}">恢复 ${escapeHtml(t.name.replace(`${s.id}_`, ""))}</button>`
                  )
                  .join("")}
              </div>
            </div>
          `
          : "";

        return `
          <article class="shot-card ${s.clip_exists ? "ready" : ""}">
            <div class="shot-media-col">
              <div class="section-bar" style="margin:0;">
                <span class="shot-id">${escapeHtml(s.id)}</span>
                <span class="pill ${s.clip_exists ? "ok" : "accent"}">${s.clip_exists ? "视频已就位" : "待上传视频"} · ${s.duration}s</span>
              </div>

              ${refsHtml ? `<div class="ref-strip">${refsHtml}</div>` : `<div class="field-hint">纯文生视频（无需挂参考图）</div>`}

              ${
                s.clip_exists
                  ? `<video class="video-box" controls playsinline preload="metadata" src="${escapeHtml(bustUrl(s.clip_url))}"></video>`
                  : ""
              }

              <div class="drop-zone" data-upload-clip="${escapeHtml(s.id)}">
                ${icon("upload")} 拖拽或点击上传 ${escapeHtml(s.id)}.mp4 ${s.clip_exists ? "（自动留存旧版抽卡）" : ""}
              </div>

              ${takesHtml}

              ${
                s.clip_exists
                  ? `<button class="btn sm" data-extract-frame="${escapeHtml(s.id)}" type="button">${icon("scissors")} 抽尾帧并设为下一镜首帧</button>`
                  : ""
              }
            </div>

            <div class="shot-content-col">
              <div class="section-bar" style="margin:0;flex-wrap:wrap;">
                <div>
                  <strong style="font-size:15.5px;">${escapeHtml(s.act ? `${s.act} · ` : "")}${escapeHtml(s.name)}</strong>
                  <div class="field-hint">${escapeHtml(s.summary_zh || "")}</div>
                </div>
                <div class="pill-row">
                  <span class="pill">${escapeHtml(s.mode_label)}</span>
                  <button class="btn ghost sm" data-edit-shot="${escapeHtml(s.id)}" type="button">${icon("edit")} ${isEdit ? "收起" : "编辑本镜"}</button>
                </div>
              </div>

              <div class="guide-box">
                ${(s.guide_steps || []).map((line) => `<div>${escapeHtml(line)}</div>`).join("")}
              </div>

              ${
                isEdit
                  ? `
                    <div class="stack-sm">
                      <div class="grid-2">
                        <div class="field-group">
                          <label class="field-label">镜头时长（秒）</label>
                          <input class="input" id="es-dur-${escapeHtml(s.id)}" type="number" min="3" max="15" value="${s.duration}" />
                        </div>
                        <div class="field-group">
                          <label class="field-label">镜头名称</label>
                          <input class="input" id="es-name-${escapeHtml(s.id)}" type="text" value="${escapeHtml(s.name)}" />
                        </div>
                      </div>
                      <div class="field-group">
                        <label class="field-label">中文旁白 / 字幕文案</label>
                        <textarea class="textarea" id="es-narr-${escapeHtml(s.id)}" rows="2">${escapeHtml(s.narration)}</textarea>
                      </div>
                      <div class="field-group">
                        <label class="field-label">英文视频生成 Prompt</label>
                        <textarea class="code-textarea" id="es-prompt-${escapeHtml(s.id)}" rows="5">${escapeHtml(s.prompt)}</textarea>
                      </div>
                      <div class="pill-row">
                        <button class="btn primary sm" data-save-shot="${escapeHtml(s.id)}" type="button">保存分镜修改</button>
                        <button class="btn ghost sm" data-cancel-shot type="button">取消</button>
                      </div>
                    </div>
                  `
                  : `
                    <div class="narr-box">
                      <div class="section-bar" style="margin:0;">
                        <span><strong>${escapeHtml(s.speaker_name || "主旁白")}</strong>${s.narration_dur ? `（${s.narration_dur}s）` : ""}：${escapeHtml(s.narration || "（本镜无旁白）")}</span>
                        <button class="btn sm" data-synth-shot="${escapeHtml(s.id)}" type="button">${icon("mic")} ${s.narration_url ? "重录本镜音频" : "合成此镜旁白"}</button>
                      </div>
                      ${s.narration_url ? `<audio controls preload="none" src="${escapeHtml(bustUrl(s.narration_url))}"></audio>` : ""}
                    </div>

                    <div class="stack-sm">
                      <div class="section-bar" style="margin:0;">
                        <span class="field-hint">Prompt</span>
                        <button class="btn primary sm" data-copy-shot="${escapeHtml(s.id)}" type="button">${icon("copy")} 复制 Prompt</button>
                      </div>
                      <pre class="prompt-pre">${escapeHtml(s.prompt)}</pre>
                    </div>
                  `
              }
            </div>
          </article>
        `;
      })
      .join("");

    return `<section class="stack-md">${toolbar}<div class="shot-list">${cards}</div></section>`;
  }

  function renderAssembleTab(rb) {
    const job = rb.job || { state: "idle", message: "" };
    const running = job.state === "running";
    const clipsReady = rb.shots.filter((s) => s.clip_exists).length;
    const allReady = clipsReady === rb.shots.length && rb.shots.length > 0;
    const audioReady = rb.shots.filter((s) => s.narration_url).length;
    const v = rb.validation || { ok: true, errors: [], warnings: [] };
    const outs = rb.outputs || {};

    const jobHtml =
      job.state && job.state !== "idle"
        ? `
          <div class="job-banner" style="${job.state === "error" ? "border-color:rgba(217,91,74,0.5);background:var(--danger-soft);" : ""}">
            <div>
              <strong>${running ? "后台任务进行中" : job.state === "done" ? "最近任务已完成" : "任务执行失败"}</strong>
              <div class="field-hint" style="color:var(--text-primary);">${escapeHtml(job.message || job.error || "")}</div>
            </div>
            ${running ? `<span class="pill accent">自动刷新中...</span>` : ""}
          </div>
        `
        : "";

    const outputsCards = [];
    if (outs.captioned_mp4) {
      outputsCards.push(`
        <div class="out-card">
          <div class="section-bar" style="margin:0;">
            <strong>成片 · 字幕版 (1080p)</strong>
            <a class="btn primary sm" href="${escapeHtml(bustUrl(outs.captioned_mp4))}" download>${icon("download")} 下载 MP4</a>
          </div>
          <video controls playsinline preload="metadata" src="${escapeHtml(bustUrl(outs.captioned_mp4))}"></video>
        </div>
      `);
    }
    if (outs.clean_mp4) {
      outputsCards.push(`
        <div class="out-card">
          <div class="section-bar" style="margin:0;">
            <strong>成片 · 无字幕纯净母版 (1080p)</strong>
            <a class="btn sm" href="${escapeHtml(bustUrl(outs.clean_mp4))}" download>${icon("download")} 下载母版</a>
          </div>
          <video controls playsinline preload="metadata" src="${escapeHtml(bustUrl(outs.clean_mp4))}"></video>
        </div>
      `);
    }
    if (outs.preview_mp4 && !outs.captioned_mp4) {
      outputsCards.push(`
        <div class="out-card">
          <div class="section-bar" style="margin:0;">
            <strong>局部抢先预览版 (1080p)</strong>
            <a class="btn sm" href="${escapeHtml(bustUrl(outs.preview_mp4))}" download>${icon("download")} 下载预览</a>
          </div>
          <video controls playsinline preload="metadata" src="${escapeHtml(bustUrl(outs.preview_mp4))}"></video>
        </div>
      `);
    }
    if (outs.cover_jpg) {
      outputsCards.push(`
        <div class="out-card">
          <div class="section-bar" style="margin:0;">
            <strong>1080p 发布封面图</strong>
            <a class="btn sm" href="${escapeHtml(bustUrl(outs.cover_jpg))}" download>${icon("download")} 下载封面</a>
          </div>
          <img src="${escapeHtml(bustUrl(outs.cover_jpg))}" alt="封面图" data-lightbox-src="${escapeHtml(bustUrl(outs.cover_jpg))}" data-lightbox-cap="1080p 发布封面" />
        </div>
      `);
    }

    return `
      <section class="stack-lg">
        ${jobHtml}

        <div class="grid-2">
          <div class="panel-card stack-md">
            <div class="section-bar" style="margin:0;">
              <strong>1. 旁白配音</strong>
              <span class="pill ${audioReady === rb.shots.length ? "ok" : ""}">${audioReady}/${rb.shots.length} 镜</span>
            </div>
            <div class="pill-row">
              <button class="btn primary" id="btn-asm-synth-all" type="button" ${running ? "disabled" : ""}>${icon("mic")} 合成全片旁白</button>
              <button class="btn danger" id="btn-asm-clear-audio" type="button" ${running ? "disabled" : ""}>${icon("trash")} 清理已合成音频</button>
            </div>
          </div>

          <div class="panel-card stack-md">
            <div class="section-bar" style="margin:0;">
              <strong>2. 背景音乐</strong>
              <span class="pill accent">${escapeHtml((rb.style && rb.style.music_mood) || "minimal_guitar")}</span>
            </div>
            ${rb.bgm_url ? `<audio controls preload="none" src="${escapeHtml(bustUrl(rb.bgm_url))}"></audio>` : ""}
            <div class="pill-row">
              <button class="btn sm" id="btn-asm-preview-bgm" type="button" ${running ? "disabled" : ""}>${icon("music")} 生成试听</button>
            </div>
            <div class="drop-zone" id="drop-bgm">
              ${icon("upload")} 上传自定义 BGM（.mp3 / .wav）
            </div>
          </div>
        </div>

        <div class="panel-card stack-md">
          <div class="section-bar" style="margin:0;flex-wrap:wrap;">
            <div>
              <strong>3. 1080p 电影合成</strong>
              <div class="field-hint">当前视频已就位 ${clipsReady}/${rb.shots.length} 镜 · 原视频音轨：<strong>${rb.mute_clip_audio ? "完全静音（纯旁白+配乐）" : "保留自然环境音"}</strong> · 质检：${v.ok ? "通过" : `${v.errors.length} 处错误`}</div>
            </div>
            <div class="pill-row">
              <button class="btn" id="btn-asm-partial" type="button" ${running || clipsReady === 0 ? "disabled" : ""}>合成已上传镜头预览版</button>
              <button class="btn primary lg" id="btn-asm-full" type="button" ${running || !allReady ? "disabled" : ""}>${icon("film")} 一键合成 1080p 双母版与封面</button>
            </div>
          </div>
          ${!v.ok ? `<div class="validation-box err"><strong>立项质检告警：</strong><ul style="margin:6px 0 0 18px;">${v.errors.map((e) => `<li>${escapeHtml(e)}</li>`).join("")}</ul></div>` : ""}
        </div>

        ${outputsCards.length ? `<div class="stack-sm"><h3 class="section-heading">成片与封面验收</h3><div class="out-grid">${outputsCards.join("")}</div></div>` : ""}
      </section>
    `;
  }

  function renderScriptTab(rb) {
    const rawStr = st.rawProjectJson ? JSON.stringify(st.rawProjectJson, null, 2) : "正在加载...";
    return `
      <section class="panel-card stack-md">
        <div class="section-bar" style="margin:0;flex-wrap:wrap;">
          <strong>CinemaScript JSON</strong>
          <div class="pill-row">
            <button class="btn sm" id="btn-copy-raw-json" type="button">${icon("copy")} 复制 JSON</button>
            <button class="btn primary sm" id="btn-save-raw-json" type="button">${icon("check")} 保存并刷新</button>
          </div>
        </div>
        <textarea id="studio-raw-json" class="code-textarea" rows="24">${escapeHtml(rawStr)}</textarea>
      </section>
    `;
  }

  function bindEvents() {
    const root = st.mountEl;
    if (!root || !st.runbook) return;
    const rb = st.runbook;

    const btnBack = document.getElementById("btn-st-back");
    if (btnBack && st.onBack) btnBack.addEventListener("click", () => { stopPolling(); st.onBack(); });

    const btnRefresh = document.getElementById("btn-st-refresh");
    if (btnRefresh) btnRefresh.addEventListener("click", () => { st.cacheBust = Date.now(); reload(); });

    const btnMute = document.getElementById("btn-st-toggle-mute");
    if (btnMute) {
      btnMute.addEventListener("click", async () => {
        const nextVal = !rb.mute_clip_audio;
        await api.updateProject(st.projectId, { mute_clip_audio: nextVal });
        showToast(nextVal ? "已切换为原视频静音模式" : "已切换为保留原视频环境音");
        await reload();
      });
    }

    root.querySelectorAll("[data-tab], [data-jump-tab]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        st.activeTab = btn.dataset.tab || btn.dataset.jumpTab;
        if (st.activeTab === "script") {
          st.rawProjectJson = await api.getProjectJson(st.projectId);
        }
        render();
      });
    });

    root.querySelectorAll("[data-lightbox-src]").forEach((img) => {
      img.addEventListener("click", () => openLightbox(img.dataset.lightboxSrc, img.dataset.lightboxCap || ""));
    });

    root.querySelectorAll("[data-copy-img]").forEach((btn) => {
      btn.addEventListener("click", () => copyImage(btn.dataset.copyImg, btn.dataset.copyImgLabel));
    });

    // Anchors actions
    root.querySelectorAll("[data-copy-anchor]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const a = rb.anchors.find((x) => x.id === btn.dataset.copyAnchor);
        if (a) copyText(a.prompt, `${a.label} 生图词`);
      });
    });
    root.querySelectorAll("[data-edit-anchor]").forEach((btn) => {
      btn.addEventListener("click", () => { st.editingAnchorId = btn.dataset.editAnchor; render(); });
    });
    root.querySelectorAll("[data-cancel-anchor]").forEach((btn) => {
      btn.addEventListener("click", () => { st.editingAnchorId = null; render(); });
    });
    root.querySelectorAll("[data-save-anchor]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const aid = btn.dataset.saveAnchor;
        const ta = document.getElementById(`edit-anchor-prompt-${aid}`);
        if (!ta) return;
        await api.updateAnchor(st.projectId, { anchor: aid, prompt: ta.value.trim() });
        st.editingAnchorId = null;
        showToast("已保存资产 Prompt");
        await reload();
      });
    });
    root.querySelectorAll("[data-upload-anchor]").forEach((zone) => {
      const fn = zone.dataset.uploadAnchor;
      bindDropZone(zone, "image/*", async (file) => {
        zone.textContent = `正在上传 ${file.name}...`;
        try {
          await api.uploadBinary(`/api/projects/${encodeURIComponent(st.projectId)}/upload-anchor?filename=${encodeURIComponent(fn)}`, file);
          st.cacheBust = Date.now();
          showToast(`资产 ${fn} 已更新`);
          await reload();
        } catch (err) {
          showToast(`上传失败：${err.message}`, 3200);
          render();
        }
      });
    });

    // Shots actions
    const chkPend = document.getElementById("chk-st-pending");
    if (chkPend) {
      chkPend.addEventListener("change", () => { st.pendingOnly = chkPend.checked; render(); });
    }
    const btnIngest = document.getElementById("btn-st-ingest");
    if (btnIngest) {
      btnIngest.addEventListener("click", async () => {
        const res = await api.ingestDownloads(st.projectId);
        showToast(res.count ? `已自动归档 ${res.count} 个视频片段` : "下载目录最近 6 小时内没有发现新的 .mp4 文件");
        if (res.count) await reload();
      });
    }
    root.querySelectorAll("[data-copy-shot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const s = rb.shots.find((x) => x.id === btn.dataset.copyShot);
        if (s) copyText(s.prompt, `${s.id} 视频 Prompt`);
      });
    });
    root.querySelectorAll("[data-edit-shot]").forEach((btn) => {
      btn.addEventListener("click", () => {
        st.editingShotId = st.editingShotId === btn.dataset.editShot ? null : btn.dataset.editShot;
        render();
      });
    });
    root.querySelectorAll("[data-cancel-shot]").forEach((btn) => {
      btn.addEventListener("click", () => { st.editingShotId = null; render(); });
    });
    root.querySelectorAll("[data-save-shot]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.saveShot;
        await api.updateShot(st.projectId, {
          shot: sid,
          duration: Number(document.getElementById(`es-dur-${sid}`).value),
          name: document.getElementById(`es-name-${sid}`).value.trim(),
          narration: document.getElementById(`es-narr-${sid}`).value.trim(),
          prompt: document.getElementById(`es-prompt-${sid}`).value.trim(),
        });
        st.editingShotId = null;
        showToast(`${sid} 已保存`);
        await reload();
      });
    });
    root.querySelectorAll("[data-synth-shot]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.synthShot;
        btn.disabled = true;
        btn.textContent = "合成中...";
        try {
          const res = await api.synthShot(st.projectId, sid, {});
          st.cacheBust = Date.now();
          showToast(`${sid} 配音完成（${res.narration_dur}s → 建议 ${res.duration}s）`);
          await reload();
        } catch (err) {
          showToast(`配音失败：${err.message}`, 3400);
          render();
        }
      });
    });
    root.querySelectorAll("[data-upload-clip]").forEach((zone) => {
      const sid = zone.dataset.uploadClip;
      bindDropZone(zone, "video/mp4,video/*", async (file) => {
        zone.textContent = `正在上传 ${file.name} (${(file.size / 1024 / 1024).toFixed(1)} MB)...`;
        try {
          const res = await api.uploadBinary(`/api/projects/${encodeURIComponent(st.projectId)}/upload-clip?shot=${encodeURIComponent(sid)}`, file);
          st.cacheBust = Date.now();
          showToast(res.archived_take ? `${sid} 已更新（旧版已留存 ${res.archived_take}）` : `${sid} 视频已上传`);
          await reload();
        } catch (err) {
          showToast(`上传失败：${err.message}`, 3200);
          render();
        }
      });
    });
    root.querySelectorAll("[data-restore-shot]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        await api.restoreTake(st.projectId, btn.dataset.restoreShot, btn.dataset.restoreTake);
        st.cacheBust = Date.now();
        showToast(`已切换回历史版本 ${btn.dataset.restoreTake}`);
        await reload();
      });
    });
    root.querySelectorAll("[data-extract-frame]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sid = btn.dataset.extractFrame;
        try {
          const res = await api.extractFrame(st.projectId, sid, "last", true);
          st.cacheBust = Date.now();
          showToast(res.linked_next_shot ? `已抽尾帧并自动设为 ${res.linked_next_shot} 首帧` : `已提取尾帧 ${res.filename}`);
          await reload();
        } catch (err) {
          showToast(`抽帧失败：${err.message}`, 3200);
        }
      });
    });

    // Assemble tab actions
    const btnSynthAll = document.getElementById("btn-asm-synth-all");
    if (btnSynthAll) {
      btnSynthAll.addEventListener("click", async () => {
        await api.synthAll(st.projectId, {});
        showToast("已开始全片旁白合成");
        await reload();
        startPolling();
      });
    }
    const btnClearAudio = document.getElementById("btn-asm-clear-audio");
    if (btnClearAudio) {
      btnClearAudio.addEventListener("click", async () => {
        if (!window.confirm("确定清理本项目 audio/ 目录下全部已合成的旁白与配乐音频吗？")) return;
        const res = await api.clearAudio(st.projectId);
        st.cacheBust = Date.now();
        showToast(`已清理 ${res.count} 个合成音频文件`);
        await reload();
      });
    }
    const btnBgm = document.getElementById("btn-asm-preview-bgm");
    if (btnBgm) {
      btnBgm.addEventListener("click", async () => {
        btnBgm.disabled = true;
        btnBgm.textContent = "生成配乐中...";
        try {
          await api.previewBgm(st.projectId);
          st.cacheBust = Date.now();
          showToast("配乐试听已生成");
          await reload();
        } catch (err) {
          showToast(`配乐生成失败：${err.message}`, 3200);
          render();
        }
      });
    }
    const dropBgm = document.getElementById("drop-bgm");
    if (dropBgm) {
      bindDropZone(dropBgm, "audio/mpeg,audio/wav,.mp3,.wav", async (file) => {
        dropBgm.textContent = `正在上传 ${file.name}...`;
        const ext = (file.name.split(".").pop() || "mp3").toLowerCase();
        try {
          await api.uploadBinary(`/api/projects/${encodeURIComponent(st.projectId)}/upload-bgm?ext=${encodeURIComponent(ext)}`, file);
          st.cacheBust = Date.now();
          showToast(`自定义 BGM ${file.name} 已加载`);
          await reload();
        } catch (err) {
          showToast(`上传失败：${err.message}`, 3200);
          render();
        }
      });
    }
    const btnPartial = document.getElementById("btn-asm-partial");
    if (btnPartial) {
      btnPartial.addEventListener("click", async () => {
        await api.assemble(st.projectId, true);
        showToast("已启动抢先预览版 1080p 合成");
        await reload();
        startPolling();
      });
    }
    const btnFull = document.getElementById("btn-asm-full");
    if (btnFull) {
      btnFull.addEventListener("click", async () => {
        await api.assemble(st.projectId, false);
        showToast("已启动 1080p 双母版与封面合成");
        await reload();
        startPolling();
      });
    }

    // Script JSON tab actions
    const btnCopyJson = document.getElementById("btn-copy-raw-json");
    if (btnCopyJson) {
      btnCopyJson.addEventListener("click", () => {
        const ta = document.getElementById("studio-raw-json");
        if (ta) copyText(ta.value, "标准剧本 JSON");
      });
    }
    const btnSaveJson = document.getElementById("btn-save-raw-json");
    if (btnSaveJson) {
      btnSaveJson.addEventListener("click", async () => {
        const ta = document.getElementById("studio-raw-json");
        if (!ta) return;
        try {
          const parsed = JSON.parse(ta.value);
          await api.updateProject(st.projectId, { project: parsed });
          st.cacheBust = Date.now();
          showToast("标准剧本已保存并刷新");
          await reload();
        } catch (err) {
          showToast(`JSON 保存失败：${err.message}`, 3600);
        }
      });
    }
  }

  function render() {
    if (!st.mountEl || !st.runbook) return;
    const rb = st.runbook;
    const body =
      st.activeTab === "anchors"
        ? renderAnchorsTab(rb)
        : st.activeTab === "shots"
          ? renderShotsTab(rb)
          : st.activeTab === "assemble"
            ? renderAssembleTab(rb)
            : renderScriptTab(rb);
    st.mountEl.innerHTML = renderBanner(rb) + body;
    bindEvents();
  }

  async function reload() {
    if (!st.mountEl || !st.projectId) return;
    try {
      st.runbook = await api.getRunbook(st.projectId);
      if (st.activeTab === "script") {
        st.rawProjectJson = await api.getProjectJson(st.projectId);
      }
      render();
      if (st.runbook.job && st.runbook.job.state === "running") {
        startPolling();
      }
    } catch (err) {
      st.mountEl.innerHTML = `
        <div class="error-state">
          <div class="state-icon">${icon("alert")}</div>
          <h3>加载项目失败</h3>
          <p class="field-hint">${escapeHtml(err.message)}</p>
          <div class="pill-row">
            <button class="btn" id="btn-st-err-back" type="button">返回项目列表</button>
            <button class="btn primary" id="btn-st-err-retry" type="button">重试</button>
          </div>
        </div>
      `;
      const b = document.getElementById("btn-st-err-back");
      if (b && st.onBack) b.addEventListener("click", st.onBack);
      const r = document.getElementById("btn-st-err-retry");
      if (r) r.addEventListener("click", reload);
    }
  }

  async function mount(container, projectId, { onBack } = {}) {
    stopPolling();
    st.mountEl = container;
    st.projectId = projectId;
    st.activeTab = "shots";
    st.pendingOnly = false;
    st.editingShotId = null;
    st.editingAnchorId = null;
    st.onBack = onBack;
    container.innerHTML = `
      <div class="stack-md">
        <div class="skeleton-card"><div class="skel-line" style="width:40%;"></div><div class="skel-line" style="width:65%;"></div></div>
        <div class="skeleton-card"><div class="skel-thumb"></div></div>
      </div>
    `;
    await reload();
  }

  window.OmniStudio = { mount, stopPolling };
})();
