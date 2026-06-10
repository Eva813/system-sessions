# Design Questions 討論整理

這份文件整理了 ChatGPT Task Scheduler 系統設計的五個核心問題，結合我的理解和詳細解釋，作為複習和練習的參考資料。

---

## Question 1: 為什麼要 watcher/worker 分離架構，而不用 cron job 定期掃描直接執行？

### 我的回答：

1. **重入問題（Reentry Issues）**
   - Cron job 每分鐘觸發一次，如果執行中的 job 花了 90 秒，下一輪 cron 就會撞上前一輪還沒跑完的狀態
   - 必須用鎖（lock）防止重入，或接受 job 被跳過/重複執行

2. **吞吐量受限（Throughput Limits）**
   - Cron 的最小粒度是 1 分鐘（傳統 Unix cron）
   - 如果任務要求「30 秒後執行」，單靠 cron 做不到
   - 就算用 sub-minute cron，批次掃描 + 批次執行的設計也讓執行延遲跟 cron interval 綁死

3. **任務執行時間不可控，影響掃描週期**
   - 假設這批 due jobs 裡有一個需要跑 5 分鐘，整個 cron process 被卡住
   - 其他 due jobs 也跟著等
   - 掃描（I/O bound）和執行（CPU/network bound）的資源需求完全不同，混在一起無法獨立 scale

4. **失敗傳播（Failure Propagation）**
   - 一個 job 執行失敗（crash、timeout）可能拖垮整個 cron process
   - 導致其他 due jobs 也無法執行

### 正確架構：

```
Watcher               Queue            Worker(s)
──────                ─────            ────────
掃 DB → push jobs →  [job][job][job] → pull → execute
（輕量、快速、可預期）               （可多個、獨立 scale）
```

### 深入解釋：

**Watcher（掃描器）的職責：**
- 輕量級、快速的資料庫掃描
- 只做一件事：找到已到期的任務並放入 Queue
- 執行時間可預測（通常 < 1 秒）
- 不會被任務執行阻塞

**Worker（執行器）的職責：**
- 從 Queue 拿任務來執行
- 可以有多個 Worker 平行處理
- 每個 Worker 獨立運行，一個失敗不影響其他
- 可根據負載動態增減 Worker 數量

**關鍵優勢：**
1. **資源隔離**：掃描和執行各自使用不同資源（I/O vs CPU），可獨立調整
2. **彈性擴展**：Worker 可以橫向擴展（scale out）到多台機器
3. **故障隔離**：一個 Worker crash 不影響 Watcher 和其他 Worker
4. **時效性**：Watcher 可以高頻掃描（如每 10 秒），不受任務執行時間影響

---

## Question 2: 為什麼需要 Queue 這一層？Watcher 直接呼叫 Worker 不行嗎？

### 我的回答：
我不太確定，為什麼不能用 watcher 去調用 worker，是因為擔心衝突？

### 詳細解釋：

Queue 層帶來四個核心價值，遠超「避免衝突」：

### 1. **解耦（Decoupling）**

**沒有 Queue：**
```python
# Watcher 直接調用 Worker
for job in due_jobs:
    worker.execute(job)  # 阻塞式等待！
```
問題：
- Watcher 要等 Worker 執行完才能繼續掃描下一批
- 如果一個 job 執行 5 分鐘，Watcher 就卡住 5 分鐘
- 這期間新到期的任務無法被掃描

**有 Queue：**
```python
# Watcher 快速 push 到 Queue 就繼續
for job in due_jobs:
    queue.push(job)  # 非阻塞！立刻返回
```
優勢：
- Watcher 可以持續高頻掃描（如每 10 秒一輪）
- Worker 執行時間再長也不影響掃描頻率

### 2. **緩衝（Buffering）**

**場景：**
- 突然有 100 個任務同時到期（比如定時批次任務）
- 只有 5 個 Worker

**沒有 Queue：**
- Watcher 必須等待 Worker 有空才能派發
- 或者創建 100 個 Worker（資源浪費）

**有 Queue：**
```
Watcher → [100 jobs in queue] → 5 Workers 慢慢處理
```
- Queue 自然形成緩衝區
- Worker 按自己的節奏消化任務
- 不會因為流量尖峰崩潰

### 3. **重試機制（Retry）**

**沒有 Queue：**
- Worker 執行失敗，任務就丟了
- 要在 DB 裡標記 retry，下次掃描才會重試（慢）

**有 Queue：**
```python
# Worker 從 Queue 拿任務
job = queue.pop()
try:
    execute(job)
    queue.ack(job)  # 成功才確認
except:
    queue.nack(job)  # 失敗放回 Queue 重試
```
- 立即重試，不用等下次掃描
- 可設定重試次數、退避策略（exponential backoff）

### 4. **可觀測性（Observability）**

**Queue 長度 = 系統壓力指標：**
```
Queue 長度 = 100  → 正常
Queue 長度 = 1000 → 需要加 Worker
Queue 長度 = 10000 → 系統過載警報！
```

**監控指標：**
- Queue 平均等待時間
- Worker 處理速度
- 任務失敗率

**總結：**
> Queue 不只是「避免衝突」，而是讓系統具備**彈性、容錯、可觀測**的關鍵設計。它是生產級任務調度系統的標準架構。

---

## Question 3: 為什麼需要 time_bucket 欄位？不直接用 scheduled_at 查詢就好？

### 我的回答：
如果資料筆數過多，要去執行找整個 table 會拖慢速度

### 詳細解釋：

**問題核心：** 當資料量大時，`WHERE scheduled_at <= NOW()` 的查詢效能會惡化。

### 效能對比：

**沒有 time_bucket（全表掃描）：**
```sql
SELECT * FROM jobs 
WHERE scheduled_at <= NOW() 
  AND status = 'pending'
```

假設有 1,000,000 筆任務：
- 資料庫要掃描所有 100 萬筆
- 即使有 index(scheduled_at)，範圍查詢仍然很慢
- 查詢時間：約 5-10 秒

**有 time_bucket（分區查詢）：**
```sql
SELECT * FROM jobs 
WHERE time_bucket = '2026060908'  -- 精準定位！
  AND scheduled_at <= NOW()
  AND status = 'pending'
```

假設有 1,000,000 筆任務：
- 每小時約 1,000 筆（1,000,000 / 24 / 30 ≈ 1,388）
- 資料庫只需掃描 **當前小時的分區**
- 查詢時間：約 10-50 毫秒（快 100-1000 倍！）

### Time Bucket 設計細節：

**格式：`"%Y%m%d%H"`**
- 範例：`"2026060908"` = 2026 年 6 月 9 日 8 點
- 粒度：小時級別

**為什麼選小時？**
- 太粗（天）：單個 bucket 資料還是太多
- 太細（分鐘）：bucket 數量爆炸，索引失效
- 小時：平衡查詢效能和索引大小

**索引策略：**
```sql
CREATE INDEX idx_time_bucket_status 
ON jobs(time_bucket, status, scheduled_at);
```

這樣查詢計畫會：
1. 用 time_bucket 快速定位到小時分區
2. 用 status 過濾狀態
3. 用 scheduled_at 精準比對時間

### 實際案例：

**每天 100 萬個任務 × 保留 30 天 = 3000 萬筆資料**

| 查詢方式 | 掃描行數 | 查詢時間 |
|---------|---------|---------|
| 只用 scheduled_at | 30,000,000 | 30 秒 |
| time_bucket + scheduled_at | 約 1,388 | 50 毫秒 |

**提升：600 倍！**

### 實作要點（TODO #3）：

```python
def get_time_bucket(dt: datetime) -> str:
    """
    將 datetime 轉換為 time bucket 字串
    範例：
        datetime(2026, 6, 9, 8, 30, 45) → "2026060908"
    """
    return dt.strftime("%Y%m%d%H")
```

**總結：**
> time_bucket 是一種「手動分區」技術，在沒有原生分區表的情況下，用額外欄位實現分區效果，大幅提升查詢效能。

---

## Question 4: 為什麼用 `task.create` 而不是 `createTask`？

### 我的回答：
這是給 LLM 看的命名，立刻理解有一個「task」領域，下面有四個動作。當使用者說「幫我取消這個任務」，task.cancel 的語意比 cancelTask 更容易對應到。

### 詳細解釋：

**答對了！** 這是為 LLM 設計的**語意命名空間（Semantic Namespace）**。

### 對比兩種命名：

**傳統命名（動詞開頭）：**
```
createTask
listTasks
getTaskStatus
cancelTask
```

**命名空間模式（名詞.動詞）：**
```
task.create
task.list
task.status
task.cancel
```

### LLM 理解的優勢：

**場景 1：使用者說「幫我新增一個任務」**

LLM 思考過程：
```
傳統命名：
createTask? addTask? newTask? insertTask? 
（需要猜測哪個是正確的）

命名空間：
「新增任務」→ 領域是 task → 動作是 create → task.create ✓
（邏輯清晰，直接對應）
```

**場景 2：未來擴展到多個領域**

```
# 傳統命名 - 扁平化，容易衝突
createTask
createUser
createProject
listTasks
listUsers
listProjects

# 命名空間 - 結構化，清晰分層
task.create
task.list
user.create
user.list
project.create
project.list
```

### 程式碼實作對應（TODO #1）：

```python
TOOL_REGISTRY = {
    "task.create": handle_create_task,
    "task.list": handle_list_tasks,
    "task.status": handle_task_status,
    "task.cancel": handle_cancel_task,
}
```

LLM 看到 `task.*` 就知道這四個工具都是操作同一個領域（任務調度）。

### 其他優勢：

1. **版本控制：** `task.v2.create` vs `task.create`
2. **權限管理：** 可以按命名空間設定權限（`task.*` = 任務相關權限）
3. **API 一致性：** 所有工具都遵循 `<domain>.<action>` 格式

**總結：**
> `task.create` 比 `createTask` 更適合 LLM 理解，因為它明確表達了**領域（domain）和動作（action）的分離**，符合 LLM 的語意推理邏輯。

---

## Question 5: Registry Pattern（註冊模式）是什麼？為什麼不用 if-elif？

### 我的回答：
我不認識 dictionary registry（這是 python 寫法嗎？）

### 詳細解釋：

**Registry Pattern** 是一種通用的設計模式，不限於 Python，但 Python 的 dict 讓它特別優雅。

### 對比兩種實作：

#### 方法 1：if-elif 鏈（傳統做法）

```python
def route_tool_call(tool_name: str, arguments: dict) -> dict:
    if tool_name == "task.create":
        title = arguments.get("title")
        scheduled_at_str = arguments.get("scheduled_at")
        # ... 20 行邏輯
        return handle_create_task(title, scheduled_at_str)
    
    elif tool_name == "task.list":
        status = arguments.get("status")
        limit = arguments.get("limit", 10)
        # ... 15 行邏輯
        return handle_list_tasks(status, limit)
    
    elif tool_name == "task.status":
        job_id = arguments.get("job_id")
        # ... 10 行邏輯
        return handle_task_status(job_id)
    
    elif tool_name == "task.cancel":
        job_id = arguments.get("job_id")
        # ... 10 行邏輯
        return handle_cancel_task(job_id)
    
    else:
        return {"error": f"Unknown tool: {tool_name}"}
```

**問題：**
- 40 行以上的 if-elif 鏈
- 每次新增工具要改這個函數
- 難以測試（要 mock 整個路由邏輯）
- 違反開閉原則（Open-Closed Principle）

#### 方法 2：Dictionary Registry（推薦做法）

```python
# Step 1: 定義 Registry（TODO #1）
TOOL_REGISTRY = {
    "task.create": handle_create_task,
    "task.list": handle_list_tasks,
    "task.status": handle_task_status,
    "task.cancel": handle_cancel_task,
}

# Step 2: 路由邏輯（TODO #2）
def route_tool_call(tool_name: str, arguments: dict) -> dict:
    handler = TOOL_REGISTRY.get(tool_name)  # 查表
    if handler is None:
        return {"error": f"Unknown tool: {tool_name}"}
    
    try:
        return handler(arguments)  # 呼叫對應的處理函數
    except Exception as e:
        return {"error": str(e)}
```

**優勢：**
- 只有 7 行路由邏輯（vs 40+ 行 if-elif）
- 新增工具只需在 TOOL_REGISTRY 加一行
- 每個 handler 可以獨立測試
- 符合開閉原則（新增功能不改既有程式碼）

### 為什麼叫 "Registry"？

就像「登記處」一樣：
- 每個工具（tool）都來「登記」自己的名字和處理函數
- 需要時，到登記處「查詢」對應的函數

### 其他語言的類似做法：

**JavaScript：**
```javascript
const TOOL_REGISTRY = {
    "task.create": handleCreateTask,
    "task.list": handleListTasks,
};
const handler = TOOL_REGISTRY[toolName];
```

**Java：**
```java
Map<String, Function<Arguments, Result>> TOOL_REGISTRY = Map.of(
    "task.create", this::handleCreateTask,
    "task.list", this::handleListTasks
);
Function<Arguments, Result> handler = TOOL_REGISTRY.get(toolName);
```

**Go：**
```go
var TOOL_REGISTRY = map[string]func(args map[string]interface{}) map[string]interface{}{
    "task.create": handleCreateTask,
    "task.list": handleListTasks,
}
handler := TOOL_REGISTRY[toolName]
```

### 進階：可擴展的 Registry

```python
# 可以動態註冊新工具
def register_tool(name: str, handler: Callable):
    TOOL_REGISTRY[name] = handler

# 使用裝飾器自動註冊
@register_tool("task.archive")
def handle_archive_task(arguments: dict) -> dict:
    # 實作邏輯
    pass
```

**總結：**
> Registry Pattern 用**資料結構（dict）取代控制流（if-elif）**，讓程式碼更簡潔、易擴展、可測試。這是 Python（和其他動態語言）的慣用寫法。

---

## 總結：五大設計問題的核心思想

| 問題 | 核心概念 | 關鍵價值 |
|------|----------|----------|
| 1. Watcher/Worker 分離 | **關注點分離** | 資源隔離、彈性擴展、故障隔離 |
| 2. Queue 中間層 | **解耦與緩衝** | 非阻塞、流量削峰、重試機制 |
| 3. Time Bucket 分區 | **查詢效能優化** | 減少掃描行數（100 倍以上提升）|
| 4. 命名空間模式 | **語意清晰性** | LLM 更容易理解和推理 |
| 5. Registry Pattern | **資料驅動** | 用資料結構取代 if-elif，易擴展 |

---

## 下一步：實作 4 個 TODOs

1. **TODO #1**: 在 `mcp_server.py` 實作 `TOOL_REGISTRY` 字典
2. **TODO #2**: 在 `mcp_server.py` 實作 `route_tool_call` 函數
3. **TODO #3**: 在 `scheduler.py` 實作 `get_time_bucket` 函數
4. **TODO #4**: 在 `scheduler.py` 實作 `find_due_jobs` 函數

完成後用 MCP Inspector 測試：
```bash
npx @modelcontextprotocol/inspector python scaffold/app/mcp_server.py
```

---

**備註：**
- 這份文件涵蓋了系統設計的核心原理
- 每個概念都有實際的程式碼範例
- 適合反覆閱讀以加深理解
- 實作時可以隨時參考這份文件
