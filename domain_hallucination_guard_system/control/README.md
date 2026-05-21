# control 模块说明（决策与输出控制层）

## 1. 模块职责

`control/` 是 IRS 流水线的“最后一公里”，负责三件事：

1. 把风险等级映射为可执行决策；
2. 基于决策对回答进行再校准（轻/重处理）；
3. 组装统一输出结构，供 CLI/API/日志消费。

---

## 2. 文件与功能

### `decision_engine.py`

核心函数：`make_decision(level: str) -> Dict[str, str]`

将评分层输出的等级（如 `L0-L4`）映射成动作：

- `L0 -> pass`
- `L1 -> pass_with_warning`
- `L2 -> recalibrate_light`
- `L3 -> recalibrate_strict`
- `L4 -> block_and_recalibrate`

同时兼容历史等级键（`low/medium/high/critical`）。

返回格式：

```json
{
  "action": "recalibrate_strict",
  "reason": "High risk found; apply strict recalibration."
}
```

---

### `recalibration_controller.py`

核心函数：`apply_recalibration(raw_answer, decision, detection_result) -> Dict[str, Any]`

处理逻辑：

1. 从 `detection_result["issues"]` 中提取 `target_type == "url"` 的风险链接；
2. 根据 `decision.action` 执行动作：
   - `pass` / `pass_with_warning`：不改写回答；
   - `recalibrate*`：将命中的 URL 替换为 `[link removed pending verification]`；
   - `block*`：返回阻断消息，不放行原回答。

返回格式：

```json
{
  "mode": "link_sanitization",
  "final_answer": "...",
  "removed_urls": ["https://..."],
  "note": "Potentially risky links were removed and answer was recalibrated."
}
```

---

### `retry_controller.py`

兼容层（shim），用于兼容旧调用路径：

- 直接复用 `recalibration_controller.apply_recalibration`

这样旧代码即使仍引用 `retry_controller`，也能走新再校准逻辑。

---

### `output_builder.py`

核心函数：`build_output(...) -> Dict[str, Any]`

统一组装最终输出，关键字段包括：

- `raw_answer`
- `final_answer`
- `extracted.urls`
- `detection_result`
- `semantic_result`
- `risk.score / risk.level`
- `decision`
- `recalibration`

---

## 3. 调用顺序（在 app.py 中）

典型调用链：

1. `score_calculator` 产出 `score/level`
2. `make_decision(level)`
3. `apply_recalibration(raw_answer, decision, detection_result)`
4. `build_output(...)`

即：先判级，再决策，再处理回答，最后统一输出。

---

## 4. 设计要点

1. 决策和再校准解耦：便于替换决策策略或重写再校准动作。
2. 兼容旧接口：通过 `retry_controller.py` 降低历史代码迁移成本。
3. 输出结构稳定：便于评测脚本、日志系统和前端展示复用。
