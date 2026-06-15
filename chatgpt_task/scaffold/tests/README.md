# 測試環境設定指南

## 1. 安裝測試依賴

```bash
cd /Users/a150181/system-sessions/chatgpt_task/scaffold

# 啟動虛擬環境（如果還沒啟動）
source .venv/bin/activate

# 安裝測試套件
pip install -r requirements-dev.txt
```

## 2. 執行測試

### 執行所有測試
```bash
pytest tests/ -v
```

### 執行特定檔案
```bash
pytest tests/test_scheduler.py -v
pytest tests/test_mcp_server.py -v
```

### 執行特定測試
```bash
# 執行 test_scheduler.py 中的 TestGetTimeBucket class
pytest tests/test_scheduler.py::TestGetTimeBucket -v

# 執行單一測試函數
pytest tests/test_scheduler.py::TestGetTimeBucket::test_basic_conversion -v
```

### 查看測試覆蓋率
```bash
# 生成覆蓋率報告
pytest tests/ --cov=app --cov-report=html

# 報告會存在 htmlcov/ 目錄
# 用瀏覽器打開 htmlcov/index.html 查看
open htmlcov/index.html
```

## 3. 常用 pytest 選項

```bash
-v, --verbose       # 顯示詳細測試結果
-s                  # 顯示 print 輸出
-x                  # 遇到第一個失敗就停止
--lf                # 只執行上次失敗的測試
--tb=short          # 簡短的錯誤訊息
-k "test_create"    # 只執行名稱包含 "test_create" 的測試
```

## 4. 測試結構說明

```
tests/
├── __init__.py              # 讓 tests 成為 Python package
├── test_scheduler.py        # 測試 scheduler.py
└── test_mcp_server.py       # 測試 mcp_server.py

每個測試檔案包含：
1. Fixtures (@pytest.fixture) - 測試前的準備工作
2. Test Classes - 組織相關測試
3. Test Functions - 實際的測試案例
```

## 5. Pytest Fixture 說明

```python
@pytest.fixture
def db():
    """建立測試用的資料庫 session"""
    Base.metadata.create_all(bind=engine)  # 建立表格
    session = SessionLocal()
    yield session  # 提供給測試函數使用
    session.close()
    Base.metadata.drop_all(bind=engine)  # 清理資料庫
```

每個測試函數可以使用 `db` fixture：
```python
def test_something(db):  # 自動注入 db
    job = Job(...)
    db.add(job)
    db.commit()
```

## 6. 常見測試模式

### A. Arrange-Act-Assert (AAA)
```python
def test_create_task(db):
    # Arrange（準備）
    description = "Test task"
    scheduled_at = "2026-06-10T10:00:00"
    
    # Act（執行）
    result = handle_create_task(db, description=description, scheduled_at=scheduled_at)
    
    # Assert（驗證）
    assert "job_id" in result
    assert result["status"] == "pending"
```

### B. 測試邊界條件
```python
def test_empty_database(db):
    """測試空資料庫的情況"""
    due_jobs = find_due_jobs(datetime.now(), db)
    assert len(due_jobs) == 0
```

### C. 測試錯誤情況
```python
def test_get_status_nonexistent_job(db):
    """測試查詢不存在的任務"""
    result = handle_get_status(db, job_id=99999)
    assert "error" in result
```

## 7. 學習資源

- Pytest 官方文檔：https://docs.pytest.org/
- Real Python Pytest 教學：https://realpython.com/pytest-python-testing/
- 測試驅動開發（TDD）：先寫測試，再寫實作
