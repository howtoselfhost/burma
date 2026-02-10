"""
Image service for downloading and storing images locally.
Prevents image URL expiration issues from Facebook.
"""

from __future__ import annotations

import os
import uuid
import requests
from pathlib import Path
from typing import Optional
import mimetypes

from ..config import settings


def download_and_store_image(image_url: str, post_id: int) -> Optional[str]:
    """
    Download an image from a URL and store it locally.
    Returns the local path if successful, None otherwise.
    """
    if not image_url:
        return None
    
    try:
        # Create images directory if it doesn't exist
        instance_dir = Path(__file__).resolve().parents[2] / "instance"
        images_dir = instance_dir / "images"
        images_dir.mkdir(parents=True, exist_ok=True)
        
        # Download the image
        headers = {
            'User-Agent': settings.USER_AGENT,
            'Accept': 'image/webp,image/apng,image/*,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.9',
        }
        
        response = requests.get(image_url, headers=headers, timeout=30)
        response.raise_for_status()
        
        # Determine file extension from content type or URL
        content_type = response.headers.get('content-type', '')
        if 'jpeg' in content_type or 'jpg' in content_type:
            extension = '.jpg'
        elif 'png' in content_type:
            extension = '.png'
        elif 'gif' in content_type:
            extension = '.gif'
        elif 'webp' in content_type:
            extension = '.webp'
        else:
            # Try to get from URL
            extension = mimetypes.guess_extension(content_type) or '.jpg'
        
        # Generate unique filename
        filename = f"post_{post_id}_{uuid.uuid4().hex[:8]}{extension}"
        filepath = images_dir / filename
        
        # Save the image
        with open(filepath, 'wb') as f:
            f.write(response.content)
        
        # Return relative path
        return f"images/{filename}"
        
    except Exception as e:
        print(f"Failed to download image {image_url}: {e}")
        return None


def get_image_path(post_id: int) -> Optional[str]:
    """
    Get the local image path for a post.
    """
    instance_dir = Path(__file__).resolve().parents[2] / "instance"
    images_dir = instance_dir / "images"
    
    # Look for any image file for this post
    for file in images_dir.glob(f"post_{post_id}_*"):
        return f"images/{file.name}"
    
    return None