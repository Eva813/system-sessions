# Python vs JavaScript 語法對照

## 1️⃣ None 判斷

### JavaScript
```javascript
if (job === null || job === undefined) {
    // ...
}

if (job == null) {  // 同時檢查 null 和 undefined
    // ...
}
```

### Python
```python
if job is None:
    # 推薦：使用 is None
    pass

if job == None:
    # 可以用，但不符合慣例
    pass

if not job:
    # 會判斷 None, False, 0, "", [], {} 等「falsy」值
    pass
```

**重點**：
- Python 用 `None` 代表「無值」（類似 JS 的 `null`）
- 慣例用 `is None` 而非 `== None`（`is` 檢查身份，更嚴格）
- Python 沒有 `undefined`

---

## 2️⃣ 邏輯運算符

| JavaScript | Python | 說明 |
|-----------|--------|------|
| `&&` | `and` | 且 |
| `\|\|` | `or` | 或 |
| `!` | `not` | 非 |
| `===` | `==` | 相等（Python 的 `==` 已經是嚴格比較） |
| `==` | （無對應） | Python 沒有寬鬆比較 |

### 範例對照

```javascript
// JavaScript
if (job === null || job.status === "cancelled") {
    return;
}

if (age >= 18 && hasLicense) {
    drive();
}

if (!isValid) {
    throw new Error("Invalid");
}
```

```python
# Python
if job is None or job.status == "cancelled":
    return

if age >= 18 and has_license:
    drive()

if not is_valid:
    raise ValueError("Invalid")
```

---

## 3️⃣ 異常處理（Exception Handling）

### JavaScript
```javascript
try {
    riskyOperation();
} catch (error) {
    console.error(error.message);
} finally {
    cleanup();
}
```

### Python
```python
try:
    risky_operation()
except Exception as e:
    print(e)
finally:
    cleanup()
```

### Python 異常處理細節

#### 捕獲特定異常
```python
try:
    job = db.query(Job).filter(Job.id == job_id).first()
    job.status = "running"
except AttributeError as e:
    # job 是 None，訪問 .status 會觸發
    print(f"Job not found: {e}")
except Exception as e:
    # 捕獲所有其他異常
    print(f"Unknown error: {e}")
```

#### `as e` 的作用
```python
except Exception as e:
    #              ^^^^
    # 把異常物件賦值給變數 e
    # 可以用 e 取得錯誤訊息
    
    print(str(e))        # 錯誤訊息字串
    print(type(e))       # 異常類型
    print(e.args)        # 異常參數
```

#### 常見異常類型
```python
try:
    x = int("not a number")
except ValueError:
    # 值錯誤（類型轉換失敗）
    pass

try:
    result = 10 / 0
except ZeroDivisionError:
    # 除以零
    pass

try:
    d = {"key": "value"}
    print(d["missing"])
except KeyError:
    # 字典鍵不存在
    pass

try:
    open("missing.txt")
except FileNotFoundError:
    # 檔案不存在
    pass
```

---

## 4️⃣ 條件判斷的 Truthy/Falsy

### JavaScript Falsy 值
```javascript
false, 0, "", null, undefined, NaN
```

### Python Falsy 值
```python
False, 0, 0.0, "", None, [], {}, ()
```

### 範例
```javascript
// JavaScript
if (arr.length > 0) {
    // ...
}
```

```python
# Python（慣用寫法）
if arr:
    # 空列表 [] 是 falsy
    pass

# 等同於
if len(arr) > 0:
    pass
```

---

## 5️⃣ Worker Loop 中的語法解析

```python
def worker_loop():
    while True:  # 無限迴圈（JS: while (true)）
        job_id = job_queue.get()  # 從 Queue 取任務
        db = SessionLocal()
        try:
            job = db.query(Job).filter(Job.id == job_id).first()
            
            # 如果 job 是 None（查詢不到）或狀態是 cancelled
            if job is None or job.status == "cancelled":
                continue  # 跳過這次迴圈（JS: continue）

            job.status = "running"
            db.commit()
            
            # 模擬執行
            job.result = f"Executed: {job.description}"  # f-string（JS: template literal）
            job.status = "completed"
            db.commit()
            
        except Exception as e:
            # 捕獲任何異常，e 是異常物件
            job.status = "failed"
            job.result = str(e)  # 把異常轉成字串
            db.commit()
            
        finally:
            # 無論如何都會執行（JS: finally）
            db.close()
            job_queue.task_done()
```

---

## 🎯 快速參考

| 動作 | JavaScript | Python |
|-----|-----------|--------|
| 空值判斷 | `=== null` | `is None` |
| 且 | `&&` | `and` |
| 或 | `\|\|` | `or` |
| 非 | `!` | `not` |
| 字串模板 | `` `Hello ${name}` `` | `f"Hello {name}"` |
| 異常處理 | `catch (e)` | `except Exception as e` |
| 繼續迴圈 | `continue` | `continue` |
| 跳出迴圈 | `break` | `break` |

