import asyncio
import sys
from dht.chord import ChordNode
from dht.protocol import PeerInfo

async def test_run():
    if len(sys.argv) < 3:
        print("請輸入: python test_network.py <PORT> <BOOTSTRAP_PORT or 'none'>")
        return

    my_port = int(sys.argv[1])
    bootstrap_arg = sys.argv[2]

    # 1. 建立並啟動本地傳輸監聽
    node = ChordNode(ip="127.0.0.1", port=my_port)
    await node.transport.start_listening(node.handle_rpc_request)

    # 2. 加入網路
    if bootstrap_arg.lower() == "none":
        await node.join(bootstrap=None)
    else:
        bootstrap_port = int(bootstrap_arg)
        await node.join(bootstrap=PeerInfo("127.0.0.1", bootstrap_port))

    # 3. 啟動背景路由穩定維護與監控
    print(f"節點 ID: {node.peer_info.node_id} 已啟動，開始背景環檢查...")
    
    # 定期印出自己的鄰居狀態，驗證環是否接起來了
    async def print_status():
        while True:
            await asyncio.sleep(5)
            print(f"[{my_port}] 前驅(Pre): {node.predecessor} | 後繼(Succ): {node.successor}")

    await asyncio.gather(
        node.stabilize_loop(),
        print_status()
    )

if __name__ == "__main__":
    asyncio.run(test_run())