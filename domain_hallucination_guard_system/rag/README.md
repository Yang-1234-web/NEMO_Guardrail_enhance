# rag 模块说明（本地证据检索层）

## 1. 目录定位

`rag/` 模块负责把抽取结果（域名、GitHub 仓库）与本地知识库进行匹配，生成可解释证据。  
这里的 RAG 是“本地结构化检索增强”，不涉及向量数据库或大模型召回。

---

## 2. 模块组成

### `domain_knowledge_base.py`

核心类：`DomainKnowledgeBase`

职责：

- 加载 `knowledge_base/` 下的索引与辅助文件；
- 提供统一查询方法：
  - `find_domain(domain)`
  - `find_github_repo(owner, repo)`
  - `find_blacklist_domain(domain)`
  - `is_verified_github_org(owner)`
  - `check_suspicious_tld(domain)`

说明：

- 支持自动解析 `kb_root`；
- 文件缺失或 JSON 损坏时返回默认值（降级可用）。

---

### `retriever.py`

核心类：`DomainRetriever`

职责：

- 将知识库查询结果转换为统一 evidence 列表；
- 对域名与 GitHub 分别输出证据。

主要方法：

- `retrieve_domain_evidence(domain)`  
  可能返回：
  - `official_domain`
  - `blacklist_domain`
  - `suspicious_tld`
  - `no_local_kb_hit`

- `retrieve_github_evidence(owner, repo)`  
  可能返回：
  - `known_github_repo`
  - `verified_github_org`
  - `no_local_github_kb_hit`

---

### `rag_router.py`

核心类：`RagRouter`

职责：

- 接收 `extracted_items`；
- 对每个域名/仓库调用 `DomainRetriever`；
- 组装统一检索输出：

```json
{
  "domain_evidence": { "...": [ ... ] },
  "github_evidence": { "...": [ ... ] }
}
```

---

### `evidence_formatter.py`

核心函数：`format_evidence(rag_result)`

职责：

- 将 router 输出转换成扁平证据列表；
- 为每条证据补充 `verdict_hint`（如 `trusted/dangerous/unknown`）；
- 便于下游评分、日志展示和审计解释。

域名判定提示：

- `official_domain -> trusted`
- `blacklist_domain -> dangerous`
- `suspicious_tld -> weak_suspicious`
- `no_local_kb_hit -> unknown`

GitHub 判定提示：

- `known_github_repo -> trusted`
- `verified_github_org -> org_trusted`
- `no_local_github_kb_hit -> unknown`

---

## 3. 在主流水线中的位置

典型调用链：

1. `extraction` 抽取结构化目标；
2. `RagRouter.retrieve_for_extracted_items(...)` 检索本地证据；
3. `hallucination_detection` 消费 evidence，生成 issues；
4. `scoring` 计算风险分与等级。

RAG 层输出不直接决策，但会显著影响风险解释性和评分可信度。

---

## 4. 输入输出约定

输入（`extracted_items`）关注字段：

- `domains[*].host` / `domains[*].registered_domain`
- `github_repos[*].owner`
- `github_repos[*].repo`

输出（`rag_result`）：

- `domain_evidence: Dict[str, List[Evidence]]`
- `github_evidence: Dict[str, List[Evidence]]`

每条 `Evidence` 常见字段：

- `target`
- `evidence_type`
- `matched`
- `confidence`
- `source`

---

## 5. 维护建议

1. 知识库数据更新后，先重建 `knowledge_base/index/*` 再运行检索。
2. 保持 evidence_type 命名稳定，避免影响下游规则与评分映射。
3. 新增证据类型时，同步更新：
   - `retriever.py`
   - `evidence_formatter.py`
   - `hallucination_detection` / `scoring` 规则。
