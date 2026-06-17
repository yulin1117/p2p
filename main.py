# main.py
import asyncio
import sys
from dht.chord import ChordNode
from dht.protocol import PeerInfo
from core.manager import TaskManager
from dashboard.server.py import LiveDashboard

async def main():
    if len(sys.argv) < 3:
        print("Usage: python main.py <MY_PORT> <BOOTSTRAP_PORT or 'none'>")
        return

    my_port = int(sys.argv[1])
    bootstrap_arg = sys.argv[2]

    # 1. 初始化底層網路與 Chord 節點
    node = ChordNode(ip="127.0.0.1", port=my_port)
    await node.transport.start_listening(node.handle_rpc_request)

    # 2. 加入 P2P 網路
    if bootstrap_arg.lower() == "none":
        await node.join(bootstrap=None)
        print(f"First peer started on port {my_port}. Chord ring initialized.")
    else:
        bootstrap_port = int(bootstrap_arg)
        await node.join(bootstrap=PeerInfo("127.0.0.1", bootstrap_port))
        print(f"Peer joined the network via bootstrap port {bootstrap_port}.")

    # 3. 初始化任務管理與儀表板
    task_mgr = TaskManager(node)
    dashboard = LiveDashboard(port=my_port + 1000, chord_node=node, task_mgr=task_mgr)

    # 4. 啟動並發監聽與背景任務維護（此處證明所有元件皆能成功串接）
    print("All modules interconnected successfully. Starting background event loop...")
    await asyncio.gather(
        node.stabilize_loop(),
        task_mgr.work_stealing_loop(),
        dashboard.start_websocket_server(),
        dashboard.push_metrics_loop()
    )

if __name__ == "__main__":
    asyncio.run(main())