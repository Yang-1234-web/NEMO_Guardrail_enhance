"""Thread pool scheduler for verification tasks."""

from __future__ import annotations

import random
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Callable, Dict, Iterable, List, Optional

from .circuit_breaker import CircuitBreaker


ResultDict = Dict[str, Any]


class ThreadTaskScheduler:
    """Generic ThreadPoolExecutor scheduler with retries and structured results."""

    def __init__(
        self,
        max_workers: int = 32,
        retry_times: int = 0,
        retry_backoff_seconds: float = 0.2,
        retry_backoff_multiplier: float = 2.0,
        retry_jitter_seconds: float = 0.05,
    ) -> None:
        self.max_workers = max(1, max_workers)
        self.retry_times = max(0, retry_times)
        self.retry_backoff_seconds = max(0.0, retry_backoff_seconds)
        self.retry_backoff_multiplier = max(1.0, retry_backoff_multiplier)
        self.retry_jitter_seconds = max(0.0, retry_jitter_seconds)

    def run_many(
        self,
        task_type: str,
        targets: Iterable[Any],
        worker_func: Callable[..., Dict[str, Any]],
        *,
        timeout: float,
        circuit_breaker: Optional[CircuitBreaker] = None,
        dedupe_key: Optional[Callable[[Any], str]] = None,
        failure_predicate: Optional[Callable[[Dict[str, Any]], bool]] = None,
        **worker_kwargs: Any,
    ) -> List[ResultDict]:
        unique_targets = self._dedupe_targets(targets, dedupe_key)
        if not unique_targets:
            return []

        results: List[ResultDict] = []
        max_workers = min(self.max_workers, len(unique_targets))

        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_target = {
                executor.submit(
                    self._execute_single,
                    task_type,
                    target,
                    worker_func,
                    timeout,
                    circuit_breaker,
                    failure_predicate,
                    worker_kwargs,
                ): target
                for target in unique_targets
            }

            for future in as_completed(future_to_target):
                results.append(future.result())

        return results

    def _execute_single(
        self,
        task_type: str,
        target: Any,
        worker_func: Callable[..., Dict[str, Any]],
        timeout: float,
        circuit_breaker: Optional[CircuitBreaker],
        failure_predicate: Optional[Callable[[Dict[str, Any]], bool]],
        worker_kwargs: Dict[str, Any],
    ) -> ResultDict:
        if circuit_breaker is not None and not circuit_breaker.allow_request():
            return {
                "task_type": task_type,
                "target": target,
                "ok": False,
                "degraded": True,
                "status": "skipped_by_circuit_breaker",
                "attempt": 0,
                "result": None,
                "error": None,
                "circuit": circuit_breaker.snapshot(),
            }

        last_error: str | None = None
        last_result: Dict[str, Any] | None = None

        for attempt in range(self.retry_times + 1):
            try:
                current = worker_func(target, timeout=timeout, **worker_kwargs)
                if not isinstance(current, dict):
                    current = {"value": current}
                last_result = current

                should_fail = self._is_failure_result(current, failure_predicate)
                if not should_fail:
                    if circuit_breaker is not None:
                        circuit_breaker.record_success()
                    return {
                        "task_type": task_type,
                        "target": target,
                        "ok": True,
                        "degraded": False,
                        "status": "success",
                        "attempt": attempt + 1,
                        "result": current,
                        "error": None,
                    }

                last_error = str(current.get("error") or current.get("status") or "worker_reported_failure")

            except Exception as exc:  # pragma: no cover - safety net
                last_error = f"{type(exc).__name__}: {exc}"
                last_result = None

            if attempt < self.retry_times:
                self._sleep_for_retry(attempt)

        if circuit_breaker is not None:
            circuit_breaker.record_failure()

        return {
            "task_type": task_type,
            "target": target,
            "ok": False,
            "degraded": False,
            "status": "failed",
            "attempt": self.retry_times + 1,
            "result": last_result,
            "error": last_error,
        }

    def _sleep_for_retry(self, attempt: int) -> None:
        base = self.retry_backoff_seconds * (self.retry_backoff_multiplier**attempt)
        jitter = random.uniform(0.0, self.retry_jitter_seconds)
        time.sleep(base + jitter)

    def _is_failure_result(
        self,
        payload: Dict[str, Any],
        failure_predicate: Optional[Callable[[Dict[str, Any]], bool]],
    ) -> bool:
        if failure_predicate is not None:
            return bool(failure_predicate(payload))

        if payload.get("ok") is False:
            return True
        if payload.get("error"):
            return True
        return False

    def _dedupe_targets(self, targets: Iterable[Any], dedupe_key: Optional[Callable[[Any], str]]) -> List[Any]:
        if dedupe_key is None:
            dedupe_key = lambda item: str(item)

        seen: set[str] = set()
        unique: List[Any] = []

        for item in targets:
            key = dedupe_key(item)
            if key in seen:
                continue
            seen.add(key)
            unique.append(item)

        return unique
