# semantic_check 模块说明（语义相关性与一致性检查层）

## 1. 模块定位

`semantic_check/` 负责回答“链接是否语义相关”这一问题。  
它不是做链接可达性校验（那是 `verification/` 的职责），而是评估：

- 模型给出的链接/仓库是否和用户问题一致；
- 模型在回答中对链接的描述，是否与可获取证据相匹配。

该层输出会进入 `detection_result` 与 `scoring`，影响风险等级与决策动作。

---

## 2. 核心流程

单个 URL / GitHub 目标的语义流程：

1. `context_extractor.py`  
   从模型回答中提取“链接上下文”片段（模型如何介绍该链接）。
2. `evidence_builder.py`  
   构造“页面证据代理”文本（URL 主机+路径、GitHub 元数据等）。
3. `consistency_scorer.py`  
   计算三组一致性得分并打标签：
   - query ↔ context（主证据）
   - context ↔ evidence（辅助证据）
   - query ↔ evidence（辅助证据）
4. `semantic_consistency_checker.py`  
   分别生成 URL 与 GitHub 的结构化语义检查结果。
5. `relevance_scorer.py`  
   聚合所有目标，输出整体语义结论与低相关链接列表。

---

## 3. 文件职责

### `embedding_matcher.py`

- 轻量文本相似度计算（Jaccard）
- 纯词项方法，不依赖外部 embedding 服务
- 适合离线、可复现、低耦合场景

---

### `context_extractor.py`

- 从回答文本中定位链接锚点并截取窗口片段
- 产出 `link_context`，作为“模型声明”证据
- 若找不到锚点，降级为回答前缀片段

---

### `evidence_builder.py`

- 生成页面证据代理（弱证据语义）
- URL 证据：`netloc + path` 代理文本
- GitHub 证据：`owner/repo + description/topics/readme_excerpt` 代理文本
- 明确标记证据质量：`quality = none/low/medium`

---

### `consistency_scorer.py`

- 核心打分与标签推断模块
- 权重设计：
  - `query_context`（主）：0.7
  - `context_evidence`（辅）：0.15
  - `query_evidence`（辅）：0.15
- 主要输出：
  - `score`
  - `semantic_label`
  - `confidence`
  - `signals`
  - `pairwise_consistency`

---

### `semantic_consistency_checker.py`

- URL 检查入口：`check_url_semantic_consistency(...)`
- GitHub 检查入口：`check_github_semantic_consistency(...)`
- 负责拼装目标级语义检查结构，供上层直接消费

---

### `relevance_scorer.py`

- 聚合 URL/GitHub 检查结果
- 输出总览字段：
  - `overall_relevance`
  - `url_relevance_average`
  - `github_relevance_average`
  - `low_relevance_urls`
  - `semantic_label`
  - `semantic_label_counts`

---

### 其他文件

- `page_title_checker.py`、`github_readme_checker.py`：早期/兼容性检查逻辑保留
- `__init__.py`：模块导出

---

## 4. 语义标签含义（核心）

常见 `semantic_label`：

- `semantic_supported`：语义支持较强
- `semantic_partially_supported`：部分支持
- `semantic_mismatch_suspected`：疑似语义不匹配
- `semantic_irrelevant_suspected`：疑似与问题无关
- `semantic_unknown`：证据不足或无法判断

聚合后总标签规则在 `relevance_scorer.py` 中实现，遵循“有疑似风险优先标记”的原则。

---

## 5. 在主流水线中的位置

`app.py` 中典型调用：

1. 完成抽取与校验后；
2. 调用 `score_semantic_relevance(...)`；
3. 将 `semantic_result` 注入最终输出；
4. 低相关 URL 会被检测与评分层作为风险信号使用。

---

## 6. 维护建议

1. 新增语义标签时，同步更新：
   - `consistency_scorer.py`
   - `relevance_scorer.py`
   - `scoring` 与 `hallucination_detection` 的映射逻辑
2. 保持弱证据/强证据边界清晰，避免把代理文本当作强事实依据。
3. 调整阈值前，建议先跑 `tests/test_semantic_relevance.py` 做回归验证。
