"""Reads settings from Streamlit secrets first, then environment variables / .env.
Secret values are never displayed in the app."""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

APP_NAME = "RegulaFlow AI"
TAGLINE = "Smart Compliance. Simplified Business."
APP_VERSION = "0.1.0"


def _read(name: str, default: str = "") -> str:
    try:
        if name in st.secrets:
            return str(st.secrets[name])
    except Exception:
        pass  # no secrets.toml locally is fine
    return os.getenv(name, default)


@dataclass(frozen=True)
class Settings:
    app_env: str
    database_url: str = field(repr=False)
    groq_api_key: str = field(repr=False)
    groq_model: str = "openai/gpt-oss-120b"
    tesseract_cmd: str = ""

    @property
    def database_configured(self) -> bool:
        return bool(self.database_url)

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key)


def get_settings() -> Settings:
    return Settings(
        app_env=_read("APP_ENV", "development"),
        database_url=_read("DATABASE_URL"),
        groq_api_key=_read("GROQ_API_KEY"),
        groq_model=_read("GROQ_MODEL", "openai/gpt-oss-120b"),
        tesseract_cmd=_read("TESSERACT_CMD"),
    )