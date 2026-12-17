import os
import uuid
import mimetypes
from django.conf import settings
import boto3
from botocore.client import Config
from .models import VideoAsset, VideoUploadSession


class CloudStorageService:
    @staticmethod
    def get_s3_client():
        """
        Initializes an S3-compatible client for Cloudflare R2 or AWS S3.
        """
        access_key = getattr(settings, 'CLOUDFLARE_R2_ACCESS_KEY_ID', '')
        secret_key = getattr(settings, 'CLOUDFLARE_R2_SECRET_ACCESS_KEY', '')
        endpoint_url = getattr(settings, 'CLOUDFLARE_R2_ENDPOINT_URL', '')

        if access_key and secret_key and endpoint_url:
            return boto3.client(
                's3',
                endpoint_url=endpoint_url,
                aws_access_key_id=access_key,
                aws_secret_access_key=secret_key,
                config=Config(signature_version='s3v4'),
                region_name='auto'
            )
        return None

    @classmethod
    def generate_presigned_upload_url(cls, object_key: str, content_type: str = 'video/mp4', expires_in: int = 3600):
        client = cls.get_s3_client()
        bucket_name = getattr(settings, 'CLOUDFLARE_R2_BUCKET_NAME', 'edtech-videos')

        if client:
            return client.generate_presigned_url(
                'put_object',
                Params={
                    'Bucket': bucket_name,
                    'Key': object_key,
                    'ContentType': content_type,
                },
                ExpiresIn=expires_in
            )
        return None

    @classmethod
    def initiate_multipart_upload(cls, object_key: str, content_type: str = 'video/mp4'):
        client = cls.get_s3_client()
        bucket_name = getattr(settings, 'CLOUDFLARE_R2_BUCKET_NAME', 'edtech-videos')

        if client:
            response = client.create_multipart_upload(
                Bucket=bucket_name,
                Key=object_key,
                ContentType=content_type
            )
            return response['UploadId']
        return f"mock_upload_{uuid.uuid4().hex[:12]}"

    @classmethod
    def generate_presigned_part_url(cls, object_key: str, upload_id: str, part_number: int, expires_in: int = 3600):
        client = cls.get_s3_client()
        bucket_name = getattr(settings, 'CLOUDFLARE_R2_BUCKET_NAME', 'edtech-videos')

        if client:
            return client.generate_presigned_url(
                'upload_part',
                Params={
                    'Bucket': bucket_name,
                    'Key': object_key,
                    'UploadId': upload_id,
                    'PartNumber': part_number
                },
                ExpiresIn=expires_in
            )
        return f"/videos/mock-upload-part/?part={part_number}"

    @classmethod
    def complete_multipart_upload(cls, object_key: str, upload_id: str, parts: list):
        client = cls.get_s3_client()
        bucket_name = getattr(settings, 'CLOUDFLARE_R2_BUCKET_NAME', 'edtech-videos')

        if client:
            return client.complete_multipart_upload(
                Bucket=bucket_name,
                Key=object_key,
                UploadId=upload_id,
                MultipartUpload={'Parts': parts}
            )
        return {'Location': f"https://mock-r2.storage/{object_key}"}

    @classmethod
    def abort_multipart_upload(cls, object_key: str, upload_id: str):
        client = cls.get_s3_client()
        bucket_name = getattr(settings, 'CLOUDFLARE_R2_BUCKET_NAME', 'edtech-videos')

        if client:
            client.abort_multipart_upload(
                Bucket=bucket_name,
                Key=object_key,
                UploadId=upload_id
            )

    @classmethod
    def generate_signed_playback_url(cls, object_key: str, expires_in: int = 7200):
        """
        Generates short-lived presigned URL for secure student video playback.
        """
        client = cls.get_s3_client()
        bucket_name = getattr(settings, 'CLOUDFLARE_R2_BUCKET_NAME', 'edtech-videos')

        if client:
            return client.generate_presigned_url(
                'get_object',
                Params={'Bucket': bucket_name, 'Key': object_key},
                ExpiresIn=expires_in
            )
        return None
