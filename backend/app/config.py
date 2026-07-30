"""应用配置 — pydantic-settings 管理环境变量"""

from pathlib import Path
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # DeepSeek API
    deepseek_api_key: str = "sk-placeholder"
    deepseek_base_url: str = "https://api.deepseek.com"
    deepseek_model: str = "deepseek-chat"

    # 数据库
    db_path: str = "data/rapidfire.db"

    # 服务
    host: str = "0.0.0.0"
    port: int = 8000

    # LLM 调用参数
    llm_timeout: int = 60
    llm_max_retries: int = 3
    llm_temperature: float = 0.7

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @property
    def db_abs_path(self) -> Path:
        """返回数据库文件的绝对路径（相对于 backend/ 目录）"""
        p = Path(self.db_path)
        if not p.is_absolute():
            p = Path(__file__).resolve().parent.parent / p
        return p

    @property
    def questions_path(self) -> Path:
        """题库 JSON 文件路径"""
        return Path(__file__).resolve().parent.parent / "data" / "questions.json"


settings = Settings()
