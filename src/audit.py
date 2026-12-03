"""调用审计日志：记录每次 Skill 调用的调用者、参数、耗时与结果。

金融场景强调可追溯，AuditLog 同时支持内存查询与 JSONL 落盘，
每条记录结构固定，便于事后复盘或对接日志系统。
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class AuditEntry:
    """一次 Skill 调用的审计条目。"""

    caller: str
    skill: str
    track: str
    params: dict[str, Any]
    elapsed_ms: float
    ok: bool
    result: str = ""
    error: str = ""
    ts: float = field(default_factory=time.time)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class AuditLog:
    """内存审计日志 + 可选 JSONL 持久化。"""

    def __init__(self, path: str | Path | None = None) -> None:
        self.entries: list[AuditEntry] = []
        self.path = Path(path) if path else None
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def log(self, entry: AuditEntry) -> None:
        self.entries.append(entry)
        if self.path:
            with self.path.open("a", encoding="utf-8") as f:
                f.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")

    def recent(self, n: int = 5) -> list[AuditEntry]:
        """返回最近 n 条（时间正序）。"""
        return self.entries[-n:]

    def summary(self) -> dict[str, Any]:
        """汇总：成功率、平均耗时、按赛道/技能分布。"""
        if not self.entries:
            return {"total": 0}
        ok = [e for e in self.entries if e.ok]
        by_track: dict[str, int] = {}
        by_skill: dict[str, int] = {}
        for e in self.entries:
            by_track[e.track] = by_track.get(e.track, 0) + 1
            by_skill[e.skill] = by_skill.get(e.skill, 0) + 1
        return {
            "total": len(self.entries),
            "success": len(ok),
            "failed": len(self.entries) - len(ok),
            "avg_elapsed_ms": round(sum(e.elapsed_ms for e in self.entries) / len(self.entries), 3),
            "by_track": by_track,
            "by_skill": by_skill,
        }
