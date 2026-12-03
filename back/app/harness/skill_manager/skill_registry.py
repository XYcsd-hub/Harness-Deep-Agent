"""技能注册表。"""

from __future__ import annotations

import threading

from app.harness.skill_manager.skill_schema import SkillSpec


class SkillRegistry:
    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._skills: dict[str, SkillSpec] = {}

    def register(self, skill: SkillSpec) -> None:
        with self._lock:
            self._skills[skill.name] = skill

    def register_many(self, skills: list[SkillSpec]) -> None:
        with self._lock:
            for skill in skills:
                self._skills[skill.name] = skill

    def get(self, name: str) -> SkillSpec | None:
        with self._lock:
            return self._skills.get(name)

    def list(self) -> list[SkillSpec]:
        with self._lock:
            return list(self._skills.values())

    def names(self) -> list[str]:
        with self._lock:
            return sorted(self._skills)

    def clear(self) -> None:
        with self._lock:
            self._skills.clear()


skill_registry = SkillRegistry()
