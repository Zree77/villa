from .settings import *
import os
ALLOWED_HOSTS = ["*"]
DATABASES["default"]["NAME"] = "/data/db.sqlite3"
MEDIA_ROOT = "/data/media"
