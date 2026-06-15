"""測試 mcp_server.py 的 tool handlers"""
import pytest
from datetime import datetime
from app.mcp_server import (
    handle_create_task,
    handle_get_status,
    handle_list_tasks,
    handle_cancel_task,
    route_tool_call,
)
from app.models import Job
from app.database import Base, engine, SessionLocal


@pytest.fixture
def db():
    """測試用的資料庫 session"""
    Base.metadata.create_all(bind=engine)
    session = SessionLocal()
    yield session
    session.close()
    Base.metadata.drop_all(bind=engine)


class TestHandleCreateTask:
    """測試 task.create handler"""
    
    def test_create_task_success(self, db):
        """測試成功建立任務"""
        result = handle_create_task(
            db,
            description="Test task",
            scheduled_at="2026-06-10T10:00:00"
        )
        
        # 驗證回傳值
        assert "job_id" in result
        assert result["status"] == "pending"
        assert "2026-06-10" in result["scheduled_at"]
        
        # 驗證資料庫
        job = db.query(Job).filter(Job.id == result["job_id"]).first()
        assert job is not None
        assert job.description == "Test task"
        assert job.time_bucket == "2026061010"
    
    def test_create_task_with_past_time(self, db):
        """測試建立過去時間的任務（應該仍然成功）"""
        result = handle_create_task(
            db,
            description="Past task",
            scheduled_at="2020-01-01T00:00:00"
        )
        
        assert result["status"] == "pending"


class TestHandleGetStatus:
    """測試 task.status handler"""
    
    def test_get_status_existing_job(self, db):
        """測試查詢存在的任務"""
        # 先建立一個任務
        job = Job(
            description="Test",
            scheduled_at=datetime(2026, 6, 10, 10, 0, 0),
            time_bucket="2026061010",
            status="completed",
            result="Done!"
        )
        db.add(job)
        db.commit()
        
        # 查詢
        result = handle_get_status(db, job_id=job.id)
        
        # 驗證
        assert result["job_id"] == job.id
        assert result["status"] == "completed"
        assert result["result"] == "Done!"
    
    def test_get_status_nonexistent_job(self, db):
        """測試查詢不存在的任務"""
        result = handle_get_status(db, job_id=99999)
        assert "error" in result
        assert "not found" in result["error"].lower()


class TestHandleCancelTask:
    """測試 task.cancel handler"""
    
    def test_cancel_pending_job(self, db):
        """測試取消 pending 狀態的任務"""
        job = Job(
            description="Test",
            scheduled_at=datetime(2026, 6, 10, 10, 0, 0),
            time_bucket="2026061010",
            status="pending"
        )
        db.add(job)
        db.commit()
        
        result = handle_cancel_task(db, job_id=job.id)
        
        assert result["status"] == "cancelled"
        
        # 驗證資料庫
        db.refresh(job)
        assert job.status == "cancelled"
    
    def test_cancel_completed_job(self, db):
        """測試取消已完成的任務（應該失敗）"""
        job = Job(
            description="Test",
            scheduled_at=datetime(2026, 6, 10, 10, 0, 0),
            time_bucket="2026061010",
            status="completed"
        )
        db.add(job)
        db.commit()
        
        result = handle_cancel_task(db, job_id=job.id)
        
        assert "error" in result
        assert "Cannot cancel" in result["error"]


class TestRouteToolCall:
    """測試 Registry Pattern 的路由機制"""
    
    def test_route_to_create(self, db):
        """測試路由到 task.create"""
        result = route_tool_call(
            "task.create",
            {"description": "Test", "scheduled_at": "2026-06-10T10:00:00"},
            db
        )
        
        assert "job_id" in result
    
    def test_route_to_list(self, db):
        """測試路由到 task.list"""
        result = route_tool_call("task.list", {}, db)
        
        assert "jobs" in result
        assert isinstance(result["jobs"], list)
    
    def test_unknown_tool(self, db):
        """測試未知的 tool name"""
        result = route_tool_call("task.unknown", {}, db)
        
        assert "error" in result
        assert "Unknown tool" in result["error"]


# 執行所有測試：
# pytest tests/ -v
# 
# 只執行這個檔案：
# pytest tests/test_mcp_server.py -v
# 
# 執行特定測試：
# pytest tests/test_mcp_server.py::TestHandleCreateTask::test_create_task_success -v
