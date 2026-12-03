"""CLI 演示：注册 -> 路由 -> 校验 -> 执行 -> 审计，一条命令跑通全流程。

用法：
  python -m src.cli demo    # 完整演示（默认）
  python -m src.cli list    # 打印六大赛道 Skill 目录
"""

from __future__ import annotations

import sys
from pathlib import Path

from .audit import AuditLog
from .data_layer import UnifiedDataLayer
from .pipeline import ExecutionPipeline
from .registry import SkillRegistry
from .router import TaskRouter
from .skills import build_default_registry, build_demo_data_layer

AUDIT_PATH = Path(__file__).resolve().parent.parent / "logs" / "audit.jsonl"


def build_stack(path: str | Path | None = None) -> tuple[SkillRegistry, UnifiedDataLayer, ExecutionPipeline, AuditLog]:
    """组装数据层 -> 注册中心 -> 路由器/流水线所需的完整依赖。"""
    dl = build_demo_data_layer()
    reg = build_default_registry(dl)
    audit = AuditLog(path)
    pipeline = ExecutionPipeline(reg, dl, audit)
    return reg, dl, pipeline, audit


def demo() -> None:
    print("=" * 64)
    print("fin-skills-core 金融 Skills 框架演示")
    print("=" * 64)

    reg, dl, pipeline, audit = build_stack(AUDIT_PATH)
    router = TaskRouter(reg)

    # 1) 注册六大赛道 Skills
    print("\n[1] 注册六大赛道 Skills")
    for track, names in reg.tracks().items():
        print(f"  {track:<4} {len(names)} 个: {', '.join(names)}")
    print(f"  合计 {len(reg)} 个 Skill；数据源: {', '.join(dl.list_sources())}")

    # 2) 自然语言任务路由
    question = "帮我做基金净值归因"
    print("\n[2] 自然语言任务路由")
    print(f"  用户提问: {question}")
    match = router.route(question)
    print(f"  命中 Skill: {match.skill.name} ({match.skill.track})")
    print(f"  命中关键词: {match.matched}")
    print(f"  置信度: {match.confidence}")
    runners_up = router.rank(question)[1:3]
    print("  次优候选: " + ", ".join(f"{m.skill.name}({m.score})" for m in runners_up))

    # 3) 流水线执行
    print("\n[3] 流水线执行：参数校验 -> Skill 执行 -> 结果格式化")
    result = pipeline.execute(
        match.skill.name,
        {"symbol": "FUND001", "period": "近1年"},
        caller="cli-demo",
    )
    print(f"  校验后参数: {result.params}")
    print(f"  执行状态: {'ok' if result.ok else 'error'}  耗时: {result.elapsed_ms:.3f}ms")
    for key in ("fund_return", "benchmark_return", "active_return",
                "allocation_effect", "selection_effect", "interaction_effect"):
        print(f"    {key:<20} {result.output['data'][key]:+.2%}")

    # 4) 其他赛道快速验证
    print("\n[4] 其他赛道 Skill 快速验证")
    checks = [
        ("bank_deposit_rate", {"symbol": "BANK001"}),
        ("stock_valuation", {"symbol": "000001.SZ"}),
        ("insurance_premium", {"age": 35, "coverage": 500000}),
        ("futures_margin", {"symbol": "IF2506", "contracts": 2}),
        ("trust_yield", {"symbol": "TRUST001", "principal": 1000000, "years": 2}),
    ]
    for name, params in checks:
        r = pipeline.execute(name, params, caller="cli-demo")
        print(f"  [{r.track}] {r.output['summary']}")

    # 5) 审计日志
    print("\n[5] 审计日志")
    summary = audit.summary()
    print(f"  共 {summary['total']} 条调用，成功 {summary['success']}，失败 {summary['failed']}")
    print(f"  平均耗时 {summary['avg_elapsed_ms']}ms；按赛道: {summary['by_track']}")
    for entry in audit.recent(3):
        print(f"  - {entry.caller} -> {entry.skill} 参数={entry.params} "
              f"耗时={entry.elapsed_ms:.3f}ms ok={entry.ok}")
    print(f"\n审计日志已写入: {AUDIT_PATH}")


def main() -> None:
    # 保证 Windows 下重定向到文件时中文不乱码
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if cmd == "demo":
        demo()
    elif cmd == "list":
        reg, _, _, _ = build_stack()
        for skill in reg.list_skills():
            print(skill.describe())
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
