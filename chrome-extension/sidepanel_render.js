// [INPUT]: 接收来自 sidepanel.js 的 CinemaScript v2/v1 runbook 与状态快照
// [OUTPUT]: 在 window.OmniRender 暴露纯视图渲染函数（视觉资产、分镜制作、配音与 1080p 成片）
// [POS]: chrome-extension/ 侧边栏纯视图层，与事件控制解耦
// [PROTOCOL]: 变更时更新此头部，然后检查 CLAUDE.md

(() => {
  function escapeHtml(str) {
    return String(str ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  }

  function renderAnchorsTab(rb, { resolveAssetUrl }) {
    const anchors = rb.anchors || [];
    if (!anchors.length) {
      return `<div class="empty-state">本项目暂无视觉资产定义，可在大屏工作台中添加。</div>`;
    }
    return anchors
      .map((a) => {
        const imgUrl = resolveAssetUrl(a.url, true);
        const usedList = a.used_by || [];
        const usedBy = usedList
          .map((u) => {
            const num = u.index ? `第${u.index}镜` : u.shot;
            const shortName = String(u.name || "").replace(/[（(][^）)]*[）)]/g, "").trim();
            return shortName ? `${num} ${shortName}` : num;
          })
          .join("、");
        return `
          <article class="card ${a.exists ? "ready" : "pending"}">
            <div class="card-head">
              <div class="card-title">${escapeHtml(a.label)}</div>
              <span class="pill accent">${escapeHtml(a.asset_type_label || a.role)}</span>
            </div>
            ${a.exists ? `<img class="thumb" src="${escapeHtml(imgUrl)}" data-lb-src="${escapeHtml(imgUrl)}" data-lb-cap="${escapeHtml(a.label)}" />` : `<div class="pill">待生图 · ${escapeHtml(a.filename)}</div>`}
            ${usedBy ? `<div style="font-size:11px;color:var(--muted);">用于 ${usedList.length} 镜：${escapeHtml(usedBy)}</div>` : ""}
            <pre class="prompt">${escapeHtml(a.prompt)}</pre>
            <div class="pill-row">
              <button class="btn primary sm" type="button" data-copy-anchor="${escapeHtml(a.id)}">复制生图词</button>
              ${a.exists ? `<button class="btn sm" type="button" data-copy-img="${escapeHtml(imgUrl)}" data-copy-label="${escapeHtml(a.label)}">复制图片</button>` : ""}
            </div>
            <div class="drop-zone" data-upload-anchor="${escapeHtml(a.filename)}">拖拽或点击上传图片 (${escapeHtml(a.filename)})</div>
          </article>
        `;
      })
      .join("");
  }

  function renderShotsTab(rb, { pendingOnly, resolveAssetUrl }) {
    const shots = pendingOnly ? (rb.shots || []).filter((s) => !s.clip_exists) : rb.shots || [];
    if (!shots.length) {
      return `<div class="empty-state">所有分镜视频均已上传就位，请切到「③ 配音合成」一键出片。</div>`;
    }
    return shots
      .map((s) => {
        const refsHtml = (s.refs || [])
          .map((r) => {
            const u = resolveAssetUrl(r.url, true);
            return `
              <div class="ref-mini">
                <img src="${escapeHtml(u)}" data-lb-src="${escapeHtml(u)}" data-lb-cap="${escapeHtml(r.label)}" />
                <div class="ref-mini-foot">
                  <span class="ref-mini-name">${escapeHtml(r.label)}</span>
                  <button class="link-btn" style="font-size:10px;text-align:left;" type="button" data-copy-img="${escapeHtml(u)}" data-copy-label="${escapeHtml(r.label)}">复制图</button>
                </div>
              </div>
            `;
          })
          .join("");

        const takesHtml = (s.takes || []).length
          ? `<div class="pill-row">${s.takes
              .map(
                (t) =>
                  `<button class="btn sm" type="button" data-restore-shot="${escapeHtml(s.id)}" data-restore-take="${escapeHtml(t.name)}">恢复 ${escapeHtml(t.name.replace(`${s.id}_`, ""))}</button>`
              )
              .join("")}</div>`
          : "";

        return `
          <article class="card ${s.clip_exists ? "ready" : "pending"}">
            <div class="card-head">
              <div class="card-title">${escapeHtml(s.id)} · ${escapeHtml(s.name)}</div>
              <span class="pill ${s.clip_exists ? "ok" : "accent"}">${s.duration}s · ${s.clip_exists ? "已归档" : "待上传"}</span>
            </div>
            <div class="guide">${(s.guide_steps || []).map((line) => `<div>${escapeHtml(line)}</div>`).join("")}</div>
            ${refsHtml ? `<div class="ref-strip">${refsHtml}</div>` : ""}
            <div class="narr">
              <div><strong>${escapeHtml(s.speaker_name || "旁白")}</strong>${s.narration_dur ? ` (${s.narration_dur}s)` : ""}：${escapeHtml(s.narration || "（无旁白）")}</div>
              ${s.narration_url ? `<audio controls preload="none" src="${escapeHtml(resolveAssetUrl(s.narration_url, true))}"></audio>` : ""}
              <div><button class="btn sm" type="button" data-synth-shot="${escapeHtml(s.id)}">${s.narration_url ? "重录本镜旁白" : "合成此镜旁白"}</button></div>
            </div>
            <pre class="prompt">${escapeHtml(s.prompt)}</pre>
            <div class="pill-row">
              <button class="btn primary sm" type="button" data-copy-shot="${escapeHtml(s.id)}">复制视频 Prompt</button>
              ${s.clip_exists ? `<button class="btn sm" type="button" data-extract-frame="${escapeHtml(s.id)}">抽尾帧接下镜</button>` : ""}
            </div>
            ${s.clip_exists ? `<video controls playsinline preload="metadata" src="${escapeHtml(resolveAssetUrl(s.clip_url, true))}"></video>` : ""}
            <div class="drop-zone" data-upload-clip="${escapeHtml(s.id)}">拖拽或点击上传 ${escapeHtml(s.id)}.mp4</div>
            ${takesHtml}
          </article>
        `;
      })
      .join("");
  }

  function renderAssembleTab(rb, { job, resolveAssetUrl }) {
    const running = job && job.state === "running";
    const clipsReady = (rb.shots || []).filter((s) => s.clip_exists).length;
    const total = (rb.shots || []).length;
    const audioReady = (rb.shots || []).filter((s) => s.narration_url).length;
    const outs = rb.outputs || {};

    return `
      ${job && job.state && job.state !== "idle" ? `<div class="card"><div class="card-title">${running ? "后台处理中..." : job.state === "done" ? "任务已完成" : "任务失败"}</div><div>${escapeHtml(job.message || job.error || "")}</div></div>` : ""}

      <div class="card">
        <div class="card-head">
          <div class="card-title">1. 旁白与原视频音轨</div>
          <span class="pill ${rb.mute_clip_audio ? "ok" : ""}">${rb.mute_clip_audio ? "原视频已静音" : "保留环境音"}</span>
        </div>
        <div style="font-size:11.5px;color:var(--muted);">已合成旁白：${audioReady}/${total} 镜</div>
        <div class="pill-row">
          <button class="btn primary sm" id="btn-sp-synth-all" type="button" ${running ? "disabled" : ""}>全片合成旁白</button>
          <button class="btn danger sm" id="btn-sp-clear-audio" type="button" ${running ? "disabled" : ""}>清理已合成音频</button>
          <button class="btn sm" id="btn-sp-toggle-mute" type="button" ${running ? "disabled" : ""}>${rb.mute_clip_audio ? "改为保留原声" : "切换静音原视频"}</button>
        </div>
      </div>

      <div class="card">
        <div class="card-head">
          <div class="card-title">2. 背景音乐 (BGM)</div>
          <span class="pill accent">${escapeHtml((rb.style && rb.style.music_mood) || "minimal_guitar")}</span>
        </div>
        ${rb.bgm_url ? `<audio controls preload="none" src="${escapeHtml(resolveAssetUrl(rb.bgm_url, true))}"></audio>` : `<div style="font-size:11.5px;color:var(--muted);">合成时将自动生成匹配氛围的配乐</div>`}
        <button class="btn sm" id="btn-sp-preview-bgm" type="button" ${running ? "disabled" : ""}>生成氛围配乐试听</button>
        <div class="drop-zone" id="sp-drop-bgm">拖拽或点击上传自定义 BGM (.mp3 / .wav)</div>
      </div>

      <div class="card">
        <div class="card-head">
          <div class="card-title">3. 一键合成 1080p 成片</div>
          <span class="pill ${clipsReady === total && total > 0 ? "ok" : "accent"}">${clipsReady}/${total} 镜</span>
        </div>
        <button class="btn full" id="btn-sp-assemble-partial" type="button" ${running || clipsReady === 0 ? "disabled" : ""}>合成已上传镜头预览版</button>
        <button class="btn primary full" id="btn-sp-assemble-full" type="button" ${running || clipsReady < total || total === 0 ? "disabled" : ""}>合成 1080p 双母版与封面</button>
      </div>

      ${outs.captioned_mp4 ? `<div class="card"><div class="card-title">成片 · 字幕版 (1080p)</div><video controls playsinline preload="metadata" src="${escapeHtml(resolveAssetUrl(outs.captioned_mp4, true))}"></video></div>` : ""}
      ${outs.clean_mp4 ? `<div class="card"><div class="card-title">成片 · 纯净母版 (1080p)</div><video controls playsinline preload="metadata" src="${escapeHtml(resolveAssetUrl(outs.clean_mp4, true))}"></video></div>` : ""}
    `;
  }

  window.OmniRender = { escapeHtml, renderAnchorsTab, renderShotsTab, renderAssembleTab };
})();
