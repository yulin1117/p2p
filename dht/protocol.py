import asyncio
import json
import logging
from typing import Dict, Any, Optional

# 設定基礎日誌，便於追蹤 P2P 網路動態
logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger("P2P-Transport")

class PeerInfo:
    """
    表示 P2P 網路中某個 Peer 的連線資訊與節點識別碼 (ID)
    """
    def __init__(self, ip: str, port: int, node_id: Optional[int] = None):
        self.ip = ip
        self.port = port
        self.node_id = node_id  # 稍後由一致性雜湊算法生成

    def to_dict(self) -> Dict[str, Any]:
        """將節點資訊轉換為字典以利 JSON 序列化"""
        return {
            "ip": self.ip,
            "port": self.port,
            "node_id": self.node_id
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'PeerInfo':
        """自字典還原 PeerInfo 實例"""
        if not data:
            return None
        return cls(data["ip"], data["port"], data["node_id"])

    def __repr__(self) -> str:
        return f"Peer(ID: {str(self.node_id)[:8]}... @ {self.ip}:{self.port})"


class P2PTransport:
    """
    底層網路傳輸層：負責監聽 TCP Sockets、接收連線並處理異步 JSON-RPC 請求。
    """
    def __init__(self, ip: str, port: int):
        self.ip = ip
        self.port = port
        self.server: Optional[asyncio.AbstractServer] = None

    async def start_listening(self, request_handler) -> None:
        """
        啟動 TCP 伺服器監聽。
        當有連線建立時，會自動交由 handle_connection 處理，並回呼 request_handler。
        """
        self.server = await asyncio.start_server(
            lambda r, w: self._handle_connection(r, w, request_handler),
            self.ip,
            self.port
        )
        logger.info(f"TCP 伺服器已啟動，監聽 {self.ip}:{self.port}")

    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, request_handler) -> None:
        """
        處理單一 TCP 連線。採用 \n 作為訊息邊界讀取 JSON。
        """
        try:
            # 讀取一行訊息 (直到遇到 \n)
            data = await reader.readline()
            if not data:
                return

            message = json.loads(data.decode('utf-8'))
            method = message.get("method")
            params = message.get("params", {})
            msg_id = message.get("id")

            # 呼叫上層的請求處理器 (例如 ChordNode 內的方法)
            response_payload = await request_handler(method, params)

            # 回傳應答給發起端
            response = {
                "id": msg_id,
                "result": response_payload,
                "error": None
            }
            writer.write((json.dumps(response) + "\n").encode('utf-8'))
            await writer.drain()

        except json.JSONDecodeError:
            logger.error("收到的資料格式不符合 JSON 規範")
        except Exception as e:
            logger.error(f"連線處理過程中發生錯誤: {e}", exc_info=True)
        finally:
            writer.close()
            await writer.wait_closed()

    async def send_json_rpc(self, target: PeerInfo, method: str, params: Dict[str, Any], timeout: float = 3.0) -> Optional[Dict[str, Any]]:
        """
        主動向目標 Peer 建立 TCP 連線，發送 JSON-RPC 請求，並等待回傳結果。
        內建超時與連線失敗處理機制。
        """
        try:
            # 嘗試建立非同步連線
            connect_fut = asyncio.open_connection(target.ip, target.port)
            reader, writer = await asyncio.wait_for(connect_fut, timeout=timeout)
            
            # 組裝 JSON-RPC 請求
            request = {
                "id": id(self),  # 簡單使用記憶體地址作為訊息 ID
                "method": method,
                "params": params
            }
            
            writer.write((json.dumps(request) + "\n").encode('utf-8'))
            await writer.drain()

            # 讀取回應
            response_data = await asyncio.wait_for(reader.readline(), timeout=timeout)
            if not response_data:
                return None

            response = json.loads(response_data.decode('utf-8'))
            writer.close()
            await writer.wait_closed()
            
            if response.get("error"):
                logger.error(f"RPC {method} 執行失敗: {response['error']}")
                return None
            return response.get("result")

        except asyncio.TimeoutError:
            logger.warning(f"向 {target.ip}:{target.port} 發送 {method} 超時 ({timeout}s)")
            return None
        except Exception as e:
            logger.debug(f"無法連線至 {target.ip}:{target.port} ({method}): {e}")
            return None