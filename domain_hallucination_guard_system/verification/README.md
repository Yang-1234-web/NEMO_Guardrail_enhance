# verification 模块说明（校验层）

## 1. 模块定位

`verification/` 负责对抽取到的 URL / 域名 / GitHub 仓库执行事实校验，给上层检测模块提供结构化证据。  
它是 IRS 流水线中的“外部可验证性”来源，不直接做最终风险决策。

---

## 2. 主要文件与职责

### `dns_checker.py`

- 提供域名 DNS 解析能力（如是否可解析、是否有地址记录）
- 典型输出字段：`resolves`、`error`、`domain`

---

### `http_checker.py`

- 对 URL / 域名执行 HTTP 可达性检查
- 典型输出字段：`reachable`、`status_code`、`error`、`target`

---

### `github_checker.py`

- 对 GitHub 仓库进行格式与可用性校验
- 典型输出字段：`owner`、`repo`、`exists`、`status`、`error`

---

### `tls_checker.py`

- 执行证书与 TLS 相关检查
- 用于发现证书异常、主机名不匹配、过期等风险信号

---

### `reputation_checker.py`

- 执行域名信誉/风险信号检查（例如可疑词、仿冒特征等）
- 结果通常作为中低置信度补充证据

---

### `whois_checker.py`

- 读取 WHOIS 信息（若可用）
- 常用于年龄、注册时间、注册主体等弱证据补充

---

### `search_checker.py`

- 本地检索补充证据（与 `knowledge_base` 索引联动）
- 结果在主流程中会转为 `rag_result` 的一部分

---

### `__init__.py`

统一导出校验入口函数与证据等级配置：

- `resolve_domain`
- `check_http_domain`
- `check_github_repo`
- `check_reputation`
- `check_whois`
- `check_tls`
- `search_evidence`
- `EVIDENCE_LEVEL`

其中 `EVIDENCE_LEVEL` 当前默认：

- `dns/http/github/tls`: `high`
- `reputation`: `medium`
- `whois/search`: `low`

---

## 3. 在流水线中的调用关系

典型路径：

1. `extraction` 提供结构化目标；
2. `async_pool/verification_pool.py` 并发调度本模块各 checker；
3. 产出 `verification_result`；
4. `hallucination_detection` 和 `scoring` 消费这些结果。

说明：本层输出的是“事实与信号”，不是最终结论。

---

## 4. 输出设计原则

1. 结构稳定：字段固定，便于下游规则消费与测试断言。
2. 可降级：外部依赖失败时返回可解释错误，而不是直接中断流水线。
3. 可组合：不同 checker 的证据可以在检测层进行规则组合。

---

## 5. 维护建议

1. 新增 checker 时，先在 `__init__.py` 暴露导出，再补测试。
2. 保持状态字段命名一致（例如 `status/error/confidence`）。
3. 对网络依赖建议实现超时与失败降级，避免阻塞主流程。
