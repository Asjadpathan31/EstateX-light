from flask import Blueprint, current_app, jsonify, request
from flask_jwt_extended import get_jwt_identity, jwt_required

from . import db, limiter
from .models import UploadedImageAsset

upload_bp = Blueprint("uploads", __name__)

MAX_IMAGE_BYTES = 5 * 1024 * 1024
ALLOWED_IMAGE_TYPES = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "image/webp": (b"RIFF",),
}


def _image_type(data):
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    return None


@upload_bp.route("/image", methods=["POST"])
@jwt_required()
@limiter.limit("20 per hour")
def upload_image():
    # Avoid reading/processing large bodies and reject unsupported content.
    if not current_app.config.get("CLOUDINARY_CLOUD_NAME") or not current_app.config.get("CLOUDINARY_API_KEY") or not current_app.config.get("CLOUDINARY_API_SECRET"):
        return jsonify({"message": "Image uploads are not configured yet"}), 503

    uploaded = request.files.get("image")
    if uploaded is None or not uploaded.filename:
        return jsonify({"message": "Choose an image file"}), 400

    data = uploaded.stream.read(MAX_IMAGE_BYTES + 1)
    if not data or len(data) > MAX_IMAGE_BYTES:
        return jsonify({"message": "Image must be between 1 byte and 5 MB"}), 400

    purpose = request.form.get("purpose", "property")
    if purpose not in ("property", "avatar"):
        return jsonify({"message": "Image purpose must be property or avatar"}), 400

    detected_type = _image_type(data)
    if detected_type not in ALLOWED_IMAGE_TYPES or uploaded.mimetype not in ALLOWED_IMAGE_TYPES:
        return jsonify({"message": "Only JPEG, PNG, and WebP images are accepted"}), 400
    if detected_type != uploaded.mimetype:
        return jsonify({"message": "Image content does not match its declared file type"}), 400

    try:
        import cloudinary
        import cloudinary.uploader

        cloudinary.config(
            cloud_name=current_app.config["CLOUDINARY_CLOUD_NAME"],
            api_key=current_app.config["CLOUDINARY_API_KEY"],
            api_secret=current_app.config["CLOUDINARY_API_SECRET"],
            secure=True,
        )
        uploaded.stream.seek(0)
        result = cloudinary.uploader.upload(
            uploaded.stream,
            resource_type="image",
            folder="estatex/profile-images" if purpose == "avatar" else "estatex/property-images",
            allowed_formats=["jpg", "jpeg", "png", "webp"],
            overwrite=False,
            unique_filename=True,
            use_filename=False,
            transformation=[
                {"width": 2000, "height": 2000, "crop": "limit"},
                {"quality": "auto", "fetch_format": "auto"},
            ],
        )
    except Exception:
        current_app.logger.exception("Cloudinary image upload failed")
        return jsonify({"message": "Image upload failed. Please try again."}), 502

    if not isinstance(result, dict):
        current_app.logger.error("Cloudinary returned a non-object image result")
        return jsonify({"message": "Image provider returned an invalid response"}), 502

    secure_url = result.get("secure_url")
    public_id = result.get("public_id")
    if (
        not isinstance(secure_url, str)
        or not secure_url.startswith("https://")
        or not isinstance(public_id, str)
        or not public_id.strip()
    ):
        # The provider may have stored the object even when its response is
        # incomplete or malformed. Remove it when a usable public ID exists so
        # failed registrations do not leave untracked billable media behind.
        if isinstance(public_id, str) and public_id.strip():
            try:
                cloudinary.uploader.destroy(
                    public_id,
                    resource_type="image",
                    invalidate=True,
                )
            except Exception:
                current_app.logger.exception(
                    "Could not clean up Cloudinary asset after an invalid provider response"
                )
        current_app.logger.error("Cloudinary returned an invalid image result")
        return jsonify({"message": "Image provider returned an invalid response"}), 502

    asset = UploadedImageAsset(
        owner_id=int(get_jwt_identity()),
        public_id=public_id,
        secure_url=secure_url,
        status="pending",
        purpose=purpose,
    )
    db.session.add(asset)
    try:
        db.session.commit()
    except Exception:
        db.session.rollback()
        try:
            cloudinary.uploader.destroy(public_id, resource_type="image")
        except Exception:
            current_app.logger.exception("Could not clean up Cloudinary asset after database failure")
        current_app.logger.exception("Could not persist uploaded image ownership")
        return jsonify({"message": "Image upload could not be registered. Please try again."}), 500

    return jsonify({
        "message": "Image uploaded",
        "image": {
            "asset_id": asset.id,
            "url": secure_url,
            "public_id": public_id,
            "width": result.get("width"),
            "height": result.get("height"),
            "format": result.get("format"),
            "bytes": result.get("bytes"),
        },
    }), 201
