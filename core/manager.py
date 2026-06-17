# core/manager.py
from collections import deque
from dht.chord import ChordNode
from core.task import TaskID
from solver.board import SudokuBoard

class TaskManager:
    def __init__(self, chord_node: ChordNode):
        self.node = chord_node
        self.local_queue = deque()  # 本地待處理任務佇列
        self.system_status = "IDLE"  # IDLE, COMPUTING, STEALING, SOLVED

    async def work_stealing_loop(self) -> None:
        """背景協程：當本地佇列為空時，主動向 Chord 環上的鄰居發送 STEAL 請求"""
        pass

    async def handle_steal_request(self, requester_info: dict) -> dict:
        """當鄰居來偷任務時，將自己 local_queue 後端的任務切分一半分給對方"""
        pass

    async def publish_dead_end(self, task_id: TaskID) -> None:
        """當證實某子樹為死路時，調用 DHT.put 共享此狀態 (Cooperative Pruning)"""
        pass

    async def broadcast_solution_gossip(self, final_solution: SudokuBoard) -> None:
        """解出數獨時，利用 Gossip 協議（流言廣播）在 $O(\log N)$ 時間內通知全網停手"""
        pass