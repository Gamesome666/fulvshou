from agent.skills.base import SkillRegistry
from agent.skills.device_skill import DeviceStatusSkill
from agent.skills.health_skill import HealthKnowledgeSkill
from agent.skills.memory_skill import RecallMemorySkill, SaveMemorySkill
from agent.skills.weather_skill import WeatherSkill
from agent.skills.web_search_skill import WebSearchSkill

registry = SkillRegistry()
registry.register(HealthKnowledgeSkill())
registry.register(DeviceStatusSkill())
registry.register(SaveMemorySkill())
registry.register(RecallMemorySkill())
registry.register(WeatherSkill())
registry.register(WebSearchSkill())

SKILL_DESCRIPTIONS = registry.describe_all()
