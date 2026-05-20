from __future__ import annotations

import os
import queue
import tempfile
import threading
from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from models import CreateTaskRequest, TaskRecord, TaskStatus
from storage import S3Client
from mcap_processor import sample_mcap_to_jpeg_list


class TaskManager:
    def __init__(self) -> None:
        self._tasks: dict[str, TaskRecord] = {}
        self._lock = threading.Lock()
        self._queue: queue.Queue[tuple[TaskRecord, CreateTaskRequest]] = queue.Queue()
        self._executor = threading.Thread(target=self._worker, daemon=True)
        self._executor.start()

    def create_task(self, req: CreateTaskRequest) -> TaskRecord:
        task_id = uuid4().hex[:12]
        desc = (
            f"从 {req.bucket}/{req.source_key} "
            f"以 {req.sample_rate}fps 采样"
            f"至 {req.bucket}/{req.output_prefix}"
        )
        record = TaskRecord(task_id=task_id, description=desc)
        with self._lock:
            self._tasks[record.task_id] = record
        self._queue.put((record, req))
        return record

    def get_task(self, task_id: str) -> Optional[TaskRecord]:
        with self._lock:
            return self._tasks.get(task_id)

    def _worker(self) -> None:
        while True:
            record, req = self._queue.get()
            try:
                self._process(record, req)
            finally:
                self._queue.task_done()

    def _process(self, record: TaskRecord, req: CreateTaskRequest) -> None:
        try:
            record.status = TaskStatus.PROCESSING
            record.updated_at = datetime.now(timezone.utc)

            s3 = S3Client(req.endpoint, req.access_key, req.secret_key)

            suffix = os.path.splitext(req.source_key)[1] or ".mcap"
            tmp_fd, tmp_path = tempfile.mkstemp(suffix=suffix)
            os.close(tmp_fd)

            try:
                s3.download_file(req.bucket, req.source_key, tmp_path)

                def progress(processed: int, total: int) -> None:
                    record.sampled_frames = processed
                    record.updated_at = datetime.now(timezone.utc)

                results = sample_mcap_to_jpeg_list(tmp_path, req.sample_rate, progress_callback=progress)
                record.total_frames = record.sampled_frames

                for filename, jpeg_bytes in results:
                    output_key = f"{req.output_prefix.rstrip('/')}/{filename}"
                    s3.upload_bytes(req.bucket, output_key, jpeg_bytes)
                    record.output_files.append(output_key)

                record.status = TaskStatus.COMPLETED
            finally:
                os.unlink(tmp_path)

        except Exception as e:
            record.status = TaskStatus.FAILED
            record.error_message = str(e)
        finally:
            record.updated_at = datetime.now(timezone.utc)
