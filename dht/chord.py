import asyncio
import logging
from typing import List, Optional, Dict, Any
from config import hash_func, M_BITS
from dht.protocol import PeerInfo, P2PTransport

logger = logging.getLogger("Chord-DHT")

# 定義後繼者備援清單的大小
SUCCESSOR_LIST_SIZE = 3

def is_in_interval(val: int, start: int, end: int, include_end: bool = False) -> bool:
    """
    精確判定 val 是否落在 (start, end] 區間內（考慮環狀繞回）。
    """
    if start < end:
        if include_end:
            return start < val <= end
        return start < val < end
    elif start > end:
        if include_end:
            return val > start or val <= end
        return val > start or val < end
    else:
        return True


class ChordNode:
    """
    代表 Chord 環中的一個結構化節點。
    升級版：解決「幽靈前驅節點」造成的路由震盪 Bug。
    """
    def __init__(self, ip: str, port: int):
        self.transport = P2PTransport(ip, port)
        node_id = hash_func(f"{ip}:{port}")
        self.peer_info = PeerInfo(ip, port, node_id)
        
        self.predecessor: Optional[PeerInfo] = None
        self.successor: PeerInfo = self.peer_info
        
        # 實作工業級 Successor List 容錯
        self.successor_list: List[PeerInfo] = [self.peer_info] * SUCCESSOR_LIST_SIZE
        
        self.finger_table: List[PeerInfo] = [self.peer_info] * M_BITS
        self.local_kv: Dict[str, str] = {}  # 存放任務與剪枝狀態

    async def join(self, bootstrap: Optional[PeerInfo]) -> None:
        """
        加入既有的 Chord 環。
        """
        if bootstrap:
            logger.info(f"正在透過引導節點 {bootstrap} 加入網路...")
            successor_data = await self.transport.send_json_rpc(
                bootstrap, 
                "find_successor", 
                {"id": self.peer_info.node_id}
            )
            if successor_data:
                self.successor = PeerInfo.from_dict(successor_data)
                self.finger_table[0] = self.successor
                self.successor_list[0] = self.successor
                logger.info(f"成功加入 Chord 環！我的 Successor 是 {self.successor}")
            else:
                logger.error("無法自引導節點取得 Successor，自成一環。")
        else:
            logger.info("無引導節點，初始化為第一個節點（自成一環）。")

    async def find_successor(self, id: int) -> PeerInfo:
        """
        核心路由：尋找負責該 ID 的節點 (O(log N))
        """
        if is_in_interval(id, self.peer_info.node_id, self.successor.node_id, include_end=True):
            return self.successor
        
        n0 = await self.closest_preceding_node(id)
        if n0.node_id == self.peer_info.node_id:
            return self.successor
            
        res = await self.transport.send_json_rpc(n0, "find_successor", {"id": id})
        if res:
            return PeerInfo.from_dict(res)
        return self.successor

    async def closest_preceding_node(self, id: int) -> PeerInfo:
        """
        在本地 Finger Table 中尋找最接近目標 ID 且在 (my_id, id) 之間的已知節點
        """
        for i in range(M_BITS - 1, -1, -1):
            finger = self.finger_table[i]
            if finger and is_in_interval(finger.node_id, self.peer_info.node_id, id, include_end=False):
                return finger
        return self.peer_info
    async def put(self, key: str, value: str) -> bool:
        """
        將 Key-Value 透過 O(log N) 一致性雜湊路由，存入全網中負責負責該 Key 雜湊值的節點。
        可用於發布任務狀態、全網共享死路（Pruning）快取。
        """
        key_id = hash_func(key)
        # 尋找負責該 Key 雜湊值的節點
        target_peer = await self.find_successor(key_id)
        
        # 如果負責人是自己，直接寫入本地 K-V 記憶體
        if target_peer.node_id == self.peer_info.node_id:
            self.local_kv[key] = value
            logger.debug(f"本地儲存成功: {key} -> {value}")
            return True
        
        # 如果負責人是其他節點，發送 RPC 請求委託儲存
        res = await self.transport.send_json_rpc(
            target_peer, 
            "put", 
            {"key": key, "value": value}
        )
        return res if res is not None else False

    async def get(self, key: str) -> Optional[str]:
        """
        從負責該 Key 雜湊值的節點檢索對應的 Value 值。
        """
        key_id = hash_func(key)
        target_peer = await self.find_successor(key_id)
        
        # 如果負責人是自己，直接自本地讀取
        if target_peer.node_id == self.peer_info.node_id:
            return self.local_kv.get(key)
        
        # 如果負責人是其他節點，發送 RPC 請求查詢
        res = await self.transport.send_json_rpc(
            target_peer, 
            "get", 
            {"key": key}
        )
        return res
    async def stabilize_loop(self) -> None:
        """
        背景協程：定期執行穩定演算法，確保環狀拓撲的正確性與自癒能力。
        """
        while True:
            try:
                await asyncio.sleep(3.0)
                
                # ---- 【防禦機制 1：主動驗證 Predecessor 是否存活】 ----
                if self.predecessor:
                    pred_ping = await self.transport.send_json_rpc(self.predecessor, "ping", {}, timeout=1.0)
                    if pred_ping is None:
                        logger.warning(f"偵測到 Predecessor {self.predecessor} 已離線，主動清除其指向狀態。")
                        self.predecessor = None

                # ---- 【防禦機制 2：偵測 Successor 是否存活】 ----
                ping_res = await self.transport.send_json_rpc(self.successor, "ping", {}, timeout=1.0)
                
                if ping_res is None:
                    logger.warning(f"偵測到 Successor {self.successor} 已斷線！啟動多級自我修復機制...")
                    recovered = False
                    
                    # 遍歷後繼者清單，尋找第一個還活著的備用節點
                    for fallback in self.successor_list:
                        if fallback and fallback.node_id != self.peer_info.node_id and fallback.node_id != self.successor.node_id:
                            test_ping = await self.transport.send_json_rpc(fallback, "ping", {}, timeout=1.0)
                            if test_ping == "pong":
                                logger.info(f"成功透過 Successor List 跨越失效節點，接合至新後繼者: {fallback}")
                                self.successor = fallback
                                self.finger_table[0] = self.successor
                                recovered = True
                                break
                    
                    if not recovered:
                        # 如果連備份清單都全滅，嘗試從 Finger Table 找人
                        for fallback in self.finger_table:
                            if fallback and fallback.node_id != self.peer_info.node_id and fallback.node_id != self.successor.node_id:
                                test_ping = await self.transport.send_json_rpc(fallback, "ping", {}, timeout=1.0)
                                if test_ping == "pong":
                                    logger.info(f"從 Finger Table 尋找到替代後繼者: {fallback}")
                                    self.successor = fallback
                                    self.finger_table[0] = self.successor
                                    recovered = True
                                    break
                    
                    if not recovered:
                        logger.warning("全網無其他存活節點，安全降級自成一環。")
                        self.successor = self.peer_info
                        self.finger_table[0] = self.peer_info
                        self.successor_list = [self.peer_info] * SUCCESSOR_LIST_SIZE
                        self.predecessor = None
                    continue

                # 3. 如果 Successor 存活，執行穩定流程並更新鄰居關係
                x_data = await self.transport.send_json_rpc(self.successor, "get_predecessor", {})
                if x_data:
                    x = PeerInfo.from_dict(x_data)
                    # 判定新候選者 x 是否比目前的 successor 更近
                    if is_in_interval(x.node_id, self.peer_info.node_id, self.successor.node_id, include_end=False):
                        
                        # ---- 【防禦機制 3：關鍵修正！更新繼承者前，必須先 Ping 驗證其活體狀態】 ----
                        candidate_ping = await self.transport.send_json_rpc(x, "ping", {}, timeout=1.0)
                        if candidate_ping == "pong":
                            self.successor = x
                            self.finger_table[0] = self.successor
                            logger.info(f"發現更近且活著的後繼節點，更新 Successor 為: {self.successor}")
                        else:
                            logger.warning(f"雖然發現更近的後繼節點 {x}，但經 Ping 測試已無回應，不予採用。")

                # 通知 successor 我的存在
                await self.transport.send_json_rpc(
                    self.successor, 
                    "notify", 
                    {"peer": self.peer_info.to_dict()}
                )
                
                # 4. 獲取 Successor 的後繼者清單來更新本地的備份清單
                succ_list_data = await self.transport.send_json_rpc(self.successor, "get_successor_list", {})
                if succ_list_data:
                    retrieved_list = [PeerInfo.from_dict(d) for d in succ_list_data if d]
                    new_list = [self.successor]
                    for p in retrieved_list:
                        if len(new_list) >= SUCCESSOR_LIST_SIZE:
                            break
                        if p.node_id != self.peer_info.node_id and p.node_id != self.successor.node_id:
                            new_list.append(p)
                    while len(new_list) < SUCCESSOR_LIST_SIZE:
                        new_list.append(self.peer_info)
                    self.successor_list = new_list
                
                # 定期刷新路由表
                await self._fix_fingers()

            except Exception as e:
                logger.error(f"Stabilize 背景執行發生未知異常: {e}", exc_info=True)

    async def _fix_fingers(self) -> None:
        """定期更新 Finger Table 中的一個隨機指針"""
        import random
        i = random.randint(1, M_BITS - 1)
        start_id = (self.peer_info.node_id + (2 ** i)) % (2 ** M_BITS)
        self.finger_table[i] = await self.find_successor(start_id)

    async def notify(self, potential_predecessor: PeerInfo) -> None:
        """
        評估該節點是否適合當作自己的 predecessor
        """
        if (self.predecessor is None or 
            is_in_interval(potential_predecessor.node_id, self.predecessor.node_id, self.peer_info.node_id, include_end=False)):
            self.predecessor = potential_predecessor
            logger.info(f"更新 Predecessor 為: {self.predecessor}")

    async def handle_rpc_request(self, method: str, params: Dict[str, Any]) -> Any:
        """
        RPC 請求分流處理
        """
        if method == "find_successor":
            succ = await self.find_successor(params["id"])
            return succ.to_dict()
        elif method == "get_predecessor":
            return self.predecessor.to_dict() if self.predecessor else None
        elif method == "get_successor_list":
            return [p.to_dict() for p in self.successor_list if p]
        elif method == "notify":
            peer = PeerInfo.from_dict(params["peer"])
            await self.notify(peer)
            return "OK"
        elif method == "put":
            self.local_kv[params["key"]] = params["value"]
            return True
        elif method == "get":
            return self.local_kv.get(params["key"])
        elif method == "ping":
            return "pong"
        else:
            logger.error(f"未知的 RPC 方法: {method}")
            return None



    