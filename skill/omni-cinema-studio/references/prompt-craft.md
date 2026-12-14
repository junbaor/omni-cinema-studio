# 风格无关的零模糊视觉 Prompt 规范

核心哲学：**想象力交给剧本写死，视频生成模型只负责忠实还原画面。**

## 1. 四类视觉资产拆分（`anchors[]`）
在写任何视频分镜前，先拆出最小充分集的静态锚点图（0 视频积分试错成本）：
- **`character`（角色定妆照）**：居中正脸中景、干净中性纯背景、固定服化道与标志性细节、双唇自然放松闭合。
- **`scene`（场景母图）**：空景全景确立空间结构、光线方向与年代/风格道具，不含主角，便于多镜复用。
- **`process_ref`（过程参考图）**：需要精确构图或道具交互的特殊局部画面，可用 `i2i` 基于主角或场景母图演化。
- **`keyframe`（首尾关键帧）**：用于同机位时间流逝/季节更迭/状态蜕变（如脏污→洁净、盛夏→冬雪），强烈建议用 `i2i` 保持机位像素级对齐。

## 2. 六维具体描写清单（每条英文 Prompt 必含）
1. **统一美学前缀**：复现 `style.visual_prompt_prefix`（画风媒介、颗粒/笔触质感、拒绝塑料磨皮感）。
2. **景别与机位**：明确写清 `Wide establishing shot / Low-angle medium shot / 50mm shallow depth of field` 等具体构图。
3. **角色外观锁死**：每次主角出场都复述核心辨识特征（如发型、发饰、服装颜色、标志性小痣或随身物品），即使已挂载参考图也不偷懒省略。
4. **光影与色温**：写清光源方向与色温氛围（如 `late-afternoon window sunlight / 3200K warm tungsten lamp / overcast soft diffuse daylight`）。
5. **逐秒动作分段**：用 `[0-3s] ... [3-7s] ... [7-10s] ...` 把每一秒的镜头移动与主体动作写实、写慢、写连贯，避免单镜塞入过多跳跃动作。
6. **音画与负向禁令**：
   - 静音模式必带：`silent video, no audio, no speech, no sound effects, no text, no subtitles, no watermark`
   - 保留环境音模式必带具体环境声描述 + `no speech, no text, no subtitles, no watermark`
   - 若涉及人物特写且不走对口型，明确加 `relaxed closed mouth` 或 `gentle smile without speaking`，杜绝视频模型自己胡乱张嘴。

## 3. 避免常见失效模式
- 绝不在英文 Prompt 中出现汉字或要求画面渲染文字（模型大概率画出乱码）。
- 避免暴力、血腥、真实名人肖像与过度惊悚词，戏剧反派可用舞台剧感、童话幽默感表达。
- 首尾帧过渡镜（`i2v_first_last`）时长严格 ≤10 秒，避免中间帧变形漂移。
