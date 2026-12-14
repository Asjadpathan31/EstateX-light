from datetime import datetime, timedelta

from flask import current_app

from . import db


def register_uploaded_image_cleanup(app):
    """Register a safe, retryable CLI cleanup for expired unassociated Cloudinary uploads."""

    @app.cli.command("cleanup-uploaded-images")
    def cleanup_uploaded_images():
        """Delete abandoned or detached Cloudinary images older than 24 hours."""
        from .models import UploadedImageAsset, User

        cloud_name = current_app.config.get("CLOUDINARY_CLOUD_NAME")
        api_key = current_app.config.get("CLOUDINARY_API_KEY")
        api_secret = current_app.config.get("CLOUDINARY_API_SECRET")
        if not all((cloud_name, api_key, api_secret)):
            raise RuntimeError("Cloudinary credentials are required to clean up uploaded images.")

        import cloudinary
        import cloudinary.uploader

        cloudinary.config(
            cloud_name=cloud_name,
            api_key=api_key,
            api_secret=api_secret,
            secure=True,
        )
        now = datetime.utcnow()
        abandoned_before = now - timedelta(hours=24)
        # A stale status must never override a live association. Protect both
        # property links and the user's active avatar foreign-key reference.
        active_avatar_reference = db.exists().where(
            User.avatar_asset_id == UploadedImageAsset.id
        )
        candidates = UploadedImageAsset.query.filter(
            UploadedImageAsset.status == "pending",
            UploadedImageAsset.property_id.is_(None),
            ~active_avatar_reference,
            db.or_(
                UploadedImageAsset.cleanup_after <= now,
                db.and_(
                    UploadedImageAsset.cleanup_after.is_(None),
                    UploadedImageAsset.created_at <= abandoned_before,
                ),
            ),
        ).order_by(UploadedImageAsset.created_at.asc()).limit(100).all()

        deleted = 0
        retry = 0
        for asset in candidates:
            try:
                result = cloudinary.uploader.destroy(
                    asset.public_id,
                    resource_type="image",
                    invalidate=True,
                )
                status = result.get("result") if isinstance(result, dict) else None
                if status not in ("ok", "not found"):
                    asset.cleanup_after = now + timedelta(hours=1)
                    retry += 1
                    continue
                db.session.delete(asset)
                deleted += 1
            except Exception:
                current_app.logger.exception(
                    "Cloudinary cleanup failed for uploaded image asset %s", asset.id
                )
                asset.cleanup_after = now + timedelta(hours=1)
                retry += 1

        db.session.commit()
        print(f"Deleted {deleted} uploaded image assets; {retry} scheduled for retry.")
