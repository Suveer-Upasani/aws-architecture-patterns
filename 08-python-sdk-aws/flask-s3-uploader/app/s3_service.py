import os
import uuid
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError
from werkzeug.datastructures import FileStorage
from werkzeug.utils import secure_filename


class S3StorageService:
    def __init__(self) -> None:
        self.bucket = os.environ.get("S3_BUCKET_NAME", "").strip()
        if not self.bucket:
            raise ValueError("S3_BUCKET_NAME environment variable is required")
        self.region = os.environ.get("AWS_REGION", "ap-south-1")
        cfg = Config(
            region_name=self.region,
            signature_version="s3v4",
            retries={"max_attempts": 4, "mode": "adaptive"},
            connect_timeout=3,
            read_timeout=10,
        )
        # Resolves credentials automatically via IAM Role / ECS Task Role / AWS CLI
        self.client = boto3.client("s3", config=cfg)

    def upload_file(self, file_obj: FileStorage, prefix: str = "uploads") -> str:
        clean_name = secure_filename(file_obj.filename or "") or "file"
        object_key = f"{prefix}/{uuid.uuid4().hex[:8]}_{clean_name}"

        self.client.upload_fileobj(
            file_obj,
            self.bucket,
            object_key,
            ExtraArgs={
                "ContentType": file_obj.content_type or "application/octet-stream",
                "ServerSideEncryption": "AES256",
            },
        )
        return object_key

    def list_files(self, prefix: str = "uploads/") -> list[dict]:
        paginator = self.client.get_paginator("list_objects_v2")
        items: list[dict] = []
        for page in paginator.paginate(Bucket=self.bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                items.append(
                    {
                        "key": obj["Key"],
                        "size_kb": round(obj["Size"] / 1024, 2),
                        "last_modified": obj["LastModified"].strftime("%Y-%m-%d %H:%M UTC"),
                    }
                )
        return items

    def generate_presigned_download(self, object_key: str, expires_in: int = 300) -> str:
        try:
            return self.client.generate_presigned_url(
                "get_object",
                Params={"Bucket": self.bucket, "Key": object_key},
                ExpiresIn=expires_in,
            )
        except ClientError as exc:
            raise RuntimeError(f"Presigned URL failed: {exc.response['Error']['Code']}") from exc
