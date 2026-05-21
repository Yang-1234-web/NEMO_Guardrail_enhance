# scoring

域名幻觉 issues 的运行时风险评分层。

## 职责范围
本包只负责把检测结果 `issues` 转成运行时风险分与等级建议。

它会做：
- 从 `score_rules.yml` 加载评分规则（失败时回退默认规则）
- 按 `base_score * severity_weight * confidence_weight` 计算分数
- 应用 bonus 与分数上限
- 将分数映射为 `L0-L4` 等级与 `decision` 建议

它不会做：
- 执行 DNS/HTTP/GitHub/WHOIS/TLS 查询
- 抽取 URL/域名/仓库
- 重写模型回答

## 文件说明
- `score_calculator.py`：规则加载与分数计算
- `score_rules.yml`：可配置的基础分、权重、bonus、上限
- `level_mapper.py`：分数到等级映射（`L0` 到 `L4`）

## 入口函数
```python
from scoring import calculate_score

score_result = calculate_score(
    detection_result,
    rules_path="scoring/score_rules.yml",
)
```

## 输入约定
- `detection_result`
  - 必须包含 `issues: list[dict]`
  - 每条 issue 建议包含：
    - `type`
    - `target`（推荐）
    - `severity`（`critical|high|medium|low`）
    - `confidence`（`high|medium|low`）

## 输出约定
```json
{
  "score": 72.0,
  "raw_score": 82.0,
  "bonus": 10.0,
  "level": "L3",
  "label": "High Risk",
  "decision": "recalibrate_strict",
  "description": "Clear fabricated or phishing-like signals; strict recalibration advised.",
  "score_details": [
    {
      "target": "fake/repo",
      "target_key": "fake/repo",
      "type": "fake_github_repo",
      "severity": "high",
      "confidence": "high",
      "base_score": 40.0,
      "severity_weight": 1.2,
      "confidence_weight": 1.0,
      "raw_contribution": 48.0,
      "contribution": 48.0
    }
  ]
}
```

## 评分说明
- 未知 issue 类型的默认基础分：`5`
- 通过 `limits.max_per_target_score` 启用多目标场景下的单目标封顶，避免同一域名/仓库重复叠加过高
- 当仅有一个唯一 target 时，使用 `limits.single_target_max_per_target_score`（默认 `100`）
- 最终分通过 `limits.max_score` 封顶（默认 `100`）
- bonus 在 issue 分数汇总后叠加

## 集成顺序
1. `hallucination_detection.check_domain_hallucination(...)`
2. `scoring.calculate_score(...)`
3. 策略层消费 `level` 与 `decision`
