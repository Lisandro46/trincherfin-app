import os
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
for path in (ROOT, ROOT / "bot", ROOT / "services" / "mailbot"):
    sys.path.insert(0, str(path))

os.environ.setdefault("DATABASE_URL", "postgresql://test:test@localhost/test")
os.environ.setdefault("TRINCHERFIN_API_KEY", "test-api-key-with-at-least-32-characters")
os.environ.setdefault("TRINCHERFIN_SESSION_SECRET", "test-session-secret-with-at-least-32-characters")
os.environ.setdefault("BCRA_PROFILE_ENCRYPTION_KEY", "test-bcra-profile-key-with-at-least-32-characters")
os.environ.setdefault("TELEGRAM_BOT_TOKEN", "123456:test-token")
os.environ.setdefault("ALLOWED_CHAT_ID", "123456")
os.environ.setdefault("GMAIL_IMAP_USER", "test@example.com")
os.environ.setdefault("GMAIL_IMAP_PASSWORD", "test-app-password")
os.environ.setdefault("MAILBOT_DESDE", "2026-07-21")
