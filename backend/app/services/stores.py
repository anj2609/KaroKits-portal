"""Store downloads (docs/store-analytics-setup.md): the Game Hub's official numbers from Google Play and the App
Store, imported every few hours into `store_days` and shown on Analytics → Store downloads.

- Google Play: the monthly install reports Play Console writes to its Cloud Storage bucket
  (stats/installs/installs_<package>_<YYYYMM>_overview.csv and _country.csv, UTF-16), read with the signed-in
  user's gcloud login (or a service account's key).
- App Store: App Store Connect's daily Sales summary report (one gzip TSV per day), read with a team API key.

Both report one or two days late and revise their latest days, so each import rewrites the recent days. Nothing
here can change an app or its store listing. Only the standard library is used (urllib, and store_keys for the
signed tokens)."""
import csv
import gzip
import io
import json
import logging
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..models import StoreDay, StoreImport
from . import store_keys

log = logging.getLogger("adforge.stores")
STORES = {"play": "Google Play", "app_store": "App Store"}
METRICS = ("downloads", "redownloads", "updates", "uninstalls", "active_devices")
APPLE_RECENT_DAYS = 5  # the App Store revises its last days; these are fetched again on every import


class StoreError(Exception):
    """A problem worth showing as it is on the page (no secrets in it)."""


# ---------- settings ----------
def missing(s: Settings, store: str) -> list[str]:
    """The settings a store still needs (empty when it can be imported)."""
    need = {"play": {"PLAY_REPORTS_BUCKET": s.play_reports_bucket, "PLAY_PACKAGE": s.play_package,
                     "PLAY_CREDENTIALS_FILE": s.play_credentials_file},
            "app_store": {"ASC_ISSUER_ID": s.asc_issuer_id, "ASC_KEY_ID": s.asc_key_id, "ASC_KEY_PATH": s.asc_key_path,
                          "ASC_VENDOR_NUMBER": s.asc_vendor_number, "ASC_APP_ID": s.asc_app_id}}[store]
    return [k for k, v in need.items() if not (v or "").strip()]


def secret_file(path: str, s: Settings) -> Path:
    """A key file named in .env. Inside Docker the key folder is mounted at STORE_SECRETS_MOUNT, so a path written for
    the server (/home/ubuntu/adforge-secrets/x) is also looked for there by its file name."""
    p = Path(path).expanduser()
    if p.is_file():
        return p
    q = Path(s.store_secrets_mount) / p.name
    if q.is_file():
        return q
    raise StoreError(f"Key file {p.name} not found (looked in {p.parent} and {s.store_secrets_mount})")


# ---------- http ----------
def _http(url: str, *, data: bytes | None = None, headers: dict | None = None, timeout: int = 60) -> tuple[int, bytes]:
    req = urllib.request.Request(url, data=data, headers=headers or {}, method="POST" if data is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def _why(body: bytes) -> str:
    """A short, safe reason from an error body (Google's error.message, Apple's errors[0].detail)."""
    try:
        j = json.loads(body)
    except ValueError:
        return body[:200].decode(errors="replace")
    e = j.get("error")
    if isinstance(e, dict):
        return str(e.get("message") or e)[:200]
    if isinstance(e, str):
        return f"{e}: {j.get('error_description', '')}"[:200]
    errs = j.get("errors")
    if isinstance(errs, list) and errs:
        return str(errs[0].get("detail") or errs[0].get("title") or errs[0])[:200]
    return str(j)[:200]


# ---------- Google Play ----------
GCS_SCOPE = "https://www.googleapis.com/auth/devstorage.read_only"


def google_token(creds: dict) -> str:
    """An access token from gcloud's application-default login (authorized_user) or a service account's key."""
    kind = creds.get("type")
    if kind == "authorized_user":
        form = {"grant_type": "refresh_token", "client_id": creds["client_id"], "client_secret": creds["client_secret"],
                "refresh_token": creds["refresh_token"]}
        url = "https://oauth2.googleapis.com/token"
    elif kind == "service_account":
        now = int(time.time())
        url = creds.get("token_uri") or "https://oauth2.googleapis.com/token"
        assertion = store_keys.rs256_jwt({"iss": creds["client_email"], "scope": GCS_SCOPE, "aud": url, "iat": now, "exp": now + 3600},
                                         creds["private_key"], creds.get("private_key_id"))
        form = {"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": assertion}
    else:
        raise StoreError(f"PLAY_CREDENTIALS_FILE is a '{kind}' file; use gcloud's application_default_credentials.json or a service account key")
    status, body = _http(url, data=urllib.parse.urlencode(form).encode(), headers={"Content-Type": "application/x-www-form-urlencoded"})
    if status != 200:
        raise StoreError(f"Google sign-in failed ({status}): {_why(body)}. Sign in again (gcloud auth application-default login) and copy the file up.")
    return json.loads(body)["access_token"]


def decode_report(raw: bytes) -> str:
    """Play's reports are UTF-16 with a byte-order mark; accept UTF-8 too."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return raw.decode("utf-16")
    return raw.decode("utf-8-sig")


def _int(v) -> int | None:
    try:
        return int(float(str(v).replace(",", "").strip()))
    except (TypeError, ValueError):
        return None


def _first(row: dict, *names: str) -> int | None:
    for n in names:
        if n in row and (v := _int(row[n])) is not None:
            return v
    return None


def play_rows(text: str) -> list[tuple[date, str, dict]]:
    """(day, country or '', counts) for each row of an installs report (overview or country)."""
    out = []
    for raw in csv.DictReader(io.StringIO(text)):
        row = {(k or "").strip().lower(): v for k, v in raw.items()}
        try:
            day = date.fromisoformat((row.get("date") or "").strip())
        except ValueError:
            continue
        # device installs, as Play Console's "Downloads" counts them (one person on two phones is two)
        counts = {"downloads": _first(row, "daily device installs", "install events", "daily user installs"),
                  "uninstalls": _first(row, "daily user uninstalls", "daily device uninstalls", "uninstall events"),
                  "updates": _first(row, "daily device upgrades", "update events"),
                  "active_devices": _first(row, "active device installs")}
        out.append((day, (row.get("country") or "").strip().upper()[:8], counts))
    return out


def _months(since: date, until: date) -> list[str]:
    out, y, m = [], since.year, since.month
    while (y, m) <= (until.year, until.month):
        out.append(f"{y}{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def fetch_play(s: Settings, today: date) -> dict[tuple[date, str], dict]:
    creds = json.loads(secret_file(s.play_credentials_file, s).read_text())
    auth = {"Authorization": f"Bearer {google_token(creds)}"}
    bucket = urllib.parse.quote(s.play_reports_bucket.strip().removeprefix("gs://").split("/")[0], safe="")
    rows: dict[tuple[date, str], dict] = {}
    found = 0
    for month in _months(today - timedelta(days=s.store_backfill_days), today):
        for dim in ("overview", "country"):
            name = f"stats/installs/installs_{s.play_package}_{month}_{dim}.csv"
            status, body = _http(f"https://storage.googleapis.com/storage/v1/b/{bucket}/o/{urllib.parse.quote(name, safe='')}?alt=media", headers=auth)
            if status == 404:
                continue
            if status in (401, 403):
                raise StoreError(f"Google Play reports refused ({status}): {_why(body)}. The signed-in account needs "
                                 "'View app information and download bulk reports' in Play Console.")
            if status != 200:
                raise StoreError(f"Google Play report {name.rsplit('/', 1)[-1]} failed ({status}): {_why(body)}")
            found += 1
            for day, country, counts in play_rows(decode_report(body)):
                if dim == "overview":
                    country = ""
                rows[(day, country)] = counts
    if not found:
        raise StoreError(f"No install reports for {s.play_package} in bucket {s.play_reports_bucket} yet "
                         "(Play writes them a day or two after the first installs)")
    return rows


# ---------- App Store ----------
FIRST = {"1", "1F", "1T", "F1"}  # first-time downloads (iPhone, universal, iPad, Mac)
REDOWNLOAD = {"3", "3F", "3T", "F3"}
UPDATE = {"7", "7F", "7T", "F7"}


def asc_token(s: Settings) -> str:
    now = int(time.time())
    pem = secret_file(s.asc_key_path, s).read_text()
    return store_keys.es256_jwt({"iss": s.asc_issuer_id.strip(), "iat": now, "exp": now + 1100, "aud": "appstoreconnect-v1"},
                                pem, s.asc_key_id.strip())


def apple_rows(text: str, app_id: str) -> dict[str, dict]:
    """Counts per country for our app from one day's Sales summary (tab-separated)."""
    out: dict[str, dict] = {}
    for raw in csv.DictReader(io.StringIO(text), delimiter="\t"):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        if row.get("apple identifier") != str(app_id).strip():
            continue
        kind, units = row.get("product type identifier", ""), _int(row.get("units")) or 0
        key = "downloads" if kind in FIRST else "redownloads" if kind in REDOWNLOAD else "updates" if kind in UPDATE else None
        if key is None:
            continue
        c = out.setdefault(row.get("country code", "").upper()[:8], {"downloads": 0, "redownloads": 0, "updates": 0})
        c[key] += units
    return out


def fetch_apple_day(s: Settings, token: str, day: date) -> dict[str, dict]:
    q = urllib.parse.urlencode({"filter[frequency]": "DAILY", "filter[reportType]": "SALES", "filter[reportSubType]": "SUMMARY",
                                "filter[vendorNumber]": s.asc_vendor_number.strip(), "filter[reportDate]": day.isoformat(),
                                "filter[version]": "1_1"})
    status, body = _http(f"https://api.appstoreconnect.apple.com/v1/salesReports?{q}",
                         headers={"Authorization": f"Bearer {token}", "Accept": "application/a-gzip"})
    if status == 404:  # "There were no sales for the date specified" (or not ready yet: fetched again later)
        return {}
    if status in (401, 403):
        raise StoreError(f"App Store Connect refused the key ({status}): {_why(body)}. Check ASC_ISSUER_ID, ASC_KEY_ID and that the key has Sales access.")
    if status != 200:
        raise StoreError(f"App Store report for {day} failed ({status}): {_why(body)}")
    raw = gzip.decompress(body) if body[:2] == b"\x1f\x8b" else body
    return apple_rows(raw.decode("utf-8-sig"), s.asc_app_id)


def fetch_apple(s: Settings, db: Session, today: date) -> dict[tuple[date, str], dict]:
    """Days not imported yet in the backfill window, plus the last few days again (Apple keeps a year)."""
    have = set(db.scalars(select(StoreDay.day).where(StoreDay.store == "app_store", StoreDay.country == "")))
    last = today - timedelta(days=1)
    first = today - timedelta(days=min(s.store_backfill_days, 365))
    token, made = asc_token(s), time.time()
    rows: dict[tuple[date, str], dict] = {}
    day = first
    while day <= last:
        if day not in have or (last - day).days < APPLE_RECENT_DAYS:
            if time.time() - made > 900:  # tokens last 20 minutes
                token, made = asc_token(s), time.time()
            countries = fetch_apple_day(s, token, day)
            for country, counts in countries.items():
                rows[(day, country)] = counts
            rows[(day, "")] = {k: sum(c[k] for c in countries.values()) for k in ("downloads", "redownloads", "updates")}
        day += timedelta(days=1)
    return rows


# ---------- saving and importing ----------
def save(db: Session, store: str, rows: dict[tuple[date, str], dict], now: datetime) -> int:
    """Replace the given days of a store (every country of each day) with these rows. Returns the number of days."""
    days = sorted({d for d, _ in rows})
    if days:
        db.execute(delete(StoreDay).where(StoreDay.store == store, StoreDay.day.in_(days)))
        db.add_all(StoreDay(store=store, day=d, country=c, imported_at=now, **{k: v.get(k) for k in METRICS})
                   for (d, c), v in rows.items())
    return len(days)


def import_store(db: Session, store: str, now: datetime) -> StoreImport:
    s = get_settings()
    rec = db.get(StoreImport, store) or StoreImport(store=store)
    rec.at = now
    try:
        if need := missing(s, store):
            raise StoreError("Not set up: add " + ", ".join(need) + " to AdForge's .env")
        rows = fetch_play(s, now.date()) if store == "play" else fetch_apple(s, db, now.date())
        n = save(db, store, rows, now)
        rec.ok, rec.message, rec.last_ok_at = True, f"{n} days imported", now
    except StoreError as e:
        rec.ok, rec.message = False, str(e)
    except Exception as e:  # noqa: BLE001  (network trouble and the like: shown on the page, tried again next time)
        log.exception("%s import failed", store)
        rec.ok, rec.message = False, f"Import failed: {type(e).__name__}: {str(e)[:200]}"
    db.merge(rec)
    db.commit()
    return rec


def import_all(db: Session, now: datetime, only_configured: bool = True) -> list[StoreImport]:
    s = get_settings()
    return [import_store(db, k, now) for k in STORES if not (only_configured and missing(s, k))]


# ---------- the report ----------
def report(db: Session, frm: date, to: date) -> dict:
    s = get_settings()
    days = [frm + timedelta(days=i) for i in range((to - frm).days + 1)]
    out = []
    for key, name in STORES.items():
        rows = db.scalars(select(StoreDay).where(StoreDay.store == key, StoreDay.day >= frm, StoreDay.day <= to)).all()
        total = {r.day: r for r in rows if r.country == ""}
        daily = [{"day": d.isoformat(), **({m: getattr(total[d], m) for m in METRICS} if d in total else {m: None for m in METRICS})} for d in days]
        sums = {m: (sum(getattr(r, m) or 0 for r in total.values()) if any(getattr(r, m) is not None for r in total.values()) else None)
                for m in ("downloads", "redownloads", "updates", "uninstalls")}
        latest = max((d for d in total), default=None)
        active = next((total[d].active_devices for d in sorted(total, reverse=True) if total[d].active_devices is not None), None)
        countries: dict[str, int] = {}
        for r in rows:
            if r.country and r.downloads:
                countries[r.country] = countries.get(r.country, 0) + r.downloads
        rec = db.get(StoreImport, key)
        out.append({
            "key": key, "name": name, "missing": missing(s, key), "configured": not missing(s, key),
            "last_import": rec and {"at": rec.at, "ok": rec.ok, "message": rec.message, "last_ok_at": rec.last_ok_at},
            "totals": sums, "active_devices": active, "latest_day": latest and latest.isoformat(), "daily": daily,
            "countries": [{"country": c, "downloads": n} for c, n in sorted(countries.items(), key=lambda x: -x[1])[:25]],
        })
    return {"from": frm.isoformat(), "to": to.isoformat(), "stores": out,
            "app": {"play_package": s.play_package, "app_store_id": s.asc_app_id}}
