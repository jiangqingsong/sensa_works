from __future__ import annotations

from fastapi import FastAPI, HTTPException

from models import CreateTaskRequest, TaskResponse, TaskStatusResponse
from task_manager import TaskManager

app = FastAPI(title="MCAP Video Sampling API", version="1.0.0")
task_manager = TaskManager()


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/api/v1/tasks", response_model=TaskResponse, status_code=201)
def create_task(req: CreateTaskRequest) -> TaskResponse:
    record = task_manager.create_task(req)
    return record.to_response()


@app.get("/api/v1/tasks/{task_id}", response_model=TaskStatusResponse)
def get_task(task_id: str) -> TaskStatusResponse:
    record = task_manager.get_task(task_id)
    if record is None:
        raise HTTPException(status_code=404, detail="任务未找到")
    return record.to_status_response()
