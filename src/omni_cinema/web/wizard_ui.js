// [INPUT]: 依赖 window.OmniApi 提供的 REST 客户端与工具函数
// [OUTPUT]: 在 window.OmniWizard 挂载四步开放风格引导向导（局部无刷新 DOM 更新 + 零 Key / API 双模剧本生成）
// [POS]: src/omni_cinema/web/ 脱离 Agent 独立编剧向导视图层，采用稳定外壳 + 局部更新避免交互闪烁
// [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

(() => {
  const { api, icon, escapeHtml, showToast, copyText, openLightbox } = window.OmniApi;

  const STEPS = [
    { id: 1, title: "故事内容", sub: "片名与大纲" },
    { id: 2, title: "视觉风格", sub: "画风、配乐与字幕" },
    { id: 3, title: "规格与声音", sub: "画幅与音轨" },
    { id: 4, title: "生成剧本", sub: "导出或直连入库" },
  ];

  function createInitialState() {
    return {
      step: 1,
      meta: null,
      brief: {
        title: "",
        slug: "",
        logline: "",
        story_outline: "",
        audience: "",
        shot_count: 8,
        style_name: "",
        style_description: "",
        camera_language: "",
        music_mood: "minimal_guitar",
        music_prompt: "",
        subtitle: {
          font_style: "serif",
          text_color: "#FAF4E8",
          accent_color: "#E5A93B",
          stroke_color: "#161310",
          pill_bg: null,
          size_ratio: 0.038,
        },
        aspect: "16:9",
        resolution: "720p",
        target_tool: "Google Flow",
        video_model: "Omni 1.2 Flash",
        image_model: "Nano Banana 2",
        audio_mode: "narrator_only",
        mute_clip_audio: true,
        voice: {
          provider: "edge",
          voice_id: "zh-CN-XiaoxiaoNeural",
          rate: "-4%",
        },
        extra_notes: "",
      },
      generatedPrompt: "",
      importRawText: "",
      thinkingText: "",
      streamPhase: "idle",
      streamAbort: null,
      validationResult: null,
      busy: false,
      busyText: "",
      onCreated: null,
      onOpenSettings: null,
    };
  }

  let st = createInitialState();
  let mountEl = null;

  function renderSubtitlePreviewHtml() {
    const sub = st.brief.subtitle;
    const fontCss = sub.font_style === "sans" ? "var(--font-sans)" : "var(--font-serif)";
    const bgCss = sub.pill_bg ? sub.pill_bg : "transparent";
    const sampleText = st.brief.logline || st.brief.title || "午后蝉鸣里，故事就这样慢慢开始。";
    return `
      <div class="subtitle-stage">
        <span class="subtitle-stage-label">字幕预览</span>
        <div class="subtitle-sample" style="
          font-family:${fontCss};
          color:${escapeHtml(sub.text_color)};
          background:${escapeHtml(bgCss)};
          text-shadow: 0 2px 6px ${escapeHtml(sub.stroke_color)}, 0 0 2px ${escapeHtml(sub.stroke_color)};
        ">${escapeHtml(sampleText.slice(0, 26))}</div>
      </div>
    `;
  }

  function renderStep1() {
    const b = st.brief;
    return `
      <h2>故事内容</h2>
      <div class="stack-md">
        <div class="grid-2">
          <div class="field-group">
            <label class="field-label" for="wz-title">作品标题 *</label>
            <input id="wz-title" class="input" type="text" value="${escapeHtml(b.title)}" placeholder="例如：雨夜老车站的最后一班车" />
          </div>
          <div class="field-group">
            <label class="field-label" for="wz-slug">目录标识</label>
            <input id="wz-slug" class="input" type="text" value="${escapeHtml(b.slug)}" placeholder="留空自动生成，如 last-train" />
          </div>
        </div>
        <div class="field-group">
          <label class="field-label" for="wz-logline">一句话梗概</label>
          <input id="wz-logline" class="input" type="text" value="${escapeHtml(b.logline)}" placeholder="主角、冲突与结局" />
        </div>
        <div class="field-group">
          <label class="field-label" for="wz-outline">故事大纲 / 原文稿</label>
          <textarea id="wz-outline" class="textarea" rows="6" placeholder="输入故事脉络、主角外貌特征与关键情节点...">${escapeHtml(b.story_outline)}</textarea>
        </div>
        <div class="grid-2">
          <div class="field-group">
            <label class="field-label" for="wz-audience">受众 / 场景</label>
            <input id="wz-audience" class="input" type="text" value="${escapeHtml(b.audience)}" placeholder="例如：亲子绘本 / 短片 / 科普" />
          </div>
          <div class="field-group">
            <label class="field-label" for="wz-shots">目标镜数：<strong id="wz-shots-val">${b.shot_count} 镜</strong></label>
            <input id="wz-shots" type="range" min="4" max="18" value="${b.shot_count}" />
          </div>
        </div>
      </div>
    `;
  }

  function renderStep2() {
    const b = st.brief;
    const inspirations = (st.meta && st.meta.style_inspirations) || [];
    const moods = (st.meta && st.meta.music_moods) || {};
    const cats = (st.meta && st.meta.style_categories) || ["全部", "台湾风", "日式风", "中国美学", "实拍电影", "动画与3D", "插画绘本", "艺术实验"];
    const catCount = (cat) =>
      cat === "全部"
        ? inspirations.length
        : inspirations.filter((x) => (x.tags || [x.category]).includes(cat)).length;
    const catChipsHtml = cats
      .map(
        (cat, i) =>
          `<button class="chip ${i === 0 ? "active" : ""}" type="button" data-style-cat="${escapeHtml(cat)}">${escapeHtml(cat)} (${catCount(cat)})</button>`
      )
      .join("");

    const galleryHtml = inspirations
      .map((item, idx) => {
        const isActive = b.style_name === item.name;
        const tagsStr = (item.tags || [item.category || ""]).join(",");
        const searchBlob = `${item.name} ${item.tagline || ""} ${tagsStr} ${item.visual_prompt_prefix || ""}`.toLowerCase();
        return `
          <div class="style-card ${isActive ? "active" : ""}" data-inspire-idx="${idx}" data-tags="${escapeHtml(tagsStr)}" data-search="${escapeHtml(searchBlob)}">
            <div class="style-card-media">
              <img src="${escapeHtml(item.preview_url || "")}" alt="${escapeHtml(item.name)}" loading="lazy" />
              <span class="style-card-check" aria-hidden="true">${icon("check")}</span>
              <button class="style-card-zoom" type="button" title="查看大图" data-zoom-src="${escapeHtml(item.preview_url || "")}" data-zoom-cap="${escapeHtml(item.name)} · ${escapeHtml(item.tagline || "")}">查看大图</button>
            </div>
            <div class="style-card-foot">
              <strong class="style-card-name" title="${escapeHtml(item.name)}">${escapeHtml(item.name)}</strong>
              <span class="style-card-tag" title="${escapeHtml(item.tagline || "")}">${escapeHtml(item.tagline || "")}</span>
            </div>
          </div>
        `;
      })
      .join("");

    const moodOpts = Object.entries(moods)
      .map(
        ([k, v]) =>
          `<option value="${escapeHtml(k)}" ${b.music_mood === k ? "selected" : ""}>${escapeHtml(v.label)}</option>`
      )
      .join("");

    return `
      <h2>视觉风格</h2>
      <div class="stack-md">
        <div class="field-group">
          <div class="style-toolbar">
            <div class="chip-row" id="wz-style-cats">${catChipsHtml}</div>
            <input id="wz-style-search" class="input style-search-input" type="search" placeholder="搜索风格（如：夜市、京都、水墨、胶片）" />
          </div>
          <div class="style-gallery" id="wz-inspire-gallery">${galleryHtml}</div>
          <div class="style-empty hidden" id="wz-style-empty">无匹配风格，可清空搜索或直接在下方自定义</div>
        </div>
        <div class="grid-2">
          <div class="field-group">
            <label class="field-label" for="wz-style-name">风格名称</label>
            <input id="wz-style-name" class="input" type="text" value="${escapeHtml(b.style_name)}" placeholder="点选上方风格，或输入自定义风格名" />
          </div>
          <div class="field-group">
            <label class="field-label" for="wz-music-mood">配乐氛围</label>
            <select id="wz-music-mood" class="select">${moodOpts}</select>
          </div>
        </div>
        <div class="field-group">
          <label class="field-label" for="wz-style-desc">视觉质感描述</label>
          <textarea id="wz-style-desc" class="textarea" rows="3" placeholder="画风、材质、光线色温与色彩基调（中英文均可）...">${escapeHtml(b.style_description)}</textarea>
        </div>
        <div class="field-group">
          <label class="field-label" for="wz-camera">镜头语言</label>
          <input id="wz-camera" class="input" type="text" value="${escapeHtml(b.camera_language)}" placeholder="例如：固定全景与低角度近景交替，柔缓叠化" />
        </div>
        <div class="grid-3">
          <div class="field-group">
            <label class="field-label" for="wz-sub-font">字幕字体</label>
            <select id="wz-sub-font" class="select">
              <option value="serif" ${b.subtitle.font_style === "serif" ? "selected" : ""}>衬线电影体</option>
              <option value="sans" ${b.subtitle.font_style === "sans" ? "selected" : ""}>现代无衬线</option>
            </select>
          </div>
          <div class="field-group">
            <label class="field-label" for="wz-sub-color">字幕颜色</label>
            <input id="wz-sub-color" class="input" type="color" value="${escapeHtml(b.subtitle.text_color)}" style="height:40px;padding:4px;" />
          </div>
          <div class="field-group">
            <label class="field-label" for="wz-sub-pill">字幕底框</label>
            <select id="wz-sub-pill" class="select">
              <option value="none" ${!b.subtitle.pill_bg ? "selected" : ""}>无底框</option>
              <option value="dark" ${b.subtitle.pill_bg ? "selected" : ""}>深色圆角底框</option>
            </select>
          </div>
        </div>
        <div id="wz-sub-preview">${renderSubtitlePreviewHtml()}</div>
      </div>
    `;
  }

  function renderStep3() {
    const b = st.brief;
    const edgeVoices = (st.meta && st.meta.edge_voices) || {};
    const ttsCaps = (st.meta && st.meta.tts) || {};
    const voiceOpts = [
      { id: "zh-CN-XiaoxiaoNeural", label: "晓晓 · 温暖女声" },
      { id: "zh-CN-XiaoyiNeural", label: "晓伊 · 轻柔女声" },
      { id: "zh-TW-HsiaoChenNeural", label: "晓臻 · 台湾国语女声" },
      { id: "zh-CN-YunxiNeural", label: "云希 · 叙事男声" },
      { id: "zh-CN-YunjianNeural", label: "云健 · 沉稳男声" },
      { id: "en-US-JennyNeural", label: "Jenny · English (F)" },
      { id: "en-US-GuyNeural", label: "Guy · English (M)" },
    ];
    if (edgeVoices && !voiceOpts.some((v) => v.id === b.voice.voice_id)) {
      voiceOpts.unshift({ id: b.voice.voice_id, label: b.voice.voice_id });
    }

    const soundPreset =
      b.audio_mode === "narrator_only" && b.mute_clip_audio
        ? "vo_silent"
        : b.audio_mode === "narrator_only"
          ? "vo_ambient"
          : "multi";

    return `
      <h2>规格与声音</h2>
      <div class="stack-md">
        <div class="field-group">
          <label class="field-label">画面比例</label>
          <div class="radio-card-grid" id="wz-aspect-grid">
            <div class="radio-card ${b.aspect === "16:9" ? "selected" : ""}" data-aspect="16:9">
              <strong>16:9 横屏</strong>
              <span>1920×1080</span>
            </div>
            <div class="radio-card ${b.aspect === "9:16" ? "selected" : ""}" data-aspect="9:16">
              <strong>9:16 竖屏</strong>
              <span>1080×1920</span>
            </div>
            <div class="radio-card ${b.aspect === "1:1" ? "selected" : ""}" data-aspect="1:1">
              <strong>1:1 方形</strong>
              <span>1080×1080</span>
            </div>
          </div>
        </div>

        <div class="field-group">
          <label class="field-label">声音模式</label>
          <div class="radio-card-grid" id="wz-sound-grid">
            <div class="radio-card ${soundPreset === "vo_silent" ? "selected" : ""}" data-sound-preset="vo_silent">
              <strong>纯旁白 + 视频静音（推荐）</strong>
              <span>单一旁白 · 静音原视频轨</span>
            </div>
            <div class="radio-card ${soundPreset === "vo_ambient" ? "selected" : ""}" data-sound-preset="vo_ambient">
              <strong>纯旁白 + 保留环境音</strong>
              <span>单一旁白 · 保留视频原声</span>
            </div>
            <div class="radio-card ${soundPreset === "multi" ? "selected" : ""}" data-sound-preset="multi">
              <strong>多角色配音</strong>
              <span>按镜分配不同角色音色</span>
            </div>
          </div>
        </div>

        <div class="grid-3">
          <div class="field-group">
            <label class="field-label" for="wz-tts-provider">配音引擎</label>
            <select id="wz-tts-provider" class="select">
              <option value="edge" ${b.voice.provider === "edge" ? "selected" : ""}>edge-tts（免费）</option>
              <option value="mmx" ${b.voice.provider === "mmx" ? "selected" : ""} ${ttsCaps.mmx && !ttsCaps.mmx.available ? "disabled" : ""}>MiniMax mmx ${ttsCaps.mmx && ttsCaps.mmx.available ? "（可用）" : "（未安装）"}</option>
            </select>
          </div>
          <div class="field-group">
            <label class="field-label" for="wz-voice-id">旁白音色</label>
            <select id="wz-voice-id" class="select">
              ${voiceOpts.map((v) => `<option value="${escapeHtml(v.id)}" ${b.voice.voice_id === v.id ? "selected" : ""}>${escapeHtml(v.label)}</option>`).join("")}
            </select>
          </div>
          <div class="field-group">
            <label class="field-label" for="wz-target-tool">视频生成工具</label>
            <input id="wz-target-tool" class="input" type="text" value="${escapeHtml(b.target_tool)}" placeholder="Google Flow / 可灵 / 即梦" />
          </div>
        </div>

        <div class="field-group">
          <label class="field-label" for="wz-extra">补充约束</label>
          <input id="wz-extra" class="input" type="text" value="${escapeHtml(b.extra_notes)}" placeholder="主角外貌锚点或禁忌画面（可选）" />
        </div>
      </div>
    `;
  }

  function renderValidationSummary(res) {
    if (!res) return "";
    if (res.error) {
      return `<div class="validation-box err"><strong>解析失败：</strong>${escapeHtml(res.error)}</div>`;
    }
    const p = res.project;
    const v = res.validation;
    const errs = (v.errors || []).map((e) => `<li>${escapeHtml(e)}</li>`).join("");
    const warns = (v.warnings || []).map((w) => `<li>${escapeHtml(w)}</li>`).join("");
    return `
      <div class="validation-box ${v.ok ? "ok" : "err"}">
        <div class="pill-row">
          <strong>${v.ok ? "校验通过" : "存在问题"}</strong>
          <span class="pill accent">${escapeHtml(p.title)}</span>
          <span class="pill">${escapeHtml(p.style.name)}</span>
          <span class="pill">${p.anchors.length} 资产 · ${p.shots.length} 镜 · ${p.target_duration_sec}s</span>
        </div>
        ${errs ? `<ul style="margin:6px 0 0 18px;padding:0;">${errs}</ul>` : ""}
        ${warns ? `<ul style="margin:6px 0 0 18px;padding:0;color:var(--text-secondary);">${warns}</ul>` : ""}
      </div>
    `;
  }

  function renderStep4() {
    const llm = (st.meta && st.meta.llm) || {};
    const llmReady = Boolean(llm.configured);
    const showThink = st.busy || Boolean(st.thinkingText);
    const thinkDotCls = st.busy ? "streaming" : st.streamPhase === "done" ? "done" : "";
    const thinkLabel = st.busy
      ? (st.streamPhase === "writing"
          ? `输出剧本中 · 已思考 ${st.thinkingText.length} 字`
          : `思考中 · ${st.thinkingText.length} 字`)
      : st.thinkingText
        ? `思考过程（${st.thinkingText.length} 字）`
        : "思考过程";

    return `
      <h2>生成标准剧本</h2>
      <div class="stack-md">
        <div class="panel-card stack-sm" style="background:var(--bg-inset);">
          <div class="section-bar" style="margin:0;">
            <strong>零 Key 编剧提示词</strong>
            <div class="pill-row">
              <button class="btn sm" id="btn-wz-refresh-prompt" type="button">${icon("refresh")} 刷新</button>
              <button class="btn primary sm" id="btn-wz-copy-prompt" type="button">${icon("copy")} 复制提示词</button>
            </div>
          </div>
          <textarea id="wz-prompt-out" class="code-textarea" rows="6" readonly>${escapeHtml(st.generatedPrompt || "生成中...")}</textarea>
        </div>

        <div class="panel-card stack-sm" style="background:var(--bg-inset);padding:14px 18px;">
          <div class="section-bar" style="margin:0;flex-wrap:wrap;">
            <div>
              <strong>直连模型生成</strong>
              <span class="field-hint" style="margin-left:10px;">${llmReady ? escapeHtml(llm.model) : "未配置 API"}</span>
            </div>
            <div class="pill-row">
              <button class="btn sm" id="btn-wz-open-settings" type="button" ${st.busy ? "disabled" : ""}>模型设置</button>
              <button class="btn danger sm ${st.busy ? "" : "hidden"}" id="btn-wz-llm-stop" type="button">停止</button>
              <button class="btn ${llmReady ? "primary" : ""} sm" id="btn-wz-llm-gen" type="button" ${!llmReady || st.busy ? "disabled" : ""}>${icon("sparkles")} ${st.busy ? escapeHtml(st.busyText || "生成中...") : "一键生成剧本"}</button>
            </div>
          </div>

          <details id="wz-think-panel" class="think-panel ${showThink ? "" : "hidden"}" open>
            <summary class="think-summary">
              <span class="think-summary-left">
                <span id="wz-think-dot" class="live-dot ${thinkDotCls}"></span>
                <span id="wz-think-label">${escapeHtml(thinkLabel)}</span>
              </span>
              <span class="field-hint">展开 / 收起</span>
            </summary>
            <pre id="wz-think-body" class="think-body">${escapeHtml(st.thinkingText || (st.busy ? "等待模型返回思考流..." : ""))}</pre>
          </details>
        </div>

        <div class="stack-sm">
          <div class="section-bar" style="margin:0;">
            <label class="field-label" for="wz-json-in">标准剧本 JSON</label>
            <div class="pill-row">
              <button class="btn sm" id="btn-wz-validate" type="button" ${st.busy ? "disabled" : ""}>校验</button>
              <button class="btn ghost sm" id="btn-wz-create-blank" type="button" ${st.busy ? "disabled" : ""}>以空白骨架创建</button>
            </div>
          </div>
          <textarea id="wz-json-in" class="code-textarea" rows="10" placeholder='粘贴或流式生成 CinemaScript v2 JSON...'>${escapeHtml(st.importRawText)}</textarea>
          <div id="wz-val-box">${renderValidationSummary(st.validationResult)}</div>
        </div>
      </div>
    `;
  }

  function syncStepInputsFromDom() {
    const val = (id) => {
      const el = document.getElementById(id);
      return el ? el.value : undefined;
    };
    const b = st.brief;
    if (st.step === 1) {
      if (val("wz-title") !== undefined) b.title = val("wz-title").trim();
      if (val("wz-slug") !== undefined) b.slug = val("wz-slug").trim();
      if (val("wz-logline") !== undefined) b.logline = val("wz-logline").trim();
      if (val("wz-outline") !== undefined) b.story_outline = val("wz-outline").trim();
      if (val("wz-audience") !== undefined) b.audience = val("wz-audience").trim();
      if (val("wz-shots") !== undefined) b.shot_count = Number(val("wz-shots")) || 8;
    } else if (st.step === 2) {
      if (val("wz-style-name") !== undefined) b.style_name = val("wz-style-name").trim();
      if (val("wz-style-desc") !== undefined) b.style_description = val("wz-style-desc").trim();
      if (val("wz-camera") !== undefined) b.camera_language = val("wz-camera").trim();
      if (val("wz-music-mood") !== undefined) b.music_mood = val("wz-music-mood");
      if (val("wz-sub-font") !== undefined) b.subtitle.font_style = val("wz-sub-font");
      if (val("wz-sub-color") !== undefined) b.subtitle.text_color = val("wz-sub-color");
      if (val("wz-sub-pill") !== undefined) {
        b.subtitle.pill_bg = val("wz-sub-pill") === "dark" ? "rgba(20,18,16,0.62)" : null;
      }
    } else if (st.step === 3) {
      if (val("wz-tts-provider") !== undefined) b.voice.provider = val("wz-tts-provider");
      if (val("wz-voice-id") !== undefined) b.voice.voice_id = val("wz-voice-id");
      if (val("wz-target-tool") !== undefined) b.target_tool = val("wz-target-tool").trim();
      if (val("wz-extra") !== undefined) b.extra_notes = val("wz-extra").trim();
    } else if (st.step === 4) {
      if (val("wz-json-in") !== undefined) st.importRawText = val("wz-json-in");
    }
  }

  async function refreshDirectorPrompt() {
    try {
      const res = await api.buildWizardPrompt(st.brief);
      st.generatedPrompt = res.prompt || "";
      const ta = document.getElementById("wz-prompt-out");
      if (ta) ta.value = st.generatedPrompt;
    } catch (err) {
      showToast(`生成提示词失败：${err.message}`, 3200);
    }
  }

  function updateRailActive() {
    if (!mountEl) return;
    mountEl.querySelectorAll("[data-go-step]").forEach((btn) => {
      btn.classList.toggle("active", Number(btn.dataset.goStep) === st.step);
    });
  }

  function bindStepEvents(cardEl) {
    const prevBtn = document.getElementById("btn-wz-prev");
    if (prevBtn) {
      prevBtn.addEventListener("click", () => {
        syncStepInputsFromDom();
        st.step = Math.max(1, st.step - 1);
        renderStep();
      });
    }

    const nextBtn = document.getElementById("btn-wz-next");
    if (nextBtn) {
      nextBtn.addEventListener("click", async () => {
        syncStepInputsFromDom();
        if (st.step === 1 && !st.brief.title) {
          showToast("请先填写作品标题");
          return;
        }
        st.step = Math.min(4, st.step + 1);
        renderStep();
        if (st.step === 4) await refreshDirectorPrompt();
      });
    }

    // Step 1 slider
    const slider = document.getElementById("wz-shots");
    if (slider) {
      slider.addEventListener("input", () => {
        const lbl = document.getElementById("wz-shots-val");
        if (lbl) lbl.textContent = `${slider.value} 镜`;
      });
    }

    // Step 2 visual style gallery -> IN-PLACE multi-tag + keyword filter (zero flash)
    const catWrap = document.getElementById("wz-style-cats");
    const gallery = document.getElementById("wz-inspire-gallery");
    const searchInput = document.getElementById("wz-style-search");
    const emptyHint = document.getElementById("wz-style-empty");
    let activeCat = "全部";
    const applyGalleryFilter = () => {
      if (!gallery) return;
      const q = (searchInput ? searchInput.value : "").trim().toLowerCase();
      let visibleCount = 0;
      gallery.querySelectorAll(".style-card").forEach((card) => {
        const tags = (card.dataset.tags || "").split(",");
        const catOk = activeCat === "全部" || tags.includes(activeCat);
        const searchOk = !q || (card.dataset.search || "").includes(q);
        const show = catOk && searchOk;
        card.classList.toggle("hidden", !show);
        if (show) visibleCount += 1;
      });
      if (emptyHint) emptyHint.classList.toggle("hidden", visibleCount > 0);
    };
    if (catWrap && gallery) {
      catWrap.querySelectorAll("[data-style-cat]").forEach((btn) => {
        btn.addEventListener("click", () => {
          activeCat = btn.dataset.styleCat;
          catWrap.querySelectorAll(".chip").forEach((c) => c.classList.remove("active"));
          btn.classList.add("active");
          applyGalleryFilter();
        });
      });
    }
    if (searchInput) {
      searchInput.addEventListener("input", applyGalleryFilter);
    }

    if (gallery) {
      gallery.querySelectorAll("[data-zoom-src]").forEach((zbtn) => {
        zbtn.addEventListener("click", (e) => {
          e.stopPropagation();
          openLightbox(zbtn.dataset.zoomSrc, zbtn.dataset.zoomCap || "");
        });
      });

      gallery.querySelectorAll("[data-inspire-idx]").forEach((card) => {
        card.addEventListener("click", () => {
          const idx = Number(card.dataset.inspireIdx);
          const item = (st.meta.style_inspirations || [])[idx];
          if (!item) return;
          st.brief.style_name = item.name;
          st.brief.style_description = item.visual_prompt_prefix;
          st.brief.camera_language = item.camera_language;
          st.brief.music_mood = item.music_mood;
          if (item.subtitle) {
            st.brief.subtitle.font_style = item.subtitle.font_style || "serif";
            st.brief.subtitle.text_color = item.subtitle.text_color || "#FAF4E8";
            st.brief.subtitle.pill_bg = item.subtitle.pill_bg || null;
          }

          const setVal = (id, v) => {
            const el = document.getElementById(id);
            if (el) el.value = v;
          };
          setVal("wz-style-name", item.name);
          setVal("wz-style-desc", item.visual_prompt_prefix);
          setVal("wz-camera", item.camera_language);
          setVal("wz-music-mood", item.music_mood);
          setVal("wz-sub-font", st.brief.subtitle.font_style);
          setVal("wz-sub-color", st.brief.subtitle.text_color);
          setVal("wz-sub-pill", st.brief.subtitle.pill_bg ? "dark" : "none");

          const subBox = document.getElementById("wz-sub-preview");
          if (subBox) subBox.innerHTML = renderSubtitlePreviewHtml();

          gallery.querySelectorAll(".style-card").forEach((c) => c.classList.remove("active"));
          card.classList.add("active");
        });
      });
    }

    // Sync active highlight when user custom-edits style name
    const elStyleName = document.getElementById("wz-style-name");
    if (elStyleName && gallery) {
      elStyleName.addEventListener("input", () => {
        const cur = elStyleName.value.trim();
        gallery.querySelectorAll("[data-inspire-idx]").forEach((c) => {
          const item = (st.meta.style_inspirations || [])[Number(c.dataset.inspireIdx)];
          c.classList.toggle("active", Boolean(item && item.name === cur));
        });
      });
    }

    ["wz-sub-font", "wz-sub-color", "wz-sub-pill"].forEach((id) => {
      const el = document.getElementById(id);
      if (el) {
        el.addEventListener("change", () => {
          syncStepInputsFromDom();
          const box = document.getElementById("wz-sub-preview");
          if (box) box.innerHTML = renderSubtitlePreviewHtml();
        });
      }
    });

    // Step 3 radio cards -> IN-PLACE class toggle (zero re-render)
    const aspectGrid = document.getElementById("wz-aspect-grid");
    if (aspectGrid) {
      aspectGrid.querySelectorAll("[data-aspect]").forEach((card) => {
        card.addEventListener("click", () => {
          st.brief.aspect = card.dataset.aspect;
          aspectGrid.querySelectorAll(".radio-card").forEach((c) => c.classList.remove("selected"));
          card.classList.add("selected");
        });
      });
    }
    const soundGrid = document.getElementById("wz-sound-grid");
    if (soundGrid) {
      soundGrid.querySelectorAll("[data-sound-preset]").forEach((card) => {
        card.addEventListener("click", () => {
          const p = card.dataset.soundPreset;
          if (p === "vo_silent") {
            st.brief.audio_mode = "narrator_only";
            st.brief.mute_clip_audio = true;
          } else if (p === "vo_ambient") {
            st.brief.audio_mode = "narrator_only";
            st.brief.mute_clip_audio = false;
          } else {
            st.brief.audio_mode = "multi_voice";
            st.brief.mute_clip_audio = false;
          }
          soundGrid.querySelectorAll(".radio-card").forEach((c) => c.classList.remove("selected"));
          card.classList.add("selected");
        });
      });
    }

    // Step 4 actions
    const btnRefresh = document.getElementById("btn-wz-refresh-prompt");
    if (btnRefresh) btnRefresh.addEventListener("click", refreshDirectorPrompt);

    const btnCopy = document.getElementById("btn-wz-copy-prompt");
    if (btnCopy) btnCopy.addEventListener("click", () => copyText(st.generatedPrompt, "编剧提示词"));

    const btnOpenCfg = document.getElementById("btn-wz-open-settings");
    if (btnOpenCfg && st.onOpenSettings) {
      btnOpenCfg.addEventListener("click", () =>
        st.onOpenSettings(async () => {
          st.meta = await api.getWizardMeta();
          renderStep();
        })
      );
    }

    const btnStop = document.getElementById("btn-wz-llm-stop");
    if (btnStop) {
      btnStop.addEventListener("click", () => {
        if (st.streamAbort) {
          st.streamAbort.abort();
          st.streamAbort = null;
        }
      });
    }

    const btnLlm = document.getElementById("btn-wz-llm-gen");
    if (btnLlm) {
      btnLlm.addEventListener("click", async () => {
        syncStepInputsFromDom();
        if (st.streamAbort) st.streamAbort.abort();
        const controller = new AbortController();
        st.streamAbort = controller;
        st.busy = true;
        st.streamPhase = "thinking";
        st.thinkingText = "";
        st.importRawText = "";
        st.validationResult = null;

        // In-place DOM transition (zero re-render flash)
        const panel = document.getElementById("wz-think-panel");
        const dot = document.getElementById("wz-think-dot");
        const label = document.getElementById("wz-think-label");
        const thinkBody = document.getElementById("wz-think-body");
        const jsonIn = document.getElementById("wz-json-in");
        const valBox = document.getElementById("wz-val-box");
        const stopBtn = document.getElementById("btn-wz-llm-stop");

        const setControlsBusy = (isBusy) => {
          btnLlm.disabled = isBusy;
          btnLlm.innerHTML = `${icon("sparkles")} ${isBusy ? "流式生成中..." : "一键生成剧本"}`;
          if (stopBtn) stopBtn.classList.toggle("hidden", !isBusy);
          const cfgBtn = document.getElementById("btn-wz-open-settings");
          if (cfgBtn) cfgBtn.disabled = isBusy;
          const vBtn = document.getElementById("btn-wz-validate");
          if (vBtn) vBtn.disabled = isBusy;
        };

        const autoScroll = (el) => {
          if (!el) return;
          const nearBottom = el.scrollHeight - el.scrollTop - el.clientHeight < 64;
          if (nearBottom) el.scrollTop = el.scrollHeight;
        };

        setControlsBusy(true);
        if (panel) {
          panel.classList.remove("hidden");
          panel.open = true;
        }
        if (dot) dot.className = "live-dot streaming";
        if (label) label.textContent = "思考中 · 等待首字...";
        if (thinkBody) thinkBody.textContent = "";
        if (jsonIn) jsonIn.value = "";
        if (valBox) valBox.innerHTML = "";

        try {
          await api.streamWizardGenerate(st.brief, {
            signal: controller.signal,
            onThinking: (delta) => {
              st.streamPhase = "thinking";
              st.thinkingText += delta;
              if (thinkBody) {
                thinkBody.textContent = st.thinkingText;
                autoScroll(thinkBody);
              }
              if (label) label.textContent = `思考中 · ${st.thinkingText.length} 字`;
            },
            onContent: (delta) => {
              st.streamPhase = "writing";
              st.importRawText += delta;
              if (jsonIn) {
                jsonIn.value = st.importRawText;
                autoScroll(jsonIn);
              }
              if (label) {
                label.textContent = st.thinkingText
                  ? `输出剧本中 · 已思考 ${st.thinkingText.length} 字`
                  : `流式输出剧本中 · ${st.importRawText.length} 字`;
              }
            },
            onDone: (res) => {
              st.streamPhase = "done";
              st.importRawText = JSON.stringify(res.project, null, 2);
              st.validationResult = res;
              if (jsonIn) jsonIn.value = st.importRawText;
              if (valBox) valBox.innerHTML = renderValidationSummary(res);
              if (dot) dot.className = "live-dot done";
              if (label) {
                label.textContent = st.thinkingText
                  ? `思考完成（${st.thinkingText.length} 字）· 剧本校验通过`
                  : "流式生成完成 · 剧本校验通过";
              }
              if (thinkBody && !st.thinkingText) {
                thinkBody.textContent = "（当前模型未返回独立思考链，正文已直接流式输出至下方）";
              }
              showToast("标准剧本已生成并完成校验");
            },
            onError: (errMsg, rawOut) => {
              st.streamPhase = "error";
              if (rawOut && jsonIn && !jsonIn.value) {
                st.importRawText = rawOut;
                jsonIn.value = rawOut;
              }
              st.validationResult = { error: errMsg };
              if (valBox) valBox.innerHTML = renderValidationSummary(st.validationResult);
              if (dot) dot.className = "live-dot";
              if (label) label.textContent = "生成中断";
              showToast(`生成失败：${errMsg}`, 3600);
            },
          });
        } catch (err) {
          if (err && err.name === "AbortError") {
            st.streamPhase = "idle";
            if (dot) dot.className = "live-dot";
            if (label) label.textContent = `已停止生成（已思考 ${st.thinkingText.length} 字）`;
            showToast("已停止生成");
          } else {
            st.streamPhase = "error";
            st.validationResult = { error: err.message };
            if (valBox) valBox.innerHTML = renderValidationSummary(st.validationResult);
            showToast(`生成失败：${err.message}`, 3600);
          }
        } finally {
          st.busy = false;
          st.streamAbort = null;
          setControlsBusy(false);
        }
      });
    }

    const btnVal = document.getElementById("btn-wz-validate");
    if (btnVal) {
      btnVal.addEventListener("click", async () => {
        syncStepInputsFromDom();
        try {
          st.validationResult = await api.validateScriptJson(st.importRawText);
        } catch (err) {
          st.validationResult = { error: err.message };
        }
        const box = document.getElementById("wz-val-box");
        if (box) box.innerHTML = renderValidationSummary(st.validationResult);
      });
    }

    const btnBlank = document.getElementById("btn-wz-create-blank");
    if (btnBlank) {
      btnBlank.addEventListener("click", async () => {
        syncStepInputsFromDom();
        try {
          const res = await api.createProject({ brief: st.brief });
          showToast(`已创建「${res.project.title}」`);
          if (st.onCreated) st.onCreated(res.id);
        } catch (err) {
          showToast(`创建失败：${err.message}`, 3200);
        }
      });
    }

    const btnFinish = document.getElementById("btn-wz-finish");
    if (btnFinish) {
      btnFinish.addEventListener("click", async () => {
        syncStepInputsFromDom();
        if (!st.importRawText.trim()) {
          showToast("请粘贴剧本 JSON，或点「以空白骨架创建」", 3000);
          return;
        }
        try {
          const valRes = await api.validateScriptJson(st.importRawText);
          st.validationResult = valRes;
          const created = await api.createProject({ project: valRes.project });
          showToast(`已创建「${created.project.title}」`);
          if (st.onCreated) st.onCreated(created.id);
        } catch (err) {
          st.validationResult = { error: err.message };
          const box = document.getElementById("wz-val-box");
          if (box) box.innerHTML = renderValidationSummary(st.validationResult);
          showToast(`创建失败：${err.message}`, 3400);
        }
      });
    }
  }

  function renderStep() {
    const cardEl = document.getElementById("wz-card-body");
    if (!cardEl) return;
    updateRailActive();

    const stepBody =
      st.step === 1
        ? renderStep1()
        : st.step === 2
          ? renderStep2()
          : st.step === 3
            ? renderStep3()
            : renderStep4();

    const footHtml =
      st.step < 4
        ? `
          <button class="btn ghost" id="btn-wz-prev" type="button" ${st.step === 1 ? "disabled" : ""}>上一步</button>
          <button class="btn primary lg" id="btn-wz-next" type="button">下一步 →</button>
        `
        : `
          <button class="btn ghost" id="btn-wz-prev" type="button">上一步</button>
          <button class="btn primary lg" id="btn-wz-finish" type="button">${icon("check")} 创建并进入工作台</button>
        `;

    cardEl.innerHTML = `${stepBody}<div class="wizard-foot">${footHtml}</div>`;
    bindStepEvents(cardEl);
  }

  function mountShell() {
    if (!mountEl) return;
    const railHtml = STEPS.map(
      (s) => `
        <button class="wizard-step-btn ${st.step === s.id ? "active" : ""}" type="button" data-go-step="${s.id}">
          <span class="step-num">${s.id}</span>
          <span>
            <strong style="display:block;font-size:13.5px;">${escapeHtml(s.title)}</strong>
            <span style="font-size:11.5px;color:var(--text-muted);">${escapeHtml(s.sub)}</span>
          </span>
        </button>
      `
    ).join("");

    mountEl.innerHTML = `
      <div class="wizard-shell reveal">
        <aside class="wizard-rail">${railHtml}</aside>
        <section class="wizard-card" id="wz-card-body"></section>
      </div>
    `;

    mountEl.querySelectorAll("[data-go-step]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        syncStepInputsFromDom();
        st.step = Number(btn.dataset.goStep);
        renderStep();
        if (st.step === 4) await refreshDirectorPrompt();
      });
    });

    renderStep();
  }

  async function mount(container, { onCreated, onOpenSettings } = {}) {
    mountEl = container;
    st = createInitialState();
    st.onCreated = onCreated;
    st.onOpenSettings = onOpenSettings;
    mountEl.innerHTML = `
      <div class="skeleton-card">
        <div class="skel-line" style="width:28%;"></div>
        <div class="skel-line" style="width:62%;"></div>
        <div class="skel-thumb"></div>
      </div>
    `;
    try {
      st.meta = await api.getWizardMeta();
      mountShell();
    } catch (err) {
      mountEl.innerHTML = `
        <div class="error-state">
          <div class="state-icon">${icon("alert")}</div>
          <h3>无法加载向导配置</h3>
          <p class="field-hint">${escapeHtml(err.message)}</p>
          <button class="btn primary" id="btn-wz-retry" type="button">重试</button>
        </div>
      `;
      const retry = document.getElementById("btn-wz-retry");
      if (retry) retry.addEventListener("click", () => mount(container, { onCreated, onOpenSettings }));
    }
  }

  window.OmniWizard = { mount };
})();
