"""Конфигурация приложения ForWay (единая точка для app, alembic и тестов)."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Настройки, читаемые из backend/.env (и переменных окружения)."""

    model_config = SettingsConfigDict(
        env_file='.env',
        env_file_encoding='utf-8',
        extra='ignore',
    )

    DATABASE_URL: str
    JWT_SECRET: str
    TOTP_ENC_KEY: str
    ACCESS_TOKEN_TTL: int = 900
    REFRESH_TOKEN_TTL: int = 2592000
    HEALTH_CRON: str = '0 3 * * *'
    CORS_ORIGINS: str = 'http://localhost:5173'
    # Публичный домен сайта: единая точка для вывода на свой домен.
    # Подставьте сюда свой домен (например, forway.example.com) — CORS
    # и ссылки в документации подхватятся автоматически.
    DOMAIN: str = 'localhost'

    @property
    def cors_origins_list(self) -> list[str]:
        """Список разрешённых источников CORS (CORS_ORIGINS + домен сайта)."""
        origins = [o.strip() for o in self.CORS_ORIGINS.split(',') if o.strip()]
        if self.DOMAIN and self.DOMAIN != 'localhost':
            for origin in (f'https://{self.DOMAIN}', f'http://{self.DOMAIN}'):
                if origin not in origins:
                    origins.append(origin)
        return origins


settings = Settings()
