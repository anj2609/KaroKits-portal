"""Store downloads (services/stores.py): reading Google Play's and the App Store's reports, saving and showing them."""
import base64
import gzip
import json
from datetime import date

import pytest

from app import clock
from app.config import get_settings
from app.db import SessionLocal
from app.models import StoreDay
from app.services import store_keys, stores

# a throwaway P-256 key made for this test only
TEST_KEY = """-----BEGIN PRIVATE KEY-----
MIIBeQIBADCCAQMGByqGSM49AgEwgfcCAQEwLAYHKoZIzj0BAQIhAP////8AAAAB
AAAAAAAAAAAAAAAA////////////////MFsEIP////8AAAABAAAAAAAAAAAAAAAA
///////////////8BCBaxjXYqjqT57PrvVV2mIa8ZR0GsMxTsPY7zjw+J9JgSwMV
AMSdNgiG5wSTamZ44ROdJreBn36QBEEEaxfR8uEsQkf4vOblY6RA8ncDfYEt6zOg
9KE5RdiYwpZP40Li/hp/m47n60p8D54WK84zV2sxXs7LtkBoN79R9QIhAP////8A
AAAA//////////+85vqtpxeehPO5ysL8YyVRAgEBBG0wawIBAQQghG4U1VgFeuEt
iBEsCaPEdQZUVaEL80NbVkPkBvPypQyhRANCAARNFHFIGcVKTzYnuzpUsCdG8pcM
TL+WlMUZ0qSo5KNrFi+92wBFpKLj3lWR0nekP020TmG8O6q2YXwGXFAqLWhC
-----END PRIVATE KEY-----"""

PLAY_OVERVIEW = ("Date,Package Name,Daily Device Installs,Daily Device Uninstalls,Daily Device Upgrades,Total User Installs,"
                 "Daily User Installs,Daily User Uninstalls,Active Device Installs,Install events,Update events,Uninstall events\n"
                 "2029-12-30,com.gamehub.game_hub,12,1,0,40,10,2,35,12,0,1\n"
                 "2029-12-31,com.gamehub.game_hub,7,0,3,47,7,0,41,7,3,0\n").encode("utf-16")
PLAY_COUNTRY = ("Date,Package Name,Country,Daily User Installs,Daily User Uninstalls,Active Device Installs\n"
                "2029-12-30,com.gamehub.game_hub,IN,8,2,30\n2029-12-30,com.gamehub.game_hub,US,2,0,5\n"
                "2029-12-31,com.gamehub.game_hub,IN,7,0,41\n").encode("utf-16")
APPLE_HEAD = "Provider\tProvider Country\tSKU\tDeveloper\tTitle\tVersion\tProduct Type Identifier\tUnits\tDeveloper Proceeds\tBegin Date\tEnd Date\tCustomer Currency\tCountry Code\tCurrency of Proceeds\tApple Identifier\n"


def _apple(rows):
    return gzip.compress((APPLE_HEAD + "".join(f"APPLE\tUS\tgh\tPS\tGame Hub\t1.0\t{t}\t{u}\t0\t\t\tINR\t{c}\tINR\t{app}\n" for t, u, c, app in rows)).encode())


@pytest.fixture
def configured(monkeypatch, tmp_path):
    s = get_settings()
    creds = tmp_path / "gcloud_adc.json"
    creds.write_text(json.dumps({"type": "authorized_user", "client_id": "c", "client_secret": "s", "refresh_token": "r"}))
    key = tmp_path / "AuthKey_TEST123.p8"
    key.write_text(TEST_KEY)
    for k, v in {"play_reports_bucket": "pubsite_prod_rev_1", "play_credentials_file": str(creds), "asc_issuer_id": "iss",
                 "asc_key_id": "TEST123", "asc_key_path": str(key), "asc_vendor_number": "89123456", "store_backfill_days": 3}.items():
        monkeypatch.setattr(s, k, v)
    return s


def test_es256_token_verifies_and_carries_apple_claims(configured):
    tok = stores.asc_token(configured)
    head, claims, sig = tok.split(".")
    pad = lambda x: base64.urlsafe_b64decode(x + "=" * (-len(x) % 4))
    assert json.loads(pad(head)) == {"alg": "ES256", "kid": "TEST123", "typ": "JWT"}
    c = json.loads(pad(claims))
    assert c["iss"] == "iss" and c["aud"] == "appstoreconnect-v1" and c["exp"] - c["iat"] <= 1200
    d = store_keys.ec_private_key(TEST_KEY)
    assert store_keys.es256_verify(f"{head}.{claims}".encode(), pad(sig), store_keys.public_point(d))


def test_play_report_is_read_in_utf16_counting_devices_like_play_console():
    rows = stores.play_rows(stores.decode_report(PLAY_OVERVIEW))
    assert rows[0] == (date(2029, 12, 30), "", {"downloads": 12, "uninstalls": 2, "updates": 0, "active_devices": 35})


def test_apple_counts_only_our_app_by_kind():
    text = gzip.decompress(_apple([("1", 5, "IN", "6838253810"), ("3", 2, "IN", "6838253810"), ("7", 9, "US", "6838253810"),
                                   ("1", 50, "IN", "999")])).decode()
    assert stores.apple_rows(text, "6838253810") == {"IN": {"downloads": 5, "redownloads": 2, "updates": 0},
                                                     "US": {"downloads": 0, "redownloads": 0, "updates": 9}}


def test_import_both_stores_and_report(configured, monkeypatch, client, viewer, editor):
    calls = []

    def fake_http(url, *, data=None, headers=None, timeout=60):
        calls.append(url)
        if url.startswith("https://oauth2.googleapis.com/token"):
            return 200, b'{"access_token": "at"}'
        if "storage.googleapis.com" in url:
            assert headers["Authorization"] == "Bearer at"
            if "202912_overview" in url:
                return 200, PLAY_OVERVIEW
            if "202912_country" in url:
                return 200, PLAY_COUNTRY
            return 404, b'{"error": {"message": "No such object"}}'
        if "salesReports" in url:
            assert headers["Authorization"].startswith("Bearer ")
            if "2029-12-31" in url:
                return 200, _apple([("1", 4, "IN", "6838253810"), ("3", 1, "US", "6838253810")])
            return 404, b'{"errors": [{"detail": "There were no sales for the date specified."}]}'
        raise AssertionError(url)

    monkeypatch.setattr(stores, "_http", fake_http)
    r = client.post("/api/v1/admin/analytics/stores/import", headers=editor)
    assert r.status_code == 200, r.text
    assert {x["store"]: x["ok"] for x in r.json()} == {"play": True, "app_store": True}, r.json()

    rep = client.get("/api/v1/admin/analytics/stores?from=2029-12-29&to=2029-12-31", headers=viewer).json()
    play, apple = rep["stores"]
    assert play["totals"]["downloads"] == 19 and play["totals"]["uninstalls"] == 2 and play["active_devices"] == 41
    assert [d["downloads"] for d in play["daily"]] == [None, 12, 7]
    assert play["countries"][0] == {"country": "IN", "downloads": 15}
    assert apple["totals"]["downloads"] == 4 and apple["totals"]["redownloads"] == 1 and apple["totals"]["uninstalls"] is None
    assert [d["downloads"] for d in apple["daily"]] == [0, 0, 4]  # a day with no sales is a real 0
    assert apple["last_import"]["ok"] and apple["configured"]

    # a second import rewrites the days instead of adding to them
    client.post("/api/v1/admin/analytics/stores/import", headers=editor)
    with SessionLocal() as db:
        assert db.query(StoreDay).filter_by(store="play", day=date(2029, 12, 30), country="").count() == 1


def test_missing_settings_are_named_and_viewers_cannot_import(client, viewer, editor, monkeypatch):
    monkeypatch.setattr(get_settings(), "play_reports_bucket", "")
    assert client.post("/api/v1/admin/analytics/stores/import", headers=viewer).status_code == 403
    res = {x["store"]: x for x in client.post("/api/v1/admin/analytics/stores/import", headers=editor).json()}
    assert not res["play"]["ok"] and "PLAY_REPORTS_BUCKET" in res["play"]["message"]
    rep = client.get("/api/v1/admin/analytics/stores", headers=viewer).json()
    assert "PLAY_REPORTS_BUCKET" in rep["stores"][0]["missing"] and not rep["stores"][0]["configured"]


def test_refused_google_access_says_what_to_fix(configured, monkeypatch):
    monkeypatch.setattr(stores, "_http", lambda url, **k: (200, b'{"access_token": "at"}') if "oauth2" in url else (403, b'{"error": {"message": "denied"}}'))
    with SessionLocal() as db:
        rec = stores.import_store(db, "play", clock.now())
    assert not rec.ok and "download bulk reports" in rec.message


def test_key_file_is_found_in_the_mounted_folder(tmp_path, monkeypatch):
    s = get_settings()
    (tmp_path / "AuthKey_X.p8").write_text("k")
    monkeypatch.setattr(s, "store_secrets_mount", str(tmp_path))
    assert stores.secret_file("/home/ubuntu/adforge-secrets/AuthKey_X.p8", s) == tmp_path / "AuthKey_X.p8"
    with pytest.raises(stores.StoreError):
        stores.secret_file("/nowhere/AuthKey_Y.p8", s)
