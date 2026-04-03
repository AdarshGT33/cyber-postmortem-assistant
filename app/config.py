import os

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
OLLAMA_MODEL    = os.getenv("OLLAMA_MODEL", "gemma3:4b")
DB_PATH         = os.getenv("DB_PATH", "data/postmortems.db")
EXPORTS_DIR     = os.getenv("EXPORTS_DIR", "exports")