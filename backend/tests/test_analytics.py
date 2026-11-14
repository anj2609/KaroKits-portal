"""Analytics (docs/analytics-spec.md): games and the hub post events, invalid traffic is marked and never counted, the
rollups are written at ingest, and the reports, picture tests, holdout and brand-lift polls are built from them."""
import json
from datetime import timedelta

from sqlalchemy import select

from app.config import get_settings
from app.db import SessionLocal
from app.models import AnalyticsAdHourly, AnalyticsAdReach, AnalyticsEvent, AnalyticsGameHourly, AnalyticsPlayer, AnalyticsPlayerDay, LiftAnswer
from app.services import reports
from conftest import T0, at, png
from test_brands import PARTY, PARTY_FILES, brand, register, upload

DEVICE = {"os": "android", "class": "phone", "screen": "1080x2400", "lang": "en-IN", "model": "A069"}


def ms(**kw) -> int:
    return int(at(**kw).timestamp() * 1000)


def body(events, install="inst-1", session="sess-1", device=None, flags=None):
    return {"install": install, "session": session, "sdk": "2", "game_version": "1.0.0", "device": device or DEVICE,
            "flags": flags or {"webdriver": False, "in_hub": True, "child": False}, "events": events}


def send(client, key, payload, **headers):
    return client.post(f"/api/v1/runtime/{key}/events", content=json.dumps(payload), headers={"Content-Type": "text/plain", **headers})


def setup_campaign(client, api, admin, **campaign):
    """The party game with a brand balloon running: (game, brand, brand campaign, balloon slot as the config shows it)."""
    game = register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    b = brand(client, admin)
    assert upload(client, admin, b, "balloon", png(256, 256, alpha=True)).status_code == 200
    r = client.post(f"/api/v1/admin/brands/{b['id']}/campaigns", headers=admin, json={"name": "Summer", **campaign})
    assert r.status_code == 201, r.text
    slot = next(p for p in api.runtime(game).json()["placements"] if p["asset_path"] == "balloon")
    return game, b, r.json(), slot


def ad(slot, minutes, imp=3, vimp=2, meas=3, inview=4000, sms=400.0, arm=None, **kw):
    c = slot["creative"]
    return {"e": "ad", "t": ms(minutes=minutes), "k": "balloon", "c": c["creative_id"], "cp": c["campaign_id"], "imp": imp, "vimp": vimp,
            "meas": meas, "ms": inview, "sms": sms, "arm": arm, **kw}


def pop(slot, minutes, n=1, arm=None):
    c = slot["creative"]
    return {"e": "ad_int", "t": ms(minutes=minutes), "k": "balloon", "c": c["creative_id"], "cp": c["campaign_id"], "kind": "popped", "n": n, "arm": arm}


def test_ingest_stores_events_and_upserts_every_rollup(client, api, admin):
    game, _b, bc, slot = setup_campaign(client, api, admin)
    events = [{"e": "session_start", "t": ms(minutes=-3), "load_ms": 800}, ad(slot, -2), pop(slot, -2, n=2),
              {"e": "level_start", "t": ms(minutes=-2), "level": 1},
              {"e": "level_end", "t": ms(minutes=-1), "level": 1, "result": "win", "score": 50, "dur_ms": 30000},
              {"e": "session_end", "t": ms(minutes=-1), "dur_ms": 60000, "active_ms": 50000}, {"e": "bogus", "t": ms(minutes=-1)}]
    r = send(client, "party-game", body(events))
    assert r.status_code == 202 and r.json() == {"accepted": 6, "invalid": 0, "dropped": 1}
    assert send(client, "party-game", body([ad(slot, -1, imp=1, vimp=1, inview=1000, sms=100)]), **{"X-Country": "de"}).json()["accepted"] == 1
    with SessionLocal() as db:
        h = db.scalars(select(AnalyticsAdHourly)).all()
        assert len(h) == 1 and h[0].placement_key == slot["placement_id"] and h[0].brand_campaign_id == bc["id"]
        assert (h[0].impressions, h[0].viewable, h[0].measured, h[0].inview_ms, h[0].interactions) == (4, 3, 6, 5000, {"popped": 2})
        reach = db.scalars(select(AnalyticsAdReach)).one()
        assert (reach.install, reach.impressions, reach.viewable, reach.interactions, reach.brand_campaign_id) == ("inst-1", 4, 3, 2, bc["id"])
        g = db.scalars(select(AnalyticsGameHourly)).one()
        assert (g.sessions, g.session_ms, g.active_ms, g.levels_started, g.levels_won, g.load_ms_sum, g.load_n) == (1, 60000, 50000, 1, 1, 800, 1)
        day = db.scalars(select(AnalyticsPlayerDay)).one()
        assert (day.day, day.sessions, day.active_ms) == (T0.date(), 1, 50000)
        player = db.scalars(select(AnalyticsPlayer)).one()
        assert (player.active_days, player.first_day, player.country, player.os) == (1, T0.date(), None, "android")
        # location is not recorded: neither the edge's country header nor the phone's language region
        assert {(e.country, e.country_approx) for e in db.scalars(select(AnalyticsEvent))} == {(None, False)}


def test_invalid_traffic_is_stored_with_its_reason_and_never_counted(client, api, admin):
    _game, _b, _bc, slot = setup_campaign(client, api, admin)
    cases = {
        "automation": body([ad(slot, -1)], install="i1", flags={"webdriver": True, "in_hub": True}),
        "outside_hub": body([ad(slot, -1)], install="i2", flags={"in_hub": False}),
        "emulator": body([ad(slot, -1)], install="i3", device={**DEVICE, "model": "sdk_gphone64_x86_64"}),
        "bad_screen": body([ad(slot, -1)], install="i4", device={**DEVICE, "screen": "80x120"}),
        "bad_time": body([{**ad(slot, 0), "t": ms(days=2)}], install="i5"),
        "impossible": body([{"e": "session_start", "t": ms(seconds=-10)}, ad(slot, 0, imp=1, inview=600_000)], install="i6", session="s6"),
    }
    for reason, payload in cases.items():
        r = send(client, "party-game", payload)
        assert r.status_code == 202 and r.json()["invalid"] >= 1, (reason, r.json())
    with SessionLocal() as db:
        reasons = {e.invalid for e in db.scalars(select(AnalyticsEvent)) if e.invalid}
        assert reasons == set(cases)
        h = db.scalars(select(AnalyticsAdHourly)).all()
        assert sum(x.impressions for x in h) == 0 and sum(x.invalid_impressions for x in h) == 16
        assert db.scalars(select(AnalyticsPlayer)).all() == [] or {p.install for p in db.scalars(select(AnalyticsPlayer))} == {"i6"}
    flood = [{"e": "pause", "t": ms(minutes=-1)}] * 500
    for _ in range(6):
        assert send(client, "party-game", body(flood, install="busy")).json()["invalid"] == 0
    assert send(client, "party-game", body(flood[:10], install="busy")).json() == {"accepted": 0, "invalid": 10, "dropped": 0}


def test_hub_key_unknown_apps_and_bad_bodies(client):
    r = send(client, "game-hub", body([{"e": "hub_open", "t": ms(minutes=-1)}, {"e": "game_open", "t": ms(minutes=-1), "game": "party-game",
                                                                                "from": "list"}, {"e": "session_start"}]))
    assert r.status_code == 202 and r.json() == {"accepted": 2, "invalid": 0, "dropped": 1}  # game events aren't hub events
    assert send(client, "no-such-game", body([])).status_code == 404
    assert client.post("/api/v1/runtime/game-hub/events", content="not json", headers={"Content-Type": "text/plain"}).status_code == 400
    big = client.post("/api/v1/runtime/game-hub/events", content=b"x" * (512 * 1024 + 1), headers={"Content-Type": "text/plain"})
    assert big.status_code == 413
    r = send(client, "game-hub", body([{"e": "hub_open", "t": ms(minutes=-1)}] * 501))
    assert r.json() == {"accepted": 500, "invalid": 0, "dropped": 1}
    assert client.options("/api/v1/runtime/game-hub/events").headers["Access-Control-Allow-Methods"].startswith("GET, POST")


def test_brand_campaign_report_numbers_from_a_known_event_set(client, api, admin, viewer):
    game, b, bc, slot = setup_campaign(client, api, admin, price_cpm=2.5, currency="EUR", holdout_pct=10)
    assert bc["holdout_pct"] == 10 and bc["price_cpm"] == 2.5 and bc["currency"] == "EUR"
    send(client, "party-game", body([ad(slot, -30, imp=4, vimp=3, meas=4, inview=6000, sms=600), pop(slot, -30, n=3)], install="p1", session="a"))
    send(client, "party-game", body([ad(slot, -20, imp=2, vimp=1, meas=2, inview=2000, sms=400)], install="p2", session="b"), **{"CF-IPCountry": "US"})
    send(client, "party-game", body([ad(slot, -20, imp=5, vimp=5, meas=5, inview=9000, arm="holdout")], install="p3", session="c"))  # saw the game's own
    send(client, "party-game", body([ad(slot, -10, imp=7)], install="bot", session="d", flags={"webdriver": True}))
    r = client.get(f"/api/v1/admin/analytics/brand-campaigns/{bc['id']}/report", headers=viewer)
    assert r.status_code == 200, r.text
    rep = r.json()
    assert rep["campaign"]["name"] == "Summer" and rep["campaign"]["brand"] == b["name"] and rep["campaign"]["games"] == 1
    s = rep["summary"]
    assert (s["impressions"], s["viewable"], s["reach"], s["interactions"]) == (6, 4, 2, 3)
    assert s["viewable_rate"] == round(4 / 6, 4) and s["measured_rate"] == 1.0 and s["avg_inview_s"] == round(8 / 6, 2)
    assert s["frequency"] == 3.0 and s["interaction_rate"] == 0.5 and s["avg_screen_share"] == 0.125
    assert s["invalid_rate"] == round(7 / (11 + 7), 4)  # every arm's impressions, holdout included, against the invalid ones
    today = next(d for d in rep["daily"] if d["day"] == T0.date().isoformat())
    assert today == {"day": T0.date().isoformat(), "impressions": 6, "viewable": 4, "interactions": 3, "reach": 2}
    assert next(h for h in rep["by_hour_of_day"] if h["hour"] == 11) == {"hour": 11, "impressions": 6, "viewable": 4}
    assert rep["by_game"][0]["app_key"] == "party-game" and rep["by_game"][0]["reach"] == 2
    assert rep["by_object"][0]["asset_kind"] == "balloon" and rep["by_object"][0]["impressions"] == 6
    assert rep["by_picture"][0]["creative_id"] == slot["creative"]["creative_id"] and rep["by_picture"][0]["url"]
    assert rep["by_slot"][0]["placement_key"] == slot["placement_id"] and rep["interactions_by_kind"] == [{"kind": "popped", "n": 3}]
    assert {c.get("country") for c in rep["by_country"]} <= {None}
    assert rep["by_device"][0] == {"device_class": "phone", "os": "android", "reach": 2, "impressions": 6, "viewable": 4}
    assert rep["quality"]["invalid_impressions"] == 7 and rep["quality"]["by_reason"] == [{"reason": "automation", "n": 7}]
    assert rep["economics"]["cost"] == round(6 / 1000 * 2.5, 2) and rep["economics"]["currency"] == "EUR"
    assert rep["lift"]["holdout_pct"] == 10 and rep["benchmarks"] and rep["method"]
    brand_rep = client.get(f"/api/v1/admin/analytics/brands/{b['id']}/report", headers=viewer).json()
    assert brand_rep["summary"]["impressions"] == 6 and brand_rep["campaign"]["campaigns"][0]["id"] == bc["id"]


def test_small_groups_are_hidden(client, api, admin, viewer, monkeypatch):
    _game, _b, bc, slot = setup_campaign(client, api, admin)
    send(client, "party-game", body([ad(slot, -5)], install="only-one"))
    monkeypatch.setattr(get_settings(), "analytics_min_group", 2)
    rep = client.get(f"/api/v1/admin/analytics/brand-campaigns/{bc['id']}/report", headers=viewer).json()
    assert rep["by_device"] == [{"hidden": True}]
    assert rep["by_game"] == [{"app_key": "party-game", "name": "Party Game", "hidden": True}]
    monkeypatch.setattr(get_settings(), "analytics_min_group", 1)
    rep = client.get(f"/api/v1/admin/analytics/brand-campaigns/{bc['id']}/report", headers=viewer).json()
    assert rep["by_device"][0]["device_class"] == "phone"


def test_games_game_and_audience_reports(client, api, admin, viewer):
    register(client, api, admin, "party-game", PARTY, PARTY_FILES)
    yesterday = -24 * 60
    for inst, back in (("p1", True), ("p2", False)):
        send(client, "game-hub", body([{"e": "hub_open", "t": ms(minutes=yesterday)}, {"e": "game_open", "t": ms(minutes=yesterday + 1), "game": "party-game"},
                                       {"e": "game_close", "t": ms(minutes=yesterday + 5), "game": "party-game", "dur_ms": 240000},
                                       {"e": "hub_close", "t": ms(minutes=yesterday + 6), "dur_ms": 360000}], install=inst, session=f"h-{inst}"))
        send(client, "party-game", body([{"e": "session_start", "t": ms(minutes=yesterday + 1), "load_ms": 1000 if back else 3000},
                                         {"e": "screen", "t": ms(minutes=yesterday + 1), "name": "Play"},
                                         {"e": "perf", "t": ms(minutes=yesterday + 2), "fps": 60 if back else 30},
                                         {"e": "error", "t": ms(minutes=yesterday + 2), "msg": "TypeError: x is undefined"},
                                         {"e": "level_start", "t": ms(minutes=yesterday + 2), "level": 1},
                                         {"e": "level_end", "t": ms(minutes=yesterday + 3), "level": 1, "result": "win" if back else "lose", "dur_ms": 60000},
                                         {"e": "run_end", "t": ms(minutes=yesterday + 4), "score": 100 if back else 50, "dur_ms": 120000},
                                         {"e": "session_end", "t": ms(minutes=yesterday + 5), "dur_ms": 240000, "active_ms": 180000}],
                                        install=inst, session=f"g-{inst}"))
    send(client, "game-hub", body([{"e": "hub_open", "t": ms(minutes=-5)}], install="p1", session="h-p1-2"))
    send(client, "party-game", body([{"e": "session_start", "t": ms(minutes=-4)}], install="p1", session="g-p1-2"))

    g = client.get("/api/v1/admin/analytics/games", headers=viewer).json()
    hub = g["hub"]
    assert hub["mau"] == 2 and hub["sessions"] == 3 and hub["retention"]["d1"] == 0.5
    assert [d["n"] for d in hub["dau"][-2:]] == [2, 1] and hub["new_players"][-2]["n"] == 2
    assert hub["game_opens"] == [{"app_key": "party-game", "name": "Party Game", "opens": 2, "players": 2, "avg_minutes": 4.0}]
    row = g["games"][0]
    assert (row["app_key"], row["players"], row["sessions"], row["d1"], row["levels_won_rate"], row["fps"]) == ("party-game", 2, 3, 0.5, 0.5, 45.0)

    d = client.get("/api/v1/admin/analytics/games/party-game", headers=viewer).json()
    assert d["audience"]["mau"] == 2
    assert d["engagement"]["screens"] == [{"name": "Play", "views": 2}] and d["engagement"]["sessions"] == 3
    assert d["retention"]["d1"] == 0.5 and d["retention"]["cohorts"][0]["players"] == 2
    lv = d["progress"]["levels"][0]
    assert (lv["level"], lv["started"], lv["won"], lv["lost"], lv["win_rate"], lv["avg_s"]) == ("1", 2, 1, 1, 0.5, 60.0)
    assert (d["progress"]["runs"], d["progress"]["best_score"], d["progress"]["avg_score"]) == (2, 100, 75.0)
    assert d["health"]["load_ms_p50"] == 2000 and d["health"]["top_errors"] == [{"msg": "TypeError: x is undefined", "n": 2}]
    assert d["health"]["fps_avg"] == 45.0

    a = client.get("/api/v1/admin/analytics/audience", headers=viewer).json()
    assert (a["players_30d"], a["mau"], a["games"], a["since"]) == (2, 2, 1, (T0 - timedelta(days=1)).date().isoformat())
    assert a["game_themes"] == ["party"] and a["retention"]["d1"] == 0.5 and a["devices"][0]["players"] == 2
    assert client.get("/api/v1/admin/analytics/games?from=2030-01-05&to=2030-01-01", headers=viewer).status_code == 422


def test_a_picture_test_adds_picture_b_to_the_runtime_config(client, api, admin, editor):
    game, b, _bc, slot = setup_campaign(client, api, admin)
    a_id = slot["creative"]["creative_id"]
    assert slot["creative"]["ab"] is None and slot["creative"]["holdout"] is None
    r = client.post(f"/api/v1/admin/brands/{b['id']}/tests", headers=editor, data={"kind": "balloon"},
                    files={"file": ("b.png", png(256, 256, color=(20, 90, 200), alpha=True), "image/png")})
    assert r.status_code == 201, r.text
    test = r.json()
    assert test["creative_a"] == a_id and test["status"] == "running"
    ab = next(p for p in api.runtime(game).json()["placements"] if p["asset_path"] == "balloon")["creative"]["ab"]
    assert ab["test_id"] == test["test_id"] and ab["split"] == 0.5 and ab["b"]["creative_id"] == test["creative_b"] and ab["b"]["url"]
    again = client.post(f"/api/v1/admin/brands/{b['id']}/tests", headers=editor, data={"kind": "balloon"},
                        files={"file": ("b.png", png(256, 256, alpha=True), "image/png")})
    assert again.status_code == 409
    assert client.get(f"/api/v1/admin/brands/{b['id']}/tests", headers=editor).json()[0]["id"] == test["id"]
    assert client.post(f"/api/v1/admin/creative-tests/{test['id']}/stop", headers=editor).json()["status"] == "stopped"
    assert next(p for p in api.runtime(game).json()["placements"] if p["asset_path"] == "balloon")["creative"]["ab"] is None


def test_holdout_is_in_the_runtime_config(client, api, admin, editor):
    game, _b, bc, slot = setup_campaign(client, api, admin, holdout_pct=10)
    assert slot["creative"]["holdout"] == {"bc": bc["id"], "pct": 10}
    r = client.patch(f"/api/v1/admin/brand-campaigns/{bc['id']}", headers=editor, json={"holdout_pct": 0, "budget": 100})
    assert r.status_code == 200 and r.json()["holdout_pct"] == 0 and r.json()["budget"] == 100
    assert next(p for p in api.runtime(game).json()["placements"] if p["asset_path"] == "balloon")["creative"]["holdout"] is None
    assert client.patch(f"/api/v1/admin/brand-campaigns/{bc['id']}", headers=editor, json={"holdout_pct": 60}).status_code == 422


def test_brand_lift_poll_flow(client, api, admin, editor, viewer):
    _game, _b, bc, slot = setup_campaign(client, api, admin, holdout_pct=20)
    r = client.post(f"/api/v1/admin/brand-campaigns/{bc['id']}/polls", headers=editor,
                    json={"question": "Which drink have you seen lately?", "options": ["FizzCo", "Other", "None"], "brand_option": 0})
    assert r.status_code == 201, r.text
    poll = r.json()["id"]
    assert client.post(f"/api/v1/admin/brand-campaigns/{bc['id']}/polls", headers=editor,
                       json={"question": "Bad option", "options": ["a", "b"], "brand_option": 5}).status_code == 422
    assert client.get("/api/v1/runtime/game-hub/poll?install=seen").json() == {"poll": None}  # not exposed yet
    send(client, "party-game", body([ad(slot, -5)], install="seen", session="x"))
    send(client, "party-game", body([ad(slot, -5, arm="holdout")], install="held", session="y"))
    asked = client.get("/api/v1/runtime/game-hub/poll?install=seen").json()
    assert asked == {"poll": poll, "question": "Which drink have you seen lately?", "options": ["FizzCo", "Other", "None"]}
    assert client.get("/api/v1/runtime/game-hub/poll?install=held").json()["poll"] == poll  # held-out players are asked too
    send(client, "game-hub", body([{"e": "poll_answer", "t": ms(minutes=-1), "poll": poll, "answer": 0, "arm": "a"}], install="seen", session="h1"))
    send(client, "game-hub", body([{"e": "poll_answer", "t": ms(minutes=-1), "poll": poll, "answer": 1, "arm": "holdout"}], install="held", session="h2"))
    assert client.get("/api/v1/runtime/game-hub/poll?install=seen").json() == {"poll": None}  # answered: never again
    with SessionLocal() as db:
        assert {(a.install, a.arm, a.answer) for a in db.scalars(select(LiftAnswer))} == {("seen", "exposed", 0), ("held", "holdout", 1)}
    lift = client.get(f"/api/v1/admin/analytics/brand-campaigns/{bc['id']}/report", headers=viewer).json()["lift"]
    assert lift["exposed"] == {"answers": 1, "brand_share": 1.0} and lift["holdout"] == {"answers": 1, "brand_share": 0.0}
    assert lift["lift_pts"] == 100.0 and lift["verdict"].startswith("Not enough data yet")
    assert client.get(f"/api/v1/admin/brand-campaigns/{bc['id']}/polls", headers=viewer).json()[0]["answers"] == 2


def test_picture_test_winner_rule():
    arm = lambda v, i: {"viewable": v, "impressions": v, "interactions": i}  # noqa: E731
    assert reports.test_verdict(arm(500, 50), arm(500, 100), [], [])["winner"] == "b"
    small = reports.test_verdict(arm(99, 5), arm(99, 60), [], [])
    assert small["winner"] is None and small["verdict"].startswith("Not enough data yet")
    same = reports.test_verdict(arm(500, 50), arm(500, 52), [1.0, 1.2, 0.8] * 50, [1.0, 1.1, 0.9] * 50)
    assert same["winner"] is None and same["p_interaction"] > 0.05
    longer = reports.test_verdict(arm(500, 50), arm(500, 50), [1.0, 1.2, 0.8] * 50, [3.0, 3.2, 2.8] * 50)
    assert longer["winner"] == "b" and longer["p_inview"] < 0.05
    # textbook values: z = 1.96 -> p = 0.05; Welch with t = 0 -> p = 1
    assert abs(reports.two_prop_p(60, 100, 46.14, 100) - 0.05) < 0.01
    assert reports.welch_p([1, 2, 3], [1, 2, 3]) == 1.0
    assert abs(reports.betainc(2, 3, 0.4) - 0.5248) < 1e-4


def test_pruning_keeps_90_days_of_events_and_400_of_player_days():
    from app.services.analytics import prune
    with SessionLocal() as db:
        for days in (10, 91):
            db.add(AnalyticsEvent(at=T0 - timedelta(days=days), received_at=T0, app="game-hub", event="hub_open", props={}))
        for days in (10, 401):
            db.add(AnalyticsPlayerDay(app="game-hub", day=(T0 - timedelta(days=days)).date(), install="p", sessions=1, active_ms=0))
        db.commit()
        assert prune(db, T0) == {"events": 1, "player_days": 1}
        assert len(db.scalars(select(AnalyticsEvent)).all()) == 1 and len(db.scalars(select(AnalyticsPlayerDay)).all()) == 1


def test_a_part_of_a_piece_adds_time_but_is_not_a_new_appearance(client, api, admin):
    """A sliced lantern's halves are the same branded lantern after the cut: their time counts, their appearances don't."""
    game, _b, bc, slot = setup_campaign(client, api, admin)
    with SessionLocal() as db:  # make the cup a "part" for this test, as a lantern half is
        from app.models import Placement
        cup = db.scalar(select(Placement).where(Placement.application_id == game["id"], Placement.asset_path == "cup"))
        cup.part = "left_half"
        db.commit()
    half = {**ad(slot, -2, imp=4, vimp=1, meas=4, inview=3000), "k": "cup"}
    r = send(client, "party-game", body([ad(slot, -2), half]))
    assert r.status_code == 202 and r.json()["invalid"] == 0
    with SessionLocal() as db:
        rows = {x.placement_key: x for x in db.scalars(select(AnalyticsAdHourly))}
        assert rows["sprite.cup"].impressions == 0 and rows["sprite.cup"].viewable == 0 and rows["sprite.cup"].inview_ms == 3000
        assert rows["sprite.balloon"].impressions == 3
        reach = db.scalar(select(AnalyticsAdReach))
        assert reach.impressions == 3
        raw = db.scalars(select(AnalyticsEvent).where(AnalyticsEvent.event == "ad")).all()
        assert any(e.props.get("part_imp") == 4 and e.props.get("imp") == 0 for e in raw)
