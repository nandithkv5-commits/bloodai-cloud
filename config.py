import os

class Config:
    SECRET_KEY = os.environ.get("SECRET_KEY") or "dev_secret_key"
    DATABASE_URL = os.environ.get("DATABASE_URL") or "database.db"