# p2p

swarmsolve/
│
├── config.py             # 全域參數配置（埠號、雜湊位元數等）
├── main.py               # 專案啟動進入點（負責組裝所有模組）
│
├── dht/                  # 模組一：網路與分散式儲存（組員 A負責）
│   ├── __init__.py
│   ├── protocol.py       # RPC 訊息協議與 Socket 傳輸
│   └── chord.py          # Chord 環狀路由與動態維護邏輯
│
├── solver/               # 模組二：本地數獨求解器（組員 B負責）
│   ├── __init__.py
│   ├── board.py          # 數獨盤面資料結構與驗證
│   └── engine.py         # 剪枝、約束傳播與回溯演算法
│
├── core/                 # 模組三：工作分發、竊取與並發控制（組員 C負責）
│   ├── __init__.py
│   ├── task.py           # 任務表示法（TaskID）與切分邏輯
│   ├── manager.py        # Work Stealing 狀態機與 Gossip 廣播
│   └── storage.py        # 整合本地儲存與 DHT 快取
│
└── dashboard/            # 模組四：視覺化監控面板（組員 D 或組長兼任負責）
    ├── __init__.py
    └── server.py         # WebSocket 伺服器與指標推送