"""S3 Storage backend for book persistence."""

import json
import logging
import os
from typing import Optional
import boto3
from botocore.exceptions import ClientError

logger = logging.getLogger(__name__)


class S3Storage:
    """
    S3-backed storage for books and metadata.
    
    Provides persistent storage that survives container restarts.
    """
    
    def __init__(
        self,
        bucket_name: str,
        prefix: str = "books",
        region_name: str = "us-east-1"
    ):
        """
        Initialize S3 storage.
        
        Args:
            bucket_name: S3 bucket name
            prefix: Key prefix for all objects (default: "books")
            region_name: AWS region (default: us-east-1)
        """
        self.bucket_name = bucket_name
        self.prefix = prefix
        self.region_name = region_name
        self._client = None
    
    @property
    def client(self):
        """Lazy initialization of S3 client."""
        if self._client is None:
            self._client = boto3.client('s3', region_name=self.region_name)
        return self._client
    
    def _get_content_key(self, book_id: str, is_pdf: bool = False) -> str:
        """Get S3 key for book content."""
        ext = ".pdf.txt" if is_pdf else ".txt"
        return f"{self.prefix}/content/{book_id}{ext}"
    
    def _get_metadata_key(self, book_id: str) -> str:
        """Get S3 key for book metadata."""
        return f"{self.prefix}/metadata/{book_id}.json"
    
    def save_content(self, book_id: str, content: str, is_pdf: bool = False) -> bool:
        """
        Save book content to S3.
        
        Args:
            book_id: Book ID
            content: Book content text
            is_pdf: Whether this is from a PDF file
        
        Returns:
            True if successful, False otherwise
        """
        try:
            key = self._get_content_key(book_id, is_pdf)
            self.client.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=content.encode('utf-8'),
                ContentType='text/plain; charset=utf-8'
            )
            logger.info(f"Saved content to S3: {key}")
            return True
        except ClientError as e:
            logger.error(f"Failed to save content to S3: {e}")
            return False
    
    def save_metadata(self, book_id: str, metadata: dict) -> bool:
        """
        Save book metadata to S3.
        
        Args:
            book_id: Book ID
            metadata: Metadata dictionary
        
        Returns:
            True if successful, False otherwise
        """
        try:
            key = self._get_metadata_key(book_id)
            self.client.put_object(
                Bucket=self.bucket_name,
                Key=key,
                Body=json.dumps(metadata, indent=2).encode('utf-8'),
                ContentType='application/json'
            )
            logger.info(f"Saved metadata to S3: {key}")
            return True
        except ClientError as e:
            logger.error(f"Failed to save metadata to S3: {e}")
            return False
    
    def load_content(self, book_id: str, is_pdf: bool = False) -> Optional[str]:
        """
        Load book content from S3.
        
        Args:
            book_id: Book ID
            is_pdf: Whether this is from a PDF file
        
        Returns:
            Content string or None if not found
        """
        try:
            key = self._get_content_key(book_id, is_pdf)
            response = self.client.get_object(Bucket=self.bucket_name, Key=key)
            content = response['Body'].read().decode('utf-8')
            logger.info(f"Loaded content from S3: {key}")
            return content
        except ClientError as e:
            if e.response['Error']['Code'] == 'NoSuchKey':
                # Try the other extension
                try:
                    alt_key = self._get_content_key(book_id, not is_pdf)
                    response = self.client.get_object(Bucket=self.bucket_name, Key=alt_key)
                    content = response['Body'].read().decode('utf-8')
                    logger.info(f"Loaded content from S3 (alt): {alt_key}")
                    return content
                except ClientError:
                    pass
            logger.warning(f"Content not found in S3: {book_id}")
            return None
    
    def load_metadata(self, book_id: str) -> Optional[dict]:
        """
        Load book metadata from S3.
        
        Args:
            book_id: Book ID
        
        Returns:
            Metadata dictionary or None if not found
        """
        try:
            key = self._get_metadata_key(book_id)
            response = self.client.get_object(Bucket=self.bucket_name, Key=key)
            metadata = json.loads(response['Body'].read().decode('utf-8'))
            logger.info(f"Loaded metadata from S3: {key}")
            return metadata
        except ClientError as e:
            if e.response['Error']['Code'] != 'NoSuchKey':
                logger.error(f"Failed to load metadata from S3: {e}")
            return None
    
    def delete_book(self, book_id: str, is_pdf: bool = False) -> bool:
        """
        Delete book content and metadata from S3.
        
        Args:
            book_id: Book ID
            is_pdf: Whether this is from a PDF file
        
        Returns:
            True if any objects were deleted
        """
        deleted = False
        
        # Delete content (try both extensions)
        for pdf_flag in [True, False]:
            try:
                key = self._get_content_key(book_id, pdf_flag)
                self.client.delete_object(Bucket=self.bucket_name, Key=key)
                deleted = True
                logger.info(f"Deleted content from S3: {key}")
            except ClientError:
                pass
        
        # Delete metadata
        try:
            key = self._get_metadata_key(book_id)
            self.client.delete_object(Bucket=self.bucket_name, Key=key)
            deleted = True
            logger.info(f"Deleted metadata from S3: {key}")
        except ClientError:
            pass
        
        return deleted
    
    def list_books(self) -> list:
        """
        List all book IDs in S3.
        
        Returns:
            List of book IDs
        """
        try:
            book_ids = set()
            paginator = self.client.get_paginator('list_objects_v2')
            
            for page in paginator.paginate(
                Bucket=self.bucket_name,
                Prefix=f"{self.prefix}/metadata/"
            ):
                for obj in page.get('Contents', []):
                    key = obj['Key']
                    # Extract book ID from key like "books/metadata/uuid.json"
                    if key.endswith('.json'):
                        book_id = key.split('/')[-1].replace('.json', '')
                        book_ids.add(book_id)
            
            logger.info(f"Found {len(book_ids)} books in S3")
            return list(book_ids)
        except ClientError as e:
            logger.error(f"Failed to list books from S3: {e}")
            return []
