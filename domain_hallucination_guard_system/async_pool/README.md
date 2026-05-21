# async_pool 并发校验说明

`async_pool` 是并发校验层，负责把抽取结果转成可并发执行的网络校验任务，并返回统一结果。

## 目录职责

- `verification_pool.py`：总入口，负责编排 DNS -> HTTP -> GitHub 校验流程
- `task_scheduler.py`：线程池调度器，基于 `ThreadPoolExecutor + as_completed`
- `circuit_breaker.py`：断路器，提供 `CLOSED/OPEN/HALF_OPEN` 三态保护
- `__init__.py`：对外暴露统一接口

## 对外接口

推荐同步入口：

```python
from async_pool import verify_extracted_items
```

兼容异步入口：

```python
from async_pool import verify_all_async
```

## 处理流程

1. 接收 `extracted_items`（含 `urls/domains/github_repos`）
2. DNS 并发校验并更新缓存
3. 仅对 DNS 可解析目标执行 HTTP 校验
4. 并发执行 GitHub 仓库校验
5. 汇总返回 `dns/http/github/summary/circuits/cache`

## 主要配置

- `workers`：最大线程数
- `dns_timeout` / `http_timeout` / `github_timeout`：各类校验超时
- `retry_times`：失败重试次数
- `refresh`：是否忽略缓存强制重查
- `cache_path`：缓存文件路径

## 边界

`async_pool` 只做并发调度与结果归一化，不做：

- URL 抽取（`extraction`）
- 幻觉判定（`hallucination_detection`）
- 风险评分（`scoring`）
- 放行/拦截决策（`control`）

