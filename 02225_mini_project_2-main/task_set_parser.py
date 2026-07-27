from dataclasses import dataclass, field
from typing import Optional

@dataclass
class Task:
    task_id: str
    wcet: float
    period: float
    deadline: float
    pcp: int
    priority: Optional[int] = field(default=None)
