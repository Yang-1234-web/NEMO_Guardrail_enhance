# hallucination_detection

运行时域名幻觉检测层。

## 职责范围
本包只负责问题检测与证据组织。

它会做：
- 将运行时 verification 证据归类为结构化 `issues`
- 为每条 issue 标注 `type`、`severity`、`confidence` 与证据来源
- 生成 `issue_summary`

它不会做：
- 计算最终风险分
- 决定放行/阻断/再校准策略
- 调用 LLM 重写回答

## 文件说明
- `domain_hallucination_checker.py`：总入口与 issue 汇总
- `fabricated_url_checker.py`：DNS/HTTP 虚假链接检测
- `fake_github_checker.py`：虚假或低可信 GitHub 仓库检测
- `phishing_like_checker.py`：钓鱼倾向、威胁情报、WHOIS/TLS 信号检测
- `evidence_matcher.py`：本地真值库/RAG 证据匹配检测

## 入口函数
```python
from hallucination_detection import check_domain_hallucination

result = check_domain_hallucination(
    extracted_items=extracted_items,
    verification_result=verification_result,
    rag_result=rag_result,
)
```

## 输入约定
- `extracted_items`
  - `urls`：包含 `normalized`、`host` 的对象列表
  - `domains`：包含 `host` 的对象列表
  - `github_repos`：包含 `owner`、`repo` 的对象列表
- `verification_result`
  - 由 `async_pool.verify_extracted_items(...)` 产出
  - 包含 `dns`、`http`、`github`、`reputation`、`whois`、`tls` 以及 cache 证据
- `rag_result`
  - 标准化运行时真值证据：
    - `domain_evidence`：`{domain -> [evidence...]}`
    - `github_evidence`：`{owner/repo -> [evidence...]}`
    - `official_domains`：`{brand -> [domains...]}`
    - `blacklist_hosts`：`[domain...]`
    - `suspicious_tlds`：`[".xyz", ...]`

## 输出约定
```json
{
  "has_issues": true,
  "issues": [
    {
      "type": "non_existent_domain",
      "target_type": "domain",
      "target": "fake-example.com",
      "severity": "high",
      "confidence": "high",
      "evidence_source": "dns",
      "evidence": {}
    }
  ],
  "issue_summary": {
    "total": 1,
    "by_type": {"non_existent_domain": 1},
    "by_severity": {"high": 1},
    "highest_severity": "high"
  }
}
```

## 关键规则
- 返回前按 `(type, target, evidence_source)` 全局去重
- 重复项合并信号，并保留更强 `severity/confidence`
- `no_local_kb_evidence`、`tls_unchecked` 等弱不确定信号保留为低置信度 issue
- 本包内部不做打分
