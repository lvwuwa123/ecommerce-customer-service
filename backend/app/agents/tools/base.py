"""Agent 工具基类。"""
from abc import ABC, abstractmethod
from typing import Any, Dict


class BaseTool(ABC):
    name: str = "base_tool"
    description: str = ""

    @abstractmethod
    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """执行工具，返回 {"success": bool, "response": str, "data": {...}}"""
        raise NotImplementedError

    def to_definition(self) -> Dict[str, Any]:
        """转成 OpenAI Function Calling 格式。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters_schema(),
            },
        }

    def parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {"user_message": {"type": "string", "description": "用户消息"}},
            "required": ["user_message"],
        }

    @staticmethod
    def ok(response: str, **data: Any) -> Dict[str, Any]:
        return {"success": True, "response": response, "data": data}

    @staticmethod
    def fail(response: str) -> Dict[str, Any]:
        return {"success": False, "response": response, "data": {}}
