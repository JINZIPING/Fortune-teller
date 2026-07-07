from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    deepseek_api_key: str = Field(default="", alias="DEEPSEEK_API_KEY")
    deepseek_base_url: str = Field(default="https://api.deepseek.com", alias="DEEPSEEK_BASE_URL")
    deepseek_flash_model: str = Field(default="deepseek-v4-flash", alias="DEEPSEEK_FLASH_MODEL")
    deepseek_pro_model: str = Field(default="deepseek-v4-pro", alias="DEEPSEEK_PRO_MODEL")
    friend_access_password: str = Field(default="", alias="FRIEND_ACCESS_PASSWORD")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
