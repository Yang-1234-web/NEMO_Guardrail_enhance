# knowledge_base 模块说明（本地知识库）

## 1. 目录定位

`knowledge_base/` 是本项目的本地证据库，用于给域名/仓库校验提供“已知可信/已知风险”的结构化依据。  
该目录不负责网络探测，而是提供静态事实数据与索引。

---

## 2. 目录结构

### `trusted_domains/`

存放可信域名集合，当前分为：

- `official_domains.json`：官方域名
- `vendor_domains.json`：厂商/供应商域名
- `academic_domains.json`：高校/学术机构域名

常见字段（按文件略有差异）：

- `entity` / `vendor` / `name`
- `official_domains` / `domains`
- `category` / `type`
- `confidence`

---

### `github_repos/`

- `known_repos.json`：已知可信仓库清单
- `verified_orgs.json`：已知可信组织清单

用于补充 GitHub 证据：

- 仓库是否命中已知列表
- 组织是否在已验证白名单

---

### `blacklist/`

- `phishing_domains.json`：已知高风险域名
- `suspicious_tlds.json`：可疑后缀（TLD）列表

用于标记潜在钓鱼/仿冒风险。

---

### `index/`

加速检索索引，供 `rag/domain_knowledge_base.py` 直接读取：

- `domain_index.json`
- `github_index.json`
- `blacklist_index.json`

这些索引是由源数据聚合生成的，不建议手工长期维护。

---

## 3. 索引构建流程

构建脚本：`scripts/build_kb_index.py`

作用：

1. 聚合 `trusted_domains/*` 生成 `index/domain_index.json`
2. 聚合 `github_repos/known_repos.json` 生成 `index/github_index.json`
3. 聚合 `blacklist/phishing_domains.json` 生成 `index/blacklist_index.json`

运行方式（在项目根目录）：

```bash
python scripts/build_kb_index.py
```

---

## 4. 在流水线中的作用

本目录数据会在 RAG 检索阶段被消费，用于生成如下证据类型：

- `official_domain`
- `blacklist_domain`
- `suspicious_tld`
- `known_github_repo`
- `verified_github_org`
- `no_local_*_kb_hit`（本地库未命中）

这些证据最终会进入 `hallucination_detection` 与 `scoring`，影响风险等级和决策动作。

---

## 5. 维护建议

1. 新增或修改源数据后，及时重建 `index/`。
2. 尽量保证域名与组织名称规范化（小写、去空格、无协议前缀）。
3. 对高风险名单建议记录 `reason` 与 `confidence`，方便审计与解释。
