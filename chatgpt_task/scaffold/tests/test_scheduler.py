"""測試 scheduler.py 的核心功能"""
import pytest
from datetime import datetime
from app.scheduler import get_time_bucket, find_due_jobs
from app.models import Job
from app.database import Base, engine, SessionLocal


# Fixture: 每個測試前建立乾淨的測試資料庫
@pytest.fixture
def db():
    """建立測試用的資料庫 session"""
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


class TestGetTimeBucket:
    """測試 get_time_bucket 函數"""
    
    def test_basic_conversion(self):
        """測試基本的時間轉換"""
        dt = datetime(2026, 6, 9, 8, 30, 45)
        result = get_time_bucket(dt)
        assert result == "2026060908"
    
    def test_midnight(self):
        """測試午夜時間"""
        dt = datetime(2026, 1, 1, 0, 0, 0)
        result = get_time_bucket(dt)
        assert result == "2026010100"
    
    def test_last_hour_of_year(self):
        """測試年底最後一小時"""
        dt = datetime(2025, 12, 31, 23, 59, 59)
        result = get_time_bucket(dt)
        assert result == "2025123123"


class TestFindDueJobs:
    """測試 find_due_jobs 函數"""
    
    def test_find_due_jobs_in_current_bucket(self, db):
        """測試找到當前 bucket 的到期任務"""
        # 建立測試資料
        now = datetime(2026, 6, 9, 10, 30, 0)
        bucket = get_time_bucket(now)
        
        # 任務 1：已到期
        job1 = Job(
            description="Task 1",
            scheduled_at=datetime(2026, 6, 9, 10, 0, 0),
            time_bucket=bucket,
            status="pending"
        )
        
        # 任務 2：還沒到期（在同一個 bucket，但時間更晚）
        job2 = Job(
            description="Task 2",
            scheduled_at=datetime(2026, 6, 9, 10, 45, 0),
            time_bucket=bucket,
            status="pending"
        )
        
        # 任務 3：已到期但不在當前 bucket
        job3 = Job(
            description="Task 3",
            scheduled_at=datetime(2026, 6, 9, 9, 30, 0),
            time_bucket="2026060909",  # 上一個小時
            status="pending"
        )
        
        db.add_all([job1, job2, job3])
        db.commit()
        
        # 執行測試
        due_jobs = find_due_jobs(now, db)
        
        # 驗證
        assert len(due_jobs) == 1
        assert due_jobs[0].description == "Task 1"
    
    def test_ignore_non_pending_jobs(self, db):
        """測試不應返回非 pending 狀態的任務"""
        now = datetime(2026, 6, 9, 10, 30, 0)
        bucket = get_time_bucket(now)
        
        # 已完成的任務
        job_completed = Job(
            description="Completed Task",
            scheduled_at=datetime(2026, 6, 9, 10, 0, 0),
            time_bucket=bucket,
            status="completed"
        )
        
        # 已取消的任務
        job_cancelled = Job(
            description="Cancelled Task",
            scheduled_at=datetime(2026, 6, 9, 10, 0, 0),
            time_bucket=bucket,
            status="cancelled"
        )
        
        db.add_all([job_completed, job_cancelled])
        db.commit()
        
        # 執行測試
        due_jobs = find_due_jobs(now, db)
        
        # 驗證：不應該找到任何任務
        assert len(due_jobs) == 0
    
    def test_empty_database(self, db):
        """測試空資料庫的情況"""
        now = datetime(2026, 6, 9, 10, 30, 0)
        due_jobs = find_due_jobs(now, db)
        assert len(due_jobs) == 0


# 執行測試的指令（在 scaffold/ 目錄下）：
# pytest tests/test_scheduler.py -v
# 
# -v: verbose（顯示詳細資訊）
# 
# 查看覆蓋率：
# pytest tests/test_scheduler.py --cov=app --cov-report=html
