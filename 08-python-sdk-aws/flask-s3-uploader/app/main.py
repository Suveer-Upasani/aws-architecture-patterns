import os
from botocore.exceptions import ClientError
from dotenv import load_dotenv
from flask import Flask, abort, flash, redirect, render_template, request, url_for
from app.s3_service import S3StorageService

load_dotenv()

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "pdf", "txt", "csv"}


def is_allowed(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = os.environ.get("FLASK_SECRET_KEY", os.urandom(24))
    max_mb = int(os.environ.get("MAX_UPLOAD_MB", "10"))
    app.config["MAX_CONTENT_LENGTH"] = max_mb * 1024 * 1024

    storage = S3StorageService()

    @app.route("/", methods=["GET", "POST"])
    def index():
        if request.method == "POST":
            uploaded = request.files.get("file")
            if not uploaded or not uploaded.filename:
                flash("Select a file before uploading.", "error")
                return redirect(url_for("index"))

            if not is_allowed(uploaded.filename):
                flash("Unsupported file type.", "error")
                return redirect(url_for("index"))

            try:
                key = storage.upload_file(uploaded)
                flash(f"Uploaded successfully: {key}", "success")
            except ClientError as exc:
                flash(f"S3 upload failed ({exc.response['Error']['Code']}).", "error")

            return redirect(url_for("index"))

        try:
            files = storage.list_files()
        except ClientError:
            files = []

        return render_template("index.html", files=files, bucket=storage.bucket)

    @app.route("/download/<path:object_key>")
    def download(object_key: str):
        if not object_key.startswith("uploads/") or ".." in object_key.split("/"):
            abort(400, description="Invalid object key.")
        try:
            signed_url = storage.generate_presigned_download(object_key)
        except RuntimeError as exc:
            flash(str(exc), "error")
            return redirect(url_for("index"))
        return redirect(signed_url)

    @app.errorhandler(413)
    def file_too_large(_err):
        flash(f"File exceeds {max_mb} MB upload limit.", "error")
        return redirect(url_for("index"))

    @app.route("/health")
    def health():
        return {"status": "ok"}, 200

    return app


if __name__ == "__main__":
    create_app().run(host="0.0.0.0", port=5000, debug=False)
