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
        active_avatar_reference = db.exists().where(
            User.avatar_asset_id == UploadedImageAsset.id
        )
        candidates = UploadedImageAsset.query.filter(
            UploadedImageAsset.status.in_(("pending", "deleting")),
            UploadedImageAsset.property_id.is_(None),
            ~active_avatar_reference,
            db.or_(
                UploadedImageAsset.status == "deleting",
                UploadedImageAsset.cleanup_after <= now,
                db.and_(
                    UploadedImageAsset.cleanup_after.is_(None),
                    UploadedImageAsset.created_at <= abandoned_before,
                ),
            ),
        ).order_by(UploadedImageAsset.created_at.asc()).all()

        deleted = 0
        retry = 0
        for asset in candidates:
            # Claim pending assets in the database before making the external
            # delete call. Attach operations only accept pending/attached, so
            # a claimed asset can never be reattached while deletion is in flight.
            if asset.status == "pending":
                claimed = db.session.query(UploadedImageAsset).filter(
                    UploadedImageAsset.id == asset.id,
                    UploadedImageAsset.status == "pending",
                    UploadedImageAsset.property_id.is_(None),
                    ~db.exists().where(User.avatar_asset_id == UploadedImageAsset.id),
                ).update({"status": "deleting"}, synchronize_session=False)
                if claimed != 1:
                    db.session.rollback()
                    continue
                db.session.commit()
                db.session.expire_all()

            try:
                result = cloudinary.uploader.destroy(
                    asset.public_id,
                    resource_type="image",
                    invalidate=True,
                )
                status = result.get("result") if isinstance(result, dict) else None
                if status not in ("ok", "not found"):
                    retry += 1
                    continue

                removed = db.session.query(UploadedImageAsset).filter(
                    UploadedImageAsset.id == asset.id,
                    UploadedImageAsset.status == "deleting",
                    UploadedImageAsset.property_id.is_(None),
                    ~db.exists().where(User.avatar_asset_id == UploadedImageAsset.id),
                ).delete(synchronize_session=False)
                if removed:
                    deleted += 1
                db.session.commit()
            except Exception:
                db.session.rollback()
                current_app.logger.exception(
                    "Cloudinary cleanup failed for uploaded image asset %s", asset.id
                )
                retry += 1

        print(f"Deleted {deleted} uploaded image assets; {retry} scheduled for retry.")
