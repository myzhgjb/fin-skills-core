"""统一金融数据层：屏蔽不同数据源的字段差异。

真实机构里，同一个「基金净值」在 Wind 叫 nav，在东方财富叫「单位净值」，
在内部库可能叫 unit_nav。本模块用 dict 模拟多个数据源，向上提供统一的
fetch / query 接口，让业务 Skill 完全不感知数据来自哪里。

借鉴 FinClaw「垂直行业 Skills 抽象层」思想：把数据接入收敛到一层，
Skills 只关心业务逻辑，换数据源不需要改 Skill。
"""

from __future__ import annotations

from typing import Any


# 规范字段名 -> 各数据源中可能出现的字段名（按优先级排列）
FIELD_ALIASES: dict[str, tuple[str, ...]] = {
    "nav": ("nav", "单位净值", "unit_nav"),
    "nav_series": ("nav_series", "净值序列", "fund_nav_series"),
    "benchmark_series": ("benchmark_series", "基准序列", "bench_series"),
    "fund_weights": ("fund_weights", "基金权重"),
    "bench_weights": ("bench_weights", "基准权重"),
    "sector_returns": ("sector_returns", "行业收益率"),
    "pe_ratio": ("pe_ratio", "市盈率", "市盈率TTM", "PE"),
    "turnover": ("turnover", "换手率"),
    "deposit_rate_1y": ("deposit_rate_1y", "一年定存利率"),
    "credit_score": ("credit_score", "信用评分"),
    "debt_ratio": ("debt_ratio", "负债比"),
    "income": ("income", "年收入"),
    "premium_base": ("premium_base", "费率基准"),
    "claim_ratio": ("claim_ratio", "赔付率"),
    "price": ("price", "最新价", "结算价"),
    "spot": ("spot", "现货价"),
    "multiplier": ("multiplier", "合约乘数"),
    "margin_rate": ("margin_rate", "保证金率"),
    "expected_yield": ("expected_yield", "预期收益率"),
    "risk_grade": ("risk_grade", "风险等级"),
}


class UnifiedDataLayer:
    """统一数据抽象：多数据源注册 + 字段别名归一 + 赛道优先级路由。"""

    def __init__(self) -> None:
        self.sources: dict[str, dict[str, dict[str, Any]]] = {}
        self.priority: dict[str, list[str]] = {}

    def register_source(
        self,
        name: str,
        dataset: dict[str, dict[str, Any]],
        tracks: list[str] | None = None,
    ) -> None:
        """注册一个数据源；dataset 结构为 {标的代码: {字段: 值}}。"""
        if name in self.sources:
            raise ValueError(f"数据源重复注册: {name}")
        self.sources[name] = dataset
        for track in tracks or []:
            current = self.priority.setdefault(track, [])
            if name not in current:
                current.append(name)

    def set_priority(self, track: str, sources: list[str]) -> None:
        """设置某赛道的数据源优先级，靠前的优先命中。"""
        unknown = [s for s in sources if s not in self.sources]
        if unknown:
            raise KeyError(f"未注册的数据源: {unknown}")
        self.priority[track] = list(sources)

    def list_sources(self) -> list[str]:
        return list(self.sources)

    def _ordered_sources(self, track: str, source: str | None) -> list[str]:
        if source:
            if source not in self.sources:
                raise KeyError(f"未注册的数据源: {source}")
            return [source]
        # 先按赛道优先级，再补上其余数据源，保证「优先但可回退」
        ordered = list(self.priority.get(track, []))
        ordered += [s for s in self.sources if s not in ordered]
        return ordered

    def fetch(
        self, track: str, symbol: str, field: str, source: str | None = None
    ) -> tuple[Any, str]:
        """按赛道优先级取一个规范字段，返回 (值, 实际来源名)。"""
        aliases = FIELD_ALIASES.get(field, (field,))
        for src in self._ordered_sources(track, source):
            record = self.sources[src].get(symbol)
            if not record:
                continue
            for alias in aliases:
                if alias in record:
                    return record[alias], src
        raise KeyError(f"数据源中没有 {track}/{symbol}/{field}（别名: {aliases}）")

    def query(self, track: str, symbol: str) -> dict[str, Any]:
        """合并查询一个标的的全部字段；优先级高的数据源先写入（first-wins）。"""
        merged: dict[str, Any] = {}
        for src in reversed(self._ordered_sources(track, None)):
            merged.update(self.sources[src].get(symbol, {}))
        return merged

    def stats(self) -> dict:
        """数据源概览：各源标的数量与字段总数。"""
        return {
            src: {
                "symbols": len(dataset),
                "fields": sum(len(v) for v in dataset.values()),
            }
            for src, dataset in self.sources.items()
        }
