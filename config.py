import os

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'dev-secret-key-change-in-production'
    UPLOAD_FOLDER = 'uploads/videos'
    THUMBNAIL_FOLDER = 'uploads/thumbnails'
    MAX_CONTENT_LENGTH = 2 * 1024 * 1024 * 1024  # 2GB
    ALLOWED_EXTENSIONS = {'mp4', 'mov', 'avi', 'mkv', 'webm'}
    DATABASE = 'database/videos.db'
    # IPv6相关配置
    PREFER_IPV6 = True