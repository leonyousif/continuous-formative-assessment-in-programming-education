"""Generate local synthetic credentials without printing their values."""
from pathlib import Path
import json
import secrets

ROOT = Path(__file__).resolve().parents[1]
runtime = ROOT / "runtime"
runtime.mkdir(exist_ok=True)
path = runtime / "credentials.json"
if not path.exists():
    path.write_text(json.dumps({
        "database": secrets.token_urlsafe(28),
        "admin": "TestA1!" + secrets.token_urlsafe(20),
        "users": "TestB2!" + secrets.token_urlsafe(20),
    }, indent=2), encoding="utf-8")
values = json.loads(path.read_text(encoding="utf-8"))
(runtime / "compose.env").write_text(
    f"TASK2_DB_PASSWORD={values['database']}\n"
    f"TASK2_ADMIN_PASSWORD={values['admin']}\n"
    f"TASK2_USER_PASSWORD={values['users']}\n", encoding="utf-8")
print("Synthetic credentials ready in runtime/; values omitted.")
