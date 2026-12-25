"""PDF Merger Pro desktop application package."""

APP_NAME = "PDF Merger Pro"
APP_VERSION = "2.0.0"
APP_AUTHOR = "Gokul Charan"
APP_REPO_URL = "https://github.com/gokulsiddhu007/pdf-merger-pro"

SUPPORTED_EXTENSIONS = (".pdf", ".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff")

FILE_DIALOG_TYPES = [
    ("PDF & Images", "*.pdf *.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff"),
    ("PDF documents", "*.pdf"),
    ("Images", "*.jpg *.jpeg *.png *.bmp *.webp *.tif *.tiff"),
    ("All files", "*.*"),
]
