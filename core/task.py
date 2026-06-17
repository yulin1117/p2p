# core/task.py
from typing import List

class TaskID:
    """
    表示搜尋樹中的某個特定子樹。
    例如字串 "0:5|1:12" 代表第 0 個空格填 5 且第 1 個空格填 12 的平行宇宙。
    """
    def __init__(self, prefix_str: str):
        self.prefix_str = prefix_str

    def split_task(self) -> List['TaskID']:
        """將一個大任務子樹，切分成數個更小的子樹任務"""
        pass