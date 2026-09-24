"""Product image uploads.

The browser uploads straight to Cloudinary using a signature we generate, so image
bytes never pass through this API. That keeps uploads fast on a patchy mobile
connection and keeps large files off our own request path.
"""

from __future__ import annotations

import hashlib
import time

from app.core.config import settings
from app.core.errors import ExternalServiceError
from app.core.logging import get_logger

logger = get_logger(__name__)

ALLOWED_FORMATS = ["jpg", "jpeg", "png", "webp"]
MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB is plenty for a product photo


def build_upload_signature(folder: str = "products") -> dict[str, object]:
    """Parameters for a signed, direct-to-Cloudinary upload.

    Cloudinary signs the sorted `key=value` parameter string with the API secret;
    only the parameters included here are accepted, which is what stops the
    signature being reused for a different folder or transformation.
    """
    if not settings.cloudinary_configured:
        raise ExternalServiceError(
            "Image uploads are not set up yet. Add your Cloudinary keys to enable them.",
            code="uploads_not_configured",
        )

    timestamp = int(time.time())
    scoped_folder = f"abhinav-marketing/{folder.strip('/')}"

    to_sign = {
        "folder": scoped_folder,
        "timestamp": timestamp,
    }
    signature_base = "&".join(f"{key}={to_sign[key]}" for key in sorted(to_sign))
    signature = hashlib.sha1(
        f"{signature_base}{settings.cloudinary_api_secret}".encode()
    ).hexdigest()

    return {
        "cloud_name": settings.cloudinary_cloud_name,
        "api_key": settings.cloudinary_api_key,
        "timestamp": timestamp,
        "signature": signature,
        "folder": scoped_folder,
        "upload_url": (
            f"https://api.cloudinary.com/v1_1/{settings.cloudinary_cloud_name}/image/upload"
        ),
        "allowed_formats": ALLOWED_FORMATS,
        "max_bytes": MAX_UPLOAD_BYTES,
    }


def is_allowed_image_url(url: str | None) -> bool:
    """Sanity check on a stored image URL.

    Accepts our own local placeholders and Cloudinary URLs. Anything else is
    rejected so a stray paste cannot point product images at a third-party host.
    """
    if not url:
        return True
    if url.startswith("/"):
        return True
    return url.startswith("https://res.cloudinary.com/")
