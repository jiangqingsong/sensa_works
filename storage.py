from __future__ import annotations

import os
import tempfile

import boto3
from botocore.config import Config


class S3Client:
    def __init__(self, endpoint: str, access_key: str, secret_key: str) -> None:
        self._client = boto3.client(
            "s3",
            endpoint_url=endpoint,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
            config=Config(signature_version="s3v4"),
        )

    def download_file(self, bucket: str, key: str, local_path: str) -> None:
        self._client.download_file(bucket, key, local_path)

    def upload_bytes(self, bucket: str, key: str, data: bytes, content_type: str = "image/jpeg") -> None:
        self._client.put_object(
            Bucket=bucket,
            Key=key,
            Body=data,
            ContentType=content_type,
        )
