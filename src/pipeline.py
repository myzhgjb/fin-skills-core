"""执行流水线：参数校验 -> 执行 Skill -> 结果格式化 -> 写审计日志。

这是框架的"运行时"：所有 Skill 共享同一套校验与日志规范，
业务 handler 只需要关注自己的计算逻辑。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

from .audit import AuditEntry, AuditLog
from .data_layer import UnifiedDataLayer
from .registry import Skill, SkillRegistry


@dataclass
class ExecResult:
    """一次流水线执行的最终结果。"""

    skill: str
    track: str
    caller: str
    ok: bool
    params: dict[str, Any]
    output: dict[str, Any] = field(default_factory=dict)
    error: str = ""
    elapsed_ms: float = 0.0


class ExecutionPipeline:
    """串联校验、执行、格式化与审计的执行器。"""

    def __init__(
        self,
        registry: SkillRegistry,
        data_layer: UnifiedDataLayer,
        audit: AuditLog | None = None,
    ) -> None:
        self.registry = registry
        self.data_layer = data_layer
        self.audit = audit or AuditLog()

    @staticmethod
    def validate(params: dict[str, Any], schema: dict[str, dict[str, Any]]) -> dict[str, Any]:
        """按 schema 校验并补齐默认值；类型/范围/枚举错误抛 ValueError。"""
        clean: dict[str, Any] = {}
        for name, rule in schema.items():
            if name in params and params[name] is not None:
                value = params[name]
            elif rule.get("required"):
                raise ValueError(f"缺少必填参数: {name}（{rule.get('help', '')}）")
            elif "default" in rule:
                value = rule["default"]
            else:
                continue

            expected = rule.get("type", "str")
            ok = {
                "str": lambda v: isinstance(v, str),
                "int": lambda v: isinstance(v, int) and not isinstance(v, bool),
                "float": lambda v: isinstance(v, (int, float)) and not isinstance(v, bool),
                "bool": lambda v: isinstance(v, bool),
                "list": lambda v: isinstance(v, list),
            }[expected](value)
            if not ok:
                raise ValueError(f"参数 {name} 类型错误: 期望 {expected}，实际 {type(value).__name__}")
            if expected in {"int", "float"}:
                if "min" in rule and value < rule["min"]:
                    raise ValueError(f"参数 {name} 不能小于 {rule['min']}")
                if "max" in rule and value > rule["max"]:
                    raise ValueError(f"参数 {name} 不能大于 {rule['max']}")
                if expected == "int":
                    value = int(value)
                else:
                    value = float(value)
            if "choices" in rule and value not in rule["choices"]:
                raise ValueError(f"参数 {name} 取值必须是 {rule['choices']} 之一")
            clean[name] = value
        return clean

    @staticmethod
    def format_result(skill: Skill, raw: dict[str, Any], elapsed_ms: float) -> dict[str, Any]:
        """把 handler 的原始输出包装成统一响应结构。"""
        return {
            "status": "ok",
            "skill": skill.name,
            "track": skill.track,
            "summary": raw.get("summary", skill.description),
            "data": {k: v for k, v in raw.items() if k != "summary"},
            "elapsed_ms": round(elapsed_ms, 3),
        }

    def execute(
        self, skill_name: str, params: dict[str, Any] | None = None, caller: str = "cli"
    ) -> ExecResult:
        """执行一个 Skill；handler 内部异常被捕获为 ok=False 结果并记入审计。"""
        skill = self.registry.get(skill_name)
        params = params or {}
        clean = self.validate(params, skill.schema)  # 校验失败直接抛 ValueError
        start = time.perf_counter()
        try:
            raw = skill.handler(clean, self.data_layer)
            output = self.format_result(skill, raw, (time.perf_counter() - start) * 1000)
            ok, error, summary = True, "", output["summary"]
        except Exception as exc:  # 数据缺失/业务异常 -> 结构化返回，便于审计
            elapsed = (time.perf_counter() - start) * 1000
            ok, error, summary = False, str(exc), f"执行失败: {exc}"
            output = {
                "status": "error",
                "skill": skill.name,
                "track": skill.track,
                "summary": summary,
                "data": {},
                "elapsed_ms": round(elapsed, 3),
            }
        elapsed_ms = output["elapsed_ms"]
        result = ExecResult(
            skill=skill.name,
            track=skill.track,
            caller=caller,
            ok=ok,
            params=clean,
            output=output,
            error=error,
            elapsed_ms=elapsed_ms,
        )
        self.audit.log(
            AuditEntry(
                caller=caller,
                skill=skill.name,
                track=skill.track,
                params=clean,
                elapsed_ms=elapsed_ms,
                ok=ok,
                result=str(summary)[:120],
                error=error,
            )
        )
        return result
