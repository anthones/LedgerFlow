"""S3 / MinIO object storage access (read side for the worker)."""

from __future__ import annotations

import boto3
from botocore.client import Config

from .config import Settings


def build_s3_client(settings: Settings):
    return boto3.client(
        "s3",
        endpoint_url=settings.s3_endpoint,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path" if settings.s3_force_path_style else "auto"},
        ),
    )


class Storage:
    def __init__(self, settings: Settings):
        self._client = build_s3_client(settings)
        self._bucket = settings.s3_bucket

    def download_bytes(self, key: str) -> bytes:
        resp = self._client.get_object(Bucket=self._bucket, Key=key)
        return resp["Body"].read()
