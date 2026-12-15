import os
import sys
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    """All configuration comes from the environment (or a .env file). See .env.example."""

    model_config = SettingsConfigDict(env_file=(ROOT / ".env", ROOT / "backend" / ".env"), extra="ignore")

    # "production" makes AdForge refuse to start with a test secret, the test admin password or no https address
    # (production_problems below); anything else is a development setup on one computer.
    environment: str = "development"
    database_url: str = "postgresql+psycopg://postgres@localhost:5432/adforge"
    secret_key: str = "change-me-in-production"
    jwt_ttl_minutes: int = 480
    admin_email: str = "admin@adforge.local"
    admin_password: str = "adforge-admin"

    storage_backend: str = "local"
    storage_path: str = str(ROOT / "storage")
    # STORAGE_BACKEND=s3: the bucket, a folder inside it, and its region (AWS access comes from the server, not here)
    s3_bucket: str = ""
    s3_prefix: str = "adforge"
    s3_region: str = ""
    public_base_url: str | None = None  # used in asset URLs; defaults to the request's own origin
    cors_origins: str = "http://localhost:3000"

    max_upload_bytes: int = 8 * 1024 * 1024
    max_scan_bytes: int = 300 * 1024 * 1024  # an app's project zip (source and assets, not build output)
    # AdForge's app files, added to an app by "Download app ready for ads" (the folder developers would otherwise copy)
    adforge_sdk_path: str = str(ROOT / "flutter_demo" / "lib" / "adforge")
    max_image_side: int = 4096
    min_image_side: int = 16

    rate_limit_runtime_per_min: int = 120
    rate_limit_login_per_min: int = 10
    reconcile_interval_seconds: int = 15
    runtime_ttl_seconds: int = 60
    # Apps identify themselves by application ID alone. Turn on to also require each app's runtime key (X-AdForge-Key).
    runtime_require_key: bool = False
    runtime_long_poll_seconds: int = 25  # how long a waiting app's request may be held open for an instant change
    runtime_max_stale_seconds: int = 6 * 3600  # an app that can't reach AdForge for this long stops showing ads
    # analytics: a report row about fewer players than this is shown as {"hidden": true}, so nobody can be singled out
    analytics_min_group: int = 50
    analytics_prune_interval_seconds: int = 6 * 3600

    # Store downloads (docs/store-analytics-setup.md): the Game Hub's official numbers, read once in a while from
    # Google Play's reports bucket and App Store Connect's sales reports. Both read-only; leave empty to skip a store.
    play_reports_bucket: str = ""
    play_package: str = "com.gamehub.game_hub"
    play_credentials_file: str = ""  # gcloud's application_default_credentials.json (or a service account's key)
    asc_issuer_id: str = ""
    asc_key_id: str = ""
    asc_key_path: str = ""  # the AuthKey_<id>.p8 file
    asc_vendor_number: str = ""
    asc_app_id: str = "6838253810"
    # where docker-compose mounts the key folder (STORE_SECRETS_DIR); a key file is also looked for here by its name
    store_secrets_mount: str = "/run/store-secrets"
    store_import_interval_seconds: int = 6 * 3600
    store_backfill_days: int = 90

    # game idea research (docs/ideas-spec.md): the studio folder the Claude run works in, where runs are written,
    # our games list, the Claude command line, and a contact for the research User-Agent (polite fetching)
    studio_path: str = str(ROOT / "studio")
    research_path: str = str(ROOT / "studio" / "research")
    games_json_path: str = str(ROOT.parent / "games" / "game-hub" / "games.json")
    claude_bin: str = "claude"
    research_model: str = "sonnet"
    # the studio's game builds (docs/studio-spec.md): the model the lead runs on (the gameplay, art and UI agents use
    # the same one; "sonnet" uses much less of a Claude plan's limits than "opus"), where the games are made, and the
    # AdForge address the ship step registers the game with (it logs in as admin_email / admin_password)
    studio_model: str = "opus"
    games_root: str = str(ROOT.parent / "games" / "games")
    studio_api_url: str = "http://localhost:8000"
    research_contact: str = ""
    # Node.js for the Google Play collector (backend/tools/gplay, a maintained scraping library)
    node_bin: str = "node"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()


_TEST_SECRETS = {"change-me-in-production", "change-me-to-a-long-random-string-of-32-plus-characters"}
_TEST_PASSWORDS = {"adforge-admin", "change-me"}


def production_problems(s: Settings) -> list[str]:
    """Why these settings are not safe on the internet (empty when they are): a known or short secret key (anyone
    could forge an admin login with it), the test admin password, and image addresses that are not https (phones
    refuse plain http)."""
    problems = []
    if s.secret_key in _TEST_SECRETS or len(s.secret_key) < 32:
        problems.append("SECRET_KEY is a test value or shorter than 32 characters")
    if s.admin_password in _TEST_PASSWORDS or len(s.admin_password) < 12:
        problems.append("ADMIN_PASSWORD is a test value or shorter than 12 characters")
    if not (s.public_base_url or "").startswith("https://"):
        problems.append("PUBLIC_BASE_URL is not the server's https:// address")
    return problems


def venv_python() -> Path:
    """The backend's own Python (its .venv, which has Pillow), on Windows or elsewhere; without a .venv (the studio
    container, docker-compose.studio.yml), the Python running AdForge, which has the same packages."""
    venv = ROOT / "backend" / ".venv"
    py = venv / "Scripts" / "python.exe" if os.name == "nt" else venv / "bin" / "python"
    return py if py.exists() else Path(sys.executable)


def studio_env() -> dict[str, str]:
    """Where the studio's Claude runs find things (studio/.claude/scripts/paths.mjs reads the same names): AdForge,
    the games, the Game Hub and the Python for the art and research scripts. Forward slashes on every system."""
    s = get_settings()
    return {k: str(v).replace("\\", "/") for k, v in {
        "ADFORGE_ROOT": ROOT, "GAMES_ROOT": s.games_root, "HUB_ROOT": Path(s.games_json_path).parent,
        "ADFORGE_PYTHON": venv_python()}.items()}
