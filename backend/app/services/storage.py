from abc import ABC, abstractmethod
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

from app.core.config import get_settings


class StorageService(ABC):
    @abstractmethod
    def save(self, key: str, data: bytes, content_type: str) -> None:
        ...

    @abstractmethod
    def load(self, key: str) -> bytes:
        ...


class LocalStorageService(StorageService):
    def __init__(self, base_dir: str) -> None:
        self.base_path = Path(base_dir).resolve()
        self.base_path.mkdir(parents=True, exist_ok=True)

    def save(self, key: str, data: bytes, content_type: str) -> None:
        target = self.base_path / key
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)

    def load(self, key: str) -> bytes:
        target = self.base_path / key
        if not target.exists():
            raise FileNotFoundError(f"Arquivo nao encontrado no storage local: {key}")
        return target.read_bytes()


class S3StorageService(StorageService):
    def __init__(
        self,
        endpoint_url: str,
        access_key: str,
        secret_key: str,
        bucket_name: str,
    ) -> None:
        self.bucket_name = bucket_name
        self.client = boto3.client(
            "s3",
            endpoint_url=endpoint_url,
            aws_access_key_id=access_key,
            aws_secret_access_key=secret_key,
        )
        self._ensure_bucket()

    def _ensure_bucket(self) -> None:
        try:
            self.client.head_bucket(Bucket=self.bucket_name)
        except ClientError:
            self.client.create_bucket(Bucket=self.bucket_name)

    def save(self, key: str, data: bytes, content_type: str) -> None:
        self.client.put_object(
            Bucket=self.bucket_name,
            Key=key,
            Body=data,
            ContentType=content_type,
        )

    def load(self, key: str) -> bytes:
        response = self.client.get_object(Bucket=self.bucket_name, Key=key)
        return response["Body"].read()


def get_storage_service() -> StorageService:
    settings = get_settings()
    if settings.storage_backend == "s3":
        return S3StorageService(
            endpoint_url=settings.s3_endpoint_url,
            access_key=settings.s3_access_key,
            secret_key=settings.s3_secret_key,
            bucket_name=settings.s3_bucket_name,
        )
    return LocalStorageService(settings.local_storage_dir)
