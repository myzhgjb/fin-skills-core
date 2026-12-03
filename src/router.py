"""任务路由器：自然语言提问 -> 最合适的 Skill + 赛道。

借鉴 FinClaw 的意图分发思想，用「关键词命中 + 赛道提示 + 名称提示」的
轻量打分策略，零依赖、结果稳定可解释（返回命中关键词与置信度）。
"""

from __future__ import annotations

from dataclasses import dataclass

from .registry import Skill, SkillRegistry

# 赛道提示词：题目里出现这些词，给该赛道的 skill 额外加分
TRACK_HINTS: dict[str, tuple[str, ...]] = {
    "银行": ("银行", "存款", "信贷", "贷款"),
    "证券": ("证券", "股票", "券商", "个股"),
    "保险": ("保险", "保单", "理赔", "投保"),
    "基金": ("基金", "净值", "定投", "基民"),
    "期货": ("期货", "保证金", "合约", "基差"),
    "信托": ("信托", "受益", "兑付"),
}


@dataclass
class RouteMatch:
    """一次路由的结果，skill 为最佳匹配，score 越高越可信。"""

    skill: Skill
    score: float
    matched: list[str]
    confidence: float


class TaskRouter:
    """把用户提问打分匹配到注册的 Skill。"""

    def __init__(self, registry: SkillRegistry) -> None:
        self.registry = registry

    def score(self, skill: Skill, text: str) -> tuple[float, list[str]]:
        """计算单个 skill 的匹配分与命中关键词（长词权重更高）。"""
        score = 0.0
        matched: list[str] = []
        for kw in skill.keywords:
            if kw and kw in text:
                score += 4.0 if len(kw) >= 4 else 3.0
                matched.append(kw)
        if skill.name in text:
            score += 4.0
            matched.append(skill.name)
        if skill.track in text or any(h in text for h in TRACK_HINTS.get(skill.track, ())):
            score += 2.0
        return score, matched

    def rank(self, text: str) -> list[RouteMatch]:
        """返回按分数降序排列的候选，便于调试与解释。"""
        results: list[RouteMatch] = []
        for skill in self.registry.list_skills():
            score, matched = self.score(skill, text)
            if score > 0:
                results.append(
                    RouteMatch(
                        skill=skill,
                        score=score,
                        matched=matched,
                        confidence=round(min(score / 16.0, 1.0), 2),
                    )
                )
        results.sort(key=lambda m: m.score, reverse=True)
        return results

    def route(self, text: str) -> RouteMatch:
        """返回最佳匹配；无任何命中时抛出 LookupError。"""
        ranked = self.rank(text)
        if not ranked:
            raise LookupError(f"没有匹配到任何 Skill: {text}")
        return ranked[0]
