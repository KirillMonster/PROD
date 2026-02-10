from pydantic_settings import BaseSettings
from typing import Optional
from pydantic import ConfigDict

class Settings(BaseSettings):
    DB_USER: str = "postgres"
    DB_PASSWORD: str = "postgres"
    DB_HOST: str = "localhost"
    DB_PORT: int = 5432
    DB_NAME: str = "testdb"

    DATABASE_URL: Optional[str] = None

    RANDOM_SECRET: str = "CHANGE_ME_IN_PROD_SECRET_KEY_12345"

    ADMIN_EMAIL: str = "admin@mail.ru"
    ADMIN_FULLNAME: str = "Admin Admin"
    ADMIN_PASSWORD: str = "admin123"

    model_config = ConfigDict(env_file=".env", env_file_encoding="utf-8")


settings = Settings()

if not settings.DATABASE_URL:
    settings.DATABASE_URL = (
        f"postgresql+asyncpg://{settings.DB_USER}:"
        f"{settings.DB_PASSWORD}@{settings.DB_HOST}:"
        f"{settings.DB_PORT}/{settings.DB_NAME}"
    )
    print(settings.DATABASE_URL)
