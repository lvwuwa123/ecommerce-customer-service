"""Agent 基类（ReAct 骨架）。"""
import json
from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from app.agents.tools.base import BaseTool
from app.utils.logger import logger


class BaseAgent(ABC):
    def __init__(self, session_id: str, user_id: Optional[int] = None):
        self.session_id = session_id
        self.user_id = user_id
        self.tools: Dict[str, BaseTool] = {}
        self.conversation_history: List[Dict[str, str]] = []

    def register_tool(self, tool: BaseTool) -> None:
        self.tools[tool.name] = tool

    async def run_tool(self, name: str, params: Dict[str, Any]) -> Dict[str, Any]:
        tool = self.tools.get(name)
        if not tool:
            return {"success": False, "response": f"未知工具: {name}", "data": {}}
        logger.info(f"调用工具: {name}, 参数: {params}")
        try:
            return await tool.execute(params)
        except Exception as exc:  # noqa: BLE001
            logger.error(f"工具 {name} 执行失败: {exc}")
            return {"success": False, "response": f"工具执行失败: {exc}", "data": {}}

    def tool_definitions(self) -> List[Dict[str, Any]]:
        return [tool.to_definition() for tool in self.tools.values()]

    @abstractmethod
    async def chat(self, user_message: str) -> Dict[str, Any]:
        raise NotImplementedError

    def add_history(self, role: str, content: str) -> None:
        self.conversation_history.append({"role": role, "content": content})
        # 只保留最近 20 轮
        if len(self.conversation_history) > 40:
            self.conversation_history = self.conversation_history[-40:]
