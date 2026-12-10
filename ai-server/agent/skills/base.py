from abc import ABC, abstractmethod


class BaseSkill(ABC):
    name: str = ""
    description: str = ""

    @abstractmethod
    def run(self, query: str, context: dict) -> str:
        pass


class SkillRegistry:
    def __init__(self):
        self._skills: dict[str, BaseSkill] = {}

    def register(self, skill: BaseSkill):
        self._skills[skill.name] = skill

    def get(self, name: str) -> BaseSkill | None:
        return self._skills.get(name)

    def describe_all(self) -> str:
        lines = []
        for skill in self._skills.values():
            lines.append(f"- {skill.name}: {skill.description}")
        return "\n".join(lines)

    def names(self):
        return list(self._skills.keys())
