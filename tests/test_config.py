"""Testes da configuração centralizada."""

from app.core.config import Settings
from app.core.database import _async_url


def _settings(monkeypatch, **env):
    for var in ("LLM_API_KEY", "OPENROUTER_API_KEY", "ENVIRONMENT", "ALLOWED_ORIGINS"):
        monkeypatch.delenv(var, raising=False)
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    return Settings(_env_file=None)  # ignora o .env local: o teste controla tudo


def test_aceita_llm_api_key(monkeypatch):
    assert _settings(monkeypatch, LLM_API_KEY="k1").llm_api_key == "k1"


def test_aceita_openrouter_api_key_por_compatibilidade(monkeypatch):
    assert _settings(monkeypatch, OPENROUTER_API_KEY="k2").llm_api_key == "k2"


def test_origins_list_ignora_espacos_e_vazios(monkeypatch):
    s = _settings(monkeypatch, ALLOWED_ORIGINS=" http://a:1 , ,http://b:2 ")
    assert s.origins_list == ["http://a:1", "http://b:2"]


def test_is_development(monkeypatch):
    assert _settings(monkeypatch, ENVIRONMENT="local").is_development
    assert not _settings(monkeypatch, ENVIRONMENT="production").is_development


def test_database_url_ganha_driver_assincrono():
    assert _async_url("postgresql://u:p@h:5432/db") == "postgresql+asyncpg://u:p@h:5432/db"
    assert _async_url("postgresql+asyncpg://u:p@h/db") == "postgresql+asyncpg://u:p@h/db"
