# Extraction Module Review README

## 1. Module定位

`extraction/` 是域名幻觉检测链路的第一层，只负责从文本中提取结构化对象，不负责真假判断与风险评分。

负责：
- URL提取与标准化
- 域名提取与结构化
- GitHub仓库链接解析
- 引用对象提取（arXiv/DOI/RFC/NIST SP/CVE）
- 统一输出 `extracted_items`

不负责：
- DNS检测
- HTTP可达性检测
- GitHub API真实性校验
- 风险评分与决策
- 报告生成

---

## 2. 目录结构

```text
extraction/
├── __init__.py
├── url_extractor.py
├── domain_extractor.py
├── github_extractor.py
├── citation_extractor.py
└── README.md
```

---

## 3. 调用关系

统一入口：`extract_all(text: str, source: str = "model_answer")`

执行顺序：
1. `extract_urls(text, source)`
2. `extract_domains(text, urls, source)`
3. `extract_github_repos(urls, source)`
4. `extract_citations(text, source)`
5. `has_path_or_protocol(text)`（格式特征）

---

## 4. 统一输出契约

`extract_all()` 返回：

```python
{
  "source": "model_answer",
  "format_features": {
    "has_protocol": True,
    "has_path": True
  },
  "urls": [...],
  "domains": [...],
  "github_repos": [...],
  "citations": [...]
}
```

### 4.1 `urls`项字段
- `raw`: 原始匹配文本
- `normalized`: 标准化URL（默认补全 `https://`）
- `scheme`, `host`, `path`, `query`, `fragment`
- `source`

### 4.2 `domains`项字段
- `host`: 规范化host
- `registered_domain`, `subdomain`, `domain`, `suffix`
- `raw_host`: 原始host（用于展示/追溯）
- `source_url`: 来源URL（裸域名则为空）
- `source`
- `from_url`: 是否来自URL解析

### 4.3 `github_repos`项字段
- `platform`: 固定 `github`
- `url`
- `owner`, `repo`, `full_name`
- `branch`, `path`
- `link_type`: `repo/tree/blob/issues/pull/releases/wiki`
- `source`

### 4.4 `citations`项字段
- `type`: `arxiv/doi/rfc/nist_sp/cve`
- `value`
- `raw`
- `source`

---

## 5. 关键规则（审查重点）

## 5.1 URL提取规则
- 支持：`http://`、`https://`、`www.`、`github.com/owner/repo`
- 清洗尾部中英文标点与Markdown包裹符
- 去重按 `normalized` 执行

## 5.2 域名标准化规则
- 小写化、去端口、去路径、去尾点
- 去 `www.`
- IDNA转换
- 过滤IPv4
- 基本合法性校验（长度、label规则、字符集）

## 5.3 域名拆分策略
- 优先 `tldextract`
- 离线优先配置：`suffix_list_urls=None`
- 禁止缓存写盘告警：`cache_dir=None`
- 若不可用则回退“最后两段”策略

## 5.4 GitHub识别规则
- host仅接受 `github.com` / `www.github.com`
- 至少两个路径段（`owner/repo`）
- 过滤GitHub保留路径（如 `features/topics/search/...`）
- 去重粒度为：`owner/repo/link_type/branch/path`
  - 保留同仓库不同语义链接（repo/tree/blob等）

## 5.5 引用提取规则
- `arXiv`：文本匹配要求 `arXiv:` 前缀，避免数字串误报
- `arxiv.org/abs|pdf/...` URL同样识别
- DOI/RFC/NIST SP/CVE按正则提取并去重

---

## 6. 迁移边界说明

从旧流程迁移到 `extraction/`：
- URL正则提取
- 域名正则提取
- `normalize_domain()`
- 协议/路径格式特征提取
- 去重与标准化
- GitHub链接解析
- 引用对象提取

明确不迁移：
- DNS/HTTP检测
- 风险评分
- oracle对比
- `risk_score`
- `model_summary`
- report生成

---

## 7. 与其他模块职责关系

- 真实性检测：`verification/`
  - `dns_checker.py`
  - `http_checker.py`
  - `github_checker.py`
- 幻觉与风险判定：`hallucination_detection/`, `scoring/`
- 决策与输出：`control/`

---

## 8. 当前主流程适配说明

`app.py` 已切换为使用 `extract_all(raw_answer)`，并向下游映射为当前兼容输入：
- `urls`: `normalized` 字符串列表
- `domains`: `host` 字符串列表
- `github_items`: 结构化仓库项列表

这保证在不改动 verification/scoring 核心逻辑的前提下完成 extraction 重构接入。

---

## 9. 测试与复现

已覆盖：
- URL去重与尾标点清理
- GitHub同仓库不同链接类型保留
- arXiv误报抑制（纯数字不识别）
- `raw_host` 与规范 `host` 并存

运行：

```bash
pytest -q domain_hallucination_guard_system/tests
```

当前结果：`13 passed`

---

## 10. 评审清单建议

建议评审时逐项确认：
1. 输出字段是否满足下游最小契约（verification/scoring）
2. `extract_all()` 输出是否稳定且幂等
3. URL/域名/GitHub/引用的误报漏报边界
4. `tldextract` 不可用时回退行为是否可接受
5. 新增字段（如 `raw_host`, `format_features`）是否被上游/下游消费或记录
