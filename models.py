from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Optional
from uuid import uuid4

from pydantic import BaseModel, Field


class TaskStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"


class CreateTaskRequest(BaseModel):
    endpoint: str = Field(..., description="对象存储 API 端点地址")
    access_key: str = Field(..., description="对象存储 AccessKeyID")
    secret_key: str = Field(..., description="对象存储 Secret Access Key")
    bucket: str = Field(..., description="对象存储桶名称")
    source_key: str = Field(..., description="源 MCAP 文件在桶中的路径")
    sample_rate: float = Field(..., gt=0, description="采样率（帧/秒），如 1.0 表示每秒采1帧")
    output_prefix: str = Field(..., description="采样结果图片的前缀路径")


class TaskResponse(BaseModel):
    task_id: str
    status: TaskStatus
    description: str


class TaskStatusResponse(BaseModel):
    task_id: str
    status: TaskStatus
    description: str
    total_frames: int = 0
    sampled_frames: int = 0
    output_files: list[str] = Field(default_factory=list)
    error_message: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class TaskRecord:
    def __init__(self, task_id: str, description: str):
        self.task_id = task_id
        self.status = TaskStatus.PENDING
        self.description = description
        self.total_frames = 0
        self.sampled_frames = 0
        self.output_files: list[str] = []
        self.error_message: Optional[str] = None
        self.created_at = datetime.now(timezone.utc)
        self.updated_at = datetime.now(timezone.utc)

    def to_response(self) -> TaskResponse:
        return TaskResponse(
            task_id=self.task_id,
            status=self.status,
            description=self.description,
        )

    def to_status_response(self) -> TaskStatusResponse:
        return TaskStatusResponse(
            task_id=self.task_id,
            status=self.status,
            description=self.description,
            total_frames=self.total_frames,
            sampled_frames=self.sampled_frames,
            output_files=self.output_files,
            error_message=self.error_message,
            created_at=self.created_at,
            updated_at=self.updated_at,
        )
