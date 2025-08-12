from collections import deque
from typing import Deque, Dict, List, Tuple


class ConversationMemory:
    """간단한 최근 N개 발화 메모리."""

    def __init__(self, max_messages: int = 5) -> None:
        self.max_messages = max_messages
        self._messages: Deque[Tuple[str, str]] = deque(maxlen=max_messages)

    def add(self, role: str, content: str) -> None:
        self._messages.append((role, content))

    def as_text(self) -> str:
        lines: List[str] = []
        for role, content in self._messages:
            prefix = "User" if role.lower() == "user" else "Agent"
            lines.append(f"{prefix}: {content}")
        return "\n".join(lines)

    def to_list(self) -> List[Dict[str, str]]:
        return [{"role": r, "content": c} for r, c in self._messages]


