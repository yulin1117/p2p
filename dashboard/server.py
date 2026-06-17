# dashboard/server.py
from dht.chord import ChordNode
from core.manager import TaskManager

class LiveDashboard:
    def __init__(self, port: int, chord_node: ChordNode, task_mgr: TaskManager):
        self.port = port
        self.node = chord_node
        self.task_mgr = task_mgr

    async def start_websocket_server(self) -> None:
        """啟動輕量級 WebSocket 伺服器，供前端瀏覽器連線"""
        pass

    async def push_metrics_loop(self) -> None:
        """定期收集當前節點狀態、算力、已剪枝數量、Successor 資訊，並推送到前端"""
        pass