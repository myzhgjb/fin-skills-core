"""Skill 定义与注册中心：六大赛道的技能目录。

每个 Skill 包含 name / track / description / keywords / schema / handler：
- schema  描述入参类型、必填性、默认值与范围，供流水线统一校验
- handler 是真正的业务逻辑，签名 (params, data_layer) -> dict
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from .data_layer import UnifiedDataLayer

Handler = Callable[[dict[str, Any], UnifiedDataLayer], dict[str, Any]]


@dataclass
class Skill:
    """一个可被路由和执行的金融技能。"""

    name: str
    track: str
    description: str
    keywords: list[str]
    schema: dict[str, dict[str, Any]]
    handler: Handler
    tags: list[str] = field(default_factory=list)

    def describe(self) -> str:
        args = ", ".join(
            f"{k}{'*' if v.get('required') else ''}" for k, v in self.schema.items()
        )
        return f"{self.name}[{self.track}] ({args}) - {self.description}"


class SkillRegistry:
    """Skill 注册中心：按名称与赛道索引，拒绝重复注册。"""

    def __init__(self) -> None:
        self._skills: dict[str, Skill] = {}

    def register(self, skill: Skill) -> None:
        if skill.name in self._skills:
            raise ValueError(f"Skill 重复注册: {skill.name}")
        self._skills[skill.name] = skill

    def get(self, name: str) -> Skill:
        try:
            return self._skills[name]
        except KeyError as exc:
            raise KeyError(f"未注册的 Skill: {name}") from exc

    def unregister(self, name: str) -> None:
        self.get(name)
        del self._skills[name]

    def list_skills(self, track: str | None = None) -> list[Skill]:
        skills = list(self._skills.values())
        if track:
            skills = [s for s in skills if s.track == track]
        return skills

    def tracks(self) -> dict[str, list[str]]:
        result: dict[str, list[str]] = {}
        for skill in self._skills.values():
            result.setdefault(skill.track, []).append(skill.name)
        return result

    def __len__(self) -> int:
        return len(self._skills)
