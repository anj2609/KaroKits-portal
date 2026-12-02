"""Game idea research (docs/ideas-spec.md): checks, score, derived chart signals, the cleaning rules, mechanics checks,
pairwise judging, finish end to end, the run button and own ideas. No network: sources are faked (the Google Play Node
script's output too), the Claude process is mocked."""
import json
from datetime import date, datetime, timedelta, timezone

import pytest

from app.config import ROOT, get_settings, venv_python
from app.db import SessionLocal
from app.models import GameIdea, ResearchChartRank, ResearchRun
from app.services.research import (brief as brief_svc, checks as chk, collectors, jobs, mechanics as mech, pairwise, runs, scoring,
                                   signals as sig, vocab)
from app.services.research.fetch import FetchError, Fetcher
from app.services.research.text import cosine

KINDS = {"balloon": {"key": "balloon", "name": "Balloon", "role": "play_piece", "universal": True},
         "coin": {"key": "coin", "name": "Coin", "role": "reward", "universal": True},
         "banner": {"key": "banner", "name": "Banner", "role": "surface", "universal": True},
         "poster": {"key": "poster", "name": "Poster", "role": "surface", "universal": True},
         "sign_plate": {"key": "sign_plate", "name": "Sign plate", "role": "surface", "universal": True},
         "floor_logo": {"key": "floor_logo", "name": "Floor logo", "role": "surface", "universal": True},
         "drink_can": {"key": "drink_can", "name": "Drink can", "role": "prop", "universal": False},
         "cup": {"key": "cup", "name": "Cup / mug", "role": "prop", "universal": False}}

SIGNALS = [
    {"id": "s1", "source": "chart_young", "url": "https://apps.apple.com/us/app/id1", "title": "Bottle Sorter Deluxe",
     "text": "Games · released 2026-10-02 · #3 Puzzle US (new, free) · sort coloured water between bottles until each holds one colour",
     "meta": {"country": "us", "countries": ["us", "gb", "de"], "app_id": "1", "spread": 3, "spread_total": 3}},
    {"id": "s2", "source": "chart_climber", "url": "https://apps.apple.com/us/app/id2", "title": "Crate Tower Mania",
     "text": "Games · #12 Casual GB (up 30, free) · stack falling crates as high as you can, perfect drops grow the tower",
     "meta": {"country": "gb", "countries": ["gb", "in"], "app_id": "2"}},
    {"id": "s3", "source": "news", "url": "https://news.example/article", "title": "Hybrid casual sorting games keep rising",
     "text": "Sort puzzles with short sessions keep climbing the charts in 2026", "meta": {}},
    {"id": "s4", "source": "apple_reviews", "url": "https://apps.apple.com/us/app/id1?see-all=reviews", "title": "Review of Bottle Sorter Deluxe (2★)",
     "text": "Too many ads after every level, I quit", "meta": {"stars": 2, "app_id": "1"}},
    {"id": "s5", "source": "reddit", "url": "https://reddit.example/post", "title": "What casual games are you playing this week?",
     "text": "Anything with a one thumb stacking loop is my bus game", "meta": {}},
]
MECHANICS = {"m1": {"id": "m1", "verb": "sort", "seen_in": ["s1", "s3"]}, "m2": {"id": "m2", "verb": "stack", "seen_in": ["s2", "s5"]}}


def idea(**kw) -> dict:
    base = {"title": "Fizz Party", "pitch": "Send rising party balloons to the shelf of their colour before the ceiling fills.",
            "fun": "a whole shelf fills with one colour and pops in a burst",
            "replay": "each level adds a new drift pattern and a faster ceiling to beat",
            "fantasy": "you are the party planner dressing each summer party venue with balloons in its colours",
            "purpose": "every venue you finish joins your planner's book and unlocks bigger parties to dress",
            "usp": "missed balloons drift and swap places, so a miss changes the board instead of just costing time",
            "idle": "the balloons pile up under the ceiling and the level is lost in about ten seconds",
            "mechanic_id": "m1", "core_verb": "sort", "twist": "balloons drift and swap places when you miss",
            "theme": "summer party", "player_action": "one thumb: tap a balloon to send it to its shelf", "run_ends": "when the ceiling fills",
            "mode": "levels", "session_seconds": 60, "look": "bright flat pastel", "themes": ["party", "summer"],
            "ad_objects": [{"asset_kind": "balloon", "role_in_play": "the piece you sort", "why_brandable": "logo on the balloon"},
                           {"asset_kind": "coin", "role_in_play": "reward per level", "why_brandable": "brand mark"},
                           {"asset_kind": "drink_can", "role_in_play": "power-up that freezes the drift", "why_brandable": "a real can"},
                           {"asset_kind": "banner", "role_in_play": "party banner over the shelves", "why_brandable": "a printed banner"}],
            "why_now": [{"signal_id": "s1", "quote": "sort coloured water between bottles"},
                        {"signal_id": "s3", "quote": "Sort puzzles with short sessions"}],
            "similar_games": [{"signal_id": "s1", "what_players_complain_about": "too many ads", "complaint_signal_ids": ["s4"]}],
            "self_scores": {"hook": 4, "feel": 4, "depth": 3, "reasons": "clear goal; satisfying pop; colours add depth"},
            "build_effort": "low"}
    base.update(kw)
    return base


@pytest.fixture
def ctx():
    return chk.Context.make(SIGNALS, KINDS, [{"id": "pop-rush", "title": "Pop Rush", "description": "Pop balloons before they fly away."}], MECHANICS)


def sctx(mechanics=MECHANICS, signals=SIGNALS, judged=None):
    return scoring.ScoreContext(mechanics=mechanics, signals={s["id"]: s for s in signals}, kinds=KINDS,
                                judged=judged or scoring.Judged(note="self-score used: no pairwise judgements"))


ALL_CHECKS = {"schema", "evidence", "objects", "format", "idle", "original", "distinct", "family_cap", "policy"}


# ---------- checks ----------
def test_a_good_idea_passes_every_check(ctx):
    c = chk.checks(idea(), ctx)
    assert set(c) == ALL_CHECKS
    assert all(v["ok"] for v in c.values()), c


def test_schema_names_missing_and_mistyped_fields(ctx):
    bad = idea(session_seconds="sixty", self_scores={"hook": 9, "feel": 3, "depth": 3})
    del bad["twist"]
    c = chk.checks(bad, ctx)["schema"]
    assert not c["ok"] and "twist" in c["reason"] and "session_seconds" in c["reason"] and "self_scores.hook" in c["reason"]


@pytest.mark.parametrize("why, needle", [
    ([{"signal_id": "s1", "quote": "sort coloured water between bottles"}], "at least 2"),
    ([{"signal_id": "s1", "quote": "sort coloured water"}, {"signal_id": "nope", "quote": "x"}], "not in this run"),
    ([{"signal_id": "s1", "quote": "sort coloured water between bottles"}, {"signal_id": "s3", "quote": "words nobody ever wrote here"}], "is not in signal s3"),
    ([{"signal_id": "s1", "quote": "sort coloured water between bottles"}, {"signal_id": "s1", "quote": "sort coloured water"}], "one page"),
])
def test_evidence(ctx, why, needle):
    c = chk.check_evidence(idea(why_now=why), ctx)
    assert not c["ok"] and needle in c["reason"]


def test_evidence_quotes_are_normalised(ctx):
    why = [{"signal_id": "s1", "quote": "  SORT coloured   water between BOTTLES"}, {"signal_id": "s2", "quote": "Stack falling crates as high"}]
    assert chk.check_evidence(idea(why_now=why, theme="crate stacking party"), ctx)["ok"]


def test_fix17_quotes_of_three_words_count_if_they_are_about_the_idea(ctx):
    three = [{"signal_id": "s1", "quote": "sort coloured water"}, {"signal_id": "s3", "quote": "Sort puzzles with"}]
    assert chk.check_evidence(idea(why_now=three), ctx)["ok"]
    two = [{"signal_id": "s1", "quote": "sort coloured"}, {"signal_id": "s3", "quote": "Sort puzzles with short sessions"}]
    r = chk.check_evidence(idea(why_now=two), ctx)
    assert not r["ok"] and "too short" in r["reason"]
    # a real quote that says nothing about the idea's action, theme or objects fails
    off = [{"signal_id": "s1", "quote": "until each holds one colour"}, {"signal_id": "s3", "quote": "Sort puzzles with short sessions"}]
    r = chk.check_evidence(idea(why_now=off), ctx)
    assert not r["ok"] and "says nothing about this idea" in r["reason"]
    # synonyms count: "arrange" is the sort action
    sigs = SIGNALS + [{"id": "s9", "source": "chart_young", "url": "https://x/9", "title": "Shelfy", "text": "arrange the goods neatly"}]
    c2 = chk.Context.make(sigs, KINDS, [], MECHANICS)
    assert chk.check_evidence(idea(why_now=[{"signal_id": "s9", "quote": "arrange the goods"}, three[1]]), c2)["ok"]


def test_objects(ctx):
    assert "not in the catalogue" in chk.check_objects(idea(ad_objects=[{"asset_kind": "spaceship"}] * 4), ctx)["reason"]
    three = idea(ad_objects=idea()["ad_objects"][:3])
    assert "at least 4" in chk.check_objects(three, ctx)["reason"]
    none_universal = idea(ad_objects=[{"asset_kind": "drink_can", "role_in_play": "a"}, {"asset_kind": "cup", "role_in_play": "b"},
                                      {"asset_kind": "drink_can", "role_in_play": "c"}])
    assert "universal" in chk.check_objects(none_universal, ctx)["reason"]
    bg = idea(ad_objects=idea()["ad_objects"][:3] + [{"asset_kind": "poster", "role_in_play": "the background of every level"}])
    assert "background" in chk.check_objects(bg, ctx)["reason"]


def test_fix12_objects_need_a_play_piece_not_only_surfaces(ctx):
    surfaces = idea(ad_objects=[{"asset_kind": k, "role_in_play": "in the scene"} for k in ("banner", "poster", "sign_plate", "floor_logo")])
    r = chk.check_objects(surfaces, ctx)
    assert not r["ok"] and "object you play with" in r["reason"]
    ok = chk.check_objects(idea(), ctx)
    assert ok["ok"] and "2 you play with" in ok["reason"]


NEW_OK = {"name": "Sticker", "key": "sticker", "size": "piece", "shape": "round", "role": "play_piece", "universal": True,
          "why_brandable": "any logo fits a round sticker"}


def test_fix13_new_objects_count_and_are_checked(ctx):
    three_plus_new = idea(ad_objects=idea()["ad_objects"][1:], new_objects=[NEW_OK])  # coin, can, banner + a new play piece
    r = chk.check_objects(three_plus_new, ctx)
    assert r["ok"] and "1 new" in r["reason"], r
    inline = idea(ad_objects=idea()["ad_objects"][1:] + [{**NEW_OK, "new": True, "asset_kind": "sticker"}])
    assert chk.check_objects(inline, ctx)["ok"] and chk.check_schema(inline)["ok"]
    for bad, needle in (({"name": "Sky backdrop", "key": "sky_backdrop"}, "background"),
                        ({"name": "Magnet", "key": "magnet"}, "functional item"),
                        ({"name": "Soda can", "key": "soda_can"}, "use the existing key 'drink_can'"),
                        ({"name": "Coffee mug", "key": "coffee_mug"}, "use the existing key 'cup'"),
                        ({"name": "Balloon", "key": "balloon"}, "use the existing key 'balloon'"),
                        ({"size": "huge"}, "size must be")):
        r = chk.check_objects(idea(ad_objects=idea()["ad_objects"][1:], new_objects=[{**NEW_OK, **bad}]), ctx)
        assert not r["ok"] and needle in r["reason"], (bad, r)
    # a functional-looking object that is a product is fine
    assert chk.check_new_object({**chk.raw_new_objects({"new_objects": [{**NEW_OK, "name": "Energy drink bottle bomb", "key": "energy_bomb"}]})[0]},
                                {}) is None


def test_format(ctx):
    r = chk.check_format(idea(session_seconds=300, player_action="tilt the phone", mode="story"))
    assert not r["ok"] and "30-120" in r["reason"] and "one thumb" in r["reason"] and "levels or endless" in r["reason"]


def test_original_rejects_chart_names_and_near_copies(ctx):
    assert "Bottle Sorter Deluxe" in chk.check_original(idea(title="Bottle Sorter Deluxe 2"), ctx)["reason"]
    copy = idea(pitch="sort coloured water between bottles until each holds one colour", twist="sort coloured water between bottles",
                title="Water", theme="bottles", look="water", player_action="tap bottles to sort coloured water", run_ends="each holds one colour")
    r = chk.check_original(copy, ctx)
    assert not r["ok"] and "too close" in r["reason"]
    assert chk.check_original(idea(), ctx)["ok"]


def test_policy(ctx):
    assert "gambling" in chk.check_policy(idea(twist="spin the slot machine for a loot box"))["reason"]
    assert "children" in chk.check_policy(idea(theme="for kids and toddlers"))["reason"]


@pytest.mark.parametrize("field, value, needle", [("theme", "baby nursery", "children"), ("theme", "preschool fun", "children"),
                                                  ("pitch", "Help the school kids find lunch.", "children"),
                                                  ("twist", "smash a village to grow", "violence"), ("pitch", "Kill the invaders, blood everywhere.", "violence")])
def test_fix16_policy_child_themes_and_graphic_violence(field, value, needle):
    r = chk.check_policy(idea(**{field: value}))
    assert not r["ok"] and needle in r["reason"]
    assert chk.check_policy(idea(title="Killer Combo"))["ok"]  # whole words only


def test_distinct_keeps_the_higher_scored_one():
    a, b, c = idea(title="A"), idea(title="B"), idea(title="Other", pitch="Run along rooftops and slide under lasers.",
                                                     core_verb="run", twist="gravity flips", theme="neon city", player_action="swipe",
                                                     run_ends="on a hit", look="neon")
    out = chk.distinct([a, b, c], [50, 60, 40])
    assert out[1]["ok"] and not out[0]["ok"] and "'B'" in out[0]["reason"] and out[2]["ok"]


def test_fix14_at_most_three_ideas_per_family():
    fams = ["sort", "sort", "sort", "sort", "stack", "sort"]
    out = chk.family_cap(fams, [90, 80, 70, 60, 50, 95], [True, True, True, True, True, False])
    assert [o["ok"] for o in out] == [True, True, True, False, True, True]
    assert "too many ideas of the same kind" in out[3]["reason"]
    assert "fails another check" in out[5]["reason"]  # a failing idea takes no place


def test_fix15_known_games_are_a_note_never_a_failure(ctx):
    suika = idea(title="Melon Drop", pitch="Drop fruit into a jar; two of the same merge into a bigger one.", core_verb="merge",
                 player_action="one thumb: tap to drop a fruit", twist="the jar tilts every ten drops")
    note = chk.known_game_note(suika)
    assert note == "Plays like Suika (Watermelon Game); twist: the jar tilts every ten drops"
    assert chk.known_game_note(idea()) is None
    c = chk.checks(suika, ctx)
    assert set(c) == ALL_CHECKS  # no "known" check
    assert chk.known_game_note(idea(pitch="Swipe to slice fruit thrown in the air.", player_action="swipe to slice")).startswith("Plays like Fruit Ninja")


def test_cosine():
    assert cosine("stack the falling crates", "stack the falling crates") == pytest.approx(1.0)
    assert cosine("stack crates", "pour water") == 0.0


# ---------- score ----------
def test_score_breakdown_shape_and_parts():
    total, b = scoring.score(idea(), sctx(), 0)
    assert list(b) == ["rising", "hook", "feel", "session_depth", "brands", "buildable", "fresh"]
    for part in b.values():
        assert set(part) == {"points", "max", "label", "note"} and 0 <= part["points"] <= part["max"]  # no "ai" flags
    assert sum(p["max"] for p in b.values()) == 100
    assert total == pytest.approx(sum(p["points"] for p in b.values()), abs=0.2)
    assert b["hook"]["points"] == 12 and b["feel"]["points"] == 8 and b["buildable"]["points"] == 10
    assert "self-score" in b["hook"]["note"]  # no judgements: the note says it is the agent's self-score
    assert (b["rising"]["max"], b["session_depth"]["max"], b["brands"]["max"]) == (25, 15, 15)
    assert b["rising"]["points"] > 0
    _, hi = scoring.score(idea(build_effort="high"), sctx(), 0)
    assert hi["buildable"]["points"] == 2


def test_fix5_brands_score_has_no_demand():
    b = scoring.brands(idea(), KINDS)
    assert b["label"] == "Brand objects" and "brand pictures" not in b["note"] and "ready" not in b["note"]
    assert b["points"] == pytest.approx(6 + 4.5 + 4.5 * 3 / 4, abs=0.1)  # 4 objects, half you play with, 3 of 4 universal
    with_new = scoring.brands(idea(new_objects=[NEW_OK]), KINDS)
    assert with_new["points"] > b["points"] and "1 new" in with_new["note"]


def _chart(id_, source, store="apple", stage="established", rising=False, spread=1, title=None, text="sort the shelves", **meta):
    return {"id": id_, "source": source, "url": f"https://x/{id_}", "title": title or f"Game {id_}", "text": text,
            "meta": {"store": store, "stage": stage, "rising": rising, "spread": spread, "spread_total": spread, **meta}}


def test_fix20_rising_counts_young_new_climbing_across_both_stores():
    young = [_chart("a1", "chart_young", "apple", "young", True, 10), _chart("p1", "chart_young", "play", "young", True, 12),
             _chart("p2", "play_chart", "play", "recent", True, 4)]
    old = [_chart(f"e{i}", "apple_chart", spread=30) for i in range(3)]
    m_young = {"m1": {"id": "m1", "verb": "sort", "seen_in": [s["id"] for s in young]}}
    m_old = {"m1": {"id": "m1", "verb": "sort", "seen_in": [s["id"] for s in old]}}
    hot = scoring.rising(idea(), sctx(m_young, young))
    cold = scoring.rising(idea(), sctx(m_old, old))
    assert hot["points"] > cold["points"] * 3 and "App Store and Google Play" in hot["note"] and "3 established" in cold["note"]
    web = [_chart(f"w{i}", "web_itch") for i in range(20)]
    web_only = scoring.rising(idea(), sctx({"m1": {"id": "m1", "verb": "sort", "seen_in": [s["id"] for s in web]}}, web))
    assert web_only["points"] <= scoring.WEB_ONLY_CAP and web_only["note"].startswith("unproven")


def test_fix19_fresh_from_how_crowded_the_family_is():
    few = [_chart(f"a{i}", "apple_chart") for i in range(2)]
    many = [_chart(f"a{i}", "apple_chart") for i in range(40)]
    none = [_chart("x", "apple_chart", text="run and jump over walls")]
    assert scoring.fresh(idea(), sctx(MECHANICS, few))["points"] == 10
    crowded = scoring.fresh(idea(), sctx(MECHANICS, many))
    assert crowded["points"] < 5 and "crowded" in crowded["note"]
    empty = scoring.fresh(idea(), sctx(MECHANICS, none))
    assert empty["points"] == 3 and "unproven" in empty["note"]
    theme_only = idea(twist="summer party theme")
    minus = scoring.fresh(theme_only, sctx(MECHANICS, few), known_note="Plays like Stack; twist: summer party theme")
    assert minus["points"] == 10 - scoring.KNOWN_THEME_ONLY and "plays like stack" in minus["note"]
    assert scoring.fresh(idea(), sctx(MECHANICS, few), known_note="Plays like Stack; twist: x")["points"] == 10  # a real twist


def test_judged_criteria_give_the_runs_best_idea_full_marks():
    games = [(0, 1), (0, 2), (1, 2)]  # idea 0 beats both, idea 1 beats 2
    st = pairwise.strengths(games)
    by = {c: {i: {"strength": s, "wins": sum(w == i for w, _ in games), "games": 2} for i, s in st.items()} for c in pairwise.CRITERIA}
    sc = sctx(judged=scoring.Judged(by=by, note="pairwise", used=True))
    assert st[0] < 0.95  # the raw strength of an unbeaten idea never reaches 1
    best = scoring.score(idea(), sc, 0)[1]
    assert best["hook"]["points"] == 15 and best["feel"]["points"] == 10 and "100% of the run's best" in best["hook"]["note"]
    mid = scoring.score(idea(), sc, 1)[1]
    assert 0 < mid["hook"]["points"] < 15


def test_similar_games_come_from_the_ideas_own_mechanic():
    from app.services.research import similar
    games = [_chart("y1", "chart_young", stage="young", rising=True, spread=9, title="Young Sorter"),
             _chart("o1", "apple_chart", spread=40, title="Old Sorter"),
             _chart("y2", "chart_new", stage="new", rising=True, spread=3, title="New Sorter"),
             _chart("y3", "chart_young", stage="young", rising=True, spread=20, title="Young Sorter"),  # same game, other store
             _chart("x1", "apple_chart", title="Racing Cars", text="drive fast round the track")]
    m_ = {"m1": {"id": "m1", "verb": "sort", "seen_in": ["y1", "o1", "y2", "y3"]}}
    i = idea(similar_games=[{"signal_id": "x1", "what_players_complain_about": "ads"},  # plays nothing like it: dropped
                            {"signal_id": "o1", "what_players_complain_about": "slow"}])
    similar.pick([i], m_, games)
    got = [g["signal_id"] for g in i["similar_games"]]
    assert got == ["o1", "y3", "y2"]  # the agent's valid pick kept, then rising games, one per game name
    assert all(g["why_similar"] == "same mechanic: sort" for g in i["similar_games"])
    no_mech = idea(mechanic_id="zz", core_verb="zzz", similar_games=[{"signal_id": "x1"}])
    similar.pick([no_mech], m_, games)
    assert [g["signal_id"] for g in no_mech["similar_games"]] == ["x1"]  # nothing known about it: left as cited


def test_top5_takes_one_idea_per_mechanic_family():
    ideas = [idea(core_verb=v) for v in ("sort", "sort", "stack", "pop", "slice", "merge", "run")]
    assert scoring.top5(ideas, [90, 85, 80, 70, 60, 50, 40], [True] * 7) == [0, 2, 3, 4, 5]  # no family: by core verb
    assert scoring.top5(ideas, [90, 85, 80, 70, 60, 50, 40], [False, True, True, True, True, True, True]) == [1, 2, 3, 4, 5]
    mech_ = {"m1": {"id": "m1", "family": "tap pieces out in order"}, "m2": {"id": "m2", "family": "Tap pieces out in order"},
             "m3": {"id": "m3", "family": "sort by colour"}}
    two = [idea(core_verb="untangle-arrows", mechanic_id="m1"), idea(core_verb="clear-jam", mechanic_id="m2"),
           idea(core_verb="sort", mechanic_id="m3")]
    assert scoring.top5(two, [80, 79, 70], [True] * 3, mechanics=mech_) == [0, 2]


# ---------- pairwise ----------
def test_fix18_pairs_are_balanced_and_seeded():
    p1 = pairwise.make_pairs(list(range(10)), "run-1")
    assert p1 == pairwise.make_pairs(list(range(10)), "run-1") and p1 != pairwise.make_pairs(list(range(10)), "run-2")
    per = {i: sum(i in p for p in p1) for i in range(10)}
    assert set(per.values()) == {6} and len(p1) == 30 and all(a != b for a, b in p1)
    small = pairwise.make_pairs([3, 5, 9], "r")
    assert len(small) == 3 and pairwise.make_pairs([1], "r") == []


def test_fix18_strengths_and_judging():
    prs = [{"id": "p1", "a": 0, "b": 1}, {"id": "p2", "a": 1, "b": 2}, {"id": "p3", "a": 0, "b": 2}]
    js = [{"pair": "p1", "hook": "a", "feel": "b", "depth": "a"}, {"pair": "p2", "hook": "a", "feel": "a", "depth": "a"},
          {"pair": "p3", "hook": "a", "feel": "b", "depth": "x"}, {"pair": "nope", "hook": "a"}, {"pair": "p1", "hook": "b"}]
    by, bad = pairwise.judge(prs, js)
    assert bad == 2  # an unknown pair and a second judgement of p1
    h = by["hook"]
    assert h[0]["wins"] == 2 and h[0]["games"] == 2 and h[0]["strength"] > h[1]["strength"] > h[2]["strength"]
    assert 0.5 < h[0]["strength"] < 1  # the prior keeps a perfect record below 1
    assert by["depth"][0]["games"] == 1  # "x" is not a judgement


# ---------- derived chart signals ----------
def _entry(app, rank, country="us", chart="free", genre="7003", release=None, store="apple", name=None, summary=""):
    return {"store": store, "country": country, "chart": chart, "genre": genre, "rank": rank, "app_id": app, "name": name or f"App {app}",
            "release": release, "summary": summary, "category": "Games", "url": f"https://apps.apple.com/us/app/id{app}"}


def test_derived_chart_signals_new_climber_young():
    today = date(2026, 11, 14)
    prev = [{"country": "us", "chart": "free", "genre": "7003", "app_id": a, "rank": r} for a, r in (("old", 5), ("riser", 40), ("faller", 2))]
    cur = [_entry("old", 4), _entry("riser", 12), _entry("faller", 30), _entry("fresh", 50),
           _entry("baby", 70, release=today - timedelta(days=20)), _entry("de-only", 3, country="de")]
    apps = sig.derive(cur, prev, today)
    assert apps["apple:fresh"]["new"] and apps["apple:fresh"]["source"] == "chart_new"
    assert apps["apple:riser"]["climber"] and apps["apple:riser"]["climb"] == 28 and apps["apple:riser"]["source"] == "chart_climber"
    assert not apps["apple:faller"]["climber"] and apps["apple:faller"]["source"] == "apple_chart"
    assert not apps["apple:old"]["climber"] and not apps["apple:old"]["new"]  # up 1 place only
    assert apps["apple:baby"]["young"] and apps["apple:baby"]["source"] == "chart_young"
    assert not apps["apple:de-only"]["new"]  # last run did not fetch that chart: nobody is "new" in it
    s = sig.chart_signal(apps["apple:riser"])
    assert s["source"] == "chart_climber" and "#12 Casual US (up 28, free)" in s["text"] and s["meta"]["prev_rank"] == 40
    assert s["meta"]["store"] == "apple" and s["text"].startswith("App Store")


def test_fix2_ranks_are_compared_per_store():
    today = date(2026, 11, 14)
    prev = [{"store": "apple", "country": "us", "chart": "free", "genre": "7012", "app_id": "x", "rank": 40}]
    cur = [_entry("x", 5, genre="7012"), _entry("x", 3, genre="puzzle", store="play")]
    apps = sig.derive(cur, prev, today)
    assert apps["apple:x"]["climber"] and not apps["play:x"]["climber"] and not apps["play:x"]["new"]  # Play was not fetched last run
    assert sig.app_sid("apple", "x") != sig.app_sid("play", "x")


def test_first_run_has_only_young():
    today = date(2026, 11, 14)
    apps = sig.derive([_entry("a", 1), _entry("b", 2, release=today - timedelta(days=5))], None, today)
    assert [a["source"] for a in apps.values()] == ["apple_chart", "chart_young"]


def test_fix7_rising_is_young_recent_new_or_climbing_and_older_games_are_established():
    today = date(2026, 11, 14)
    apps = sig.derive([_entry("old", 1, release=date(2019, 5, 1)), _entry("recent", 2, release=today - timedelta(days=200)),
                       _entry("young", 3, release=today - timedelta(days=10)), _entry("nodate", 4)], None, today)
    out = {s["meta"]["app_id"]: s for s in (sig.chart_signal(a) for a in apps.values())}
    assert out["old"]["meta"]["stage"] == "established" and not out["old"]["meta"]["rising"] and "established, released 2019-05-01" in out["old"]["text"]
    assert out["recent"]["meta"]["rising"] and out["recent"]["source"] == "apple_chart" and "under a year ago" in out["recent"]["text"]
    assert out["young"]["meta"]["rising"] and out["young"]["source"] == "chart_young"
    assert not out["nodate"]["meta"]["rising"] and "release date not known" in out["nodate"]["text"]
    # the newest-free list keeps only games released in the last 12 months
    new = [{**_entry("n-old", 1, chart="new", genre="6014", release=date(2018, 1, 1)), "category": "Games"},
           {**_entry("n-new", 2, chart="new", genre="6014", release=today - timedelta(days=30)), "category": "Games"}]
    stats = {}
    s = sig.build(today=today, apps={}, new_entries=new, ratings={}, prev_ratings={}, reviews=[], gd=[], itch=[], news=[], reddit=[], stats=stats)
    assert [x["meta"]["app_id"] for x in s] == ["n-new"] and stats["dropped_old_new"] == 1


def test_signals_stay_focused():
    today = date(2026, 11, 14)
    entries = [_entry(str(i), (i % 100) + 1, country=("us", "gb", "de")[i % 3], genre=("7003", "7012", "7019")[i % 3]) for i in range(2600)]
    apps = sig.derive(entries, None, today)
    out = sig.build(today=today, apps=apps, new_entries=[], ratings={}, prev_ratings={}, reviews=[], gd=[], itch=[], news=[],
                    reddit=[{"title": f"post {i}", "url": f"https://r/{i}", "text": "a puzzle game", "date": datetime(2026, 11, 10)} for i in range(900)])
    assert len(out) <= sig.MAX_SIGNALS
    assert len({s["id"] for s in out}) == len(out)
    assert sum(s["source"] == "apple_chart" for s in out) <= sig.MAX_CHART_SIGNALS


def test_fix6_gambling_games_are_filtered_out_everywhere():
    for t in ("Slots Vegas Casino", "Bingo Blitz", "Teen Patti Gold", "[777Real]スマスロ 北斗", "パチンコ 海物語", "Rummy Circle",
              "Lucky Spin Slots", "Mega Jackpot Party", "Poker Stars"):
        assert vocab.is_gambling(t), t
    for t in ("Sort Slot", "Goods Sort - Slot Puzzle", "Slot Jam: screw sort", "Word Search", "スローライフ農園"):
        assert not vocab.is_gambling(t), t
    assert vocab.is_gambling("Fun Spins", "", "GAME_CASINO") and vocab.is_gambling("Golden Nights", "casino slots with real money prizes")
    today = date(2026, 11, 14)
    apps = sig.derive([_entry("c", 1, name="Cash Frenzy Casino"), _entry("ok", 2, name="Sort Slot", summary="sort goods into each slot")], None, today)
    reviews = [{"store": "apple", "review_id": "r1", "app_id": "c", "app_name": "Cash Frenzy Casino", "country": "us", "stars": 1,
                "title": "", "text": "scam", "url": "u"}]
    stats = {}
    out = sig.build(today=today, apps=apps, new_entries=[], ratings={}, prev_ratings={}, reviews=reviews, gd=[], itch=[], news=[], reddit=[],
                    stats=stats)
    assert [s["title"] for s in out] == ["Sort Slot"] and stats["dropped_gambling"] == 1


def test_fix9_news_and_reddit_only_recent_and_about_games():
    today = date(2026, 11, 14)
    apps = sig.derive([_entry("1", 1, name="Royal Kingdom Quest")], None, today)
    fresh_ = datetime(2026, 11, 10, tzinfo=timezone.utc)
    news = [{"title": "Merge games keep growing", "url": "https://n/1", "text": "", "date": fresh_},
            {"title": "Quarterly earnings call", "url": "https://n/2", "text": "revenue up", "date": fresh_},
            {"title": "Why Royal Kingdom Quest works", "url": "https://n/3", "text": "", "date": fresh_},
            {"title": "Merge games in 2024", "url": "https://n/4", "text": "", "date": datetime(2026, 9, 1, tzinfo=timezone.utc)},
            {"title": "Merge games, undated", "url": "https://n/5", "text": "", "date": None}]
    reddit = [{"title": "Any good puzzle games?", "url": "https://r/1", "text": "", "date": fresh_},
              {"title": "My cat", "url": "https://r/2", "text": "look", "date": fresh_}]
    stats = {}
    out = sig.build(today=today, apps=apps, new_entries=[], ratings={}, prev_ratings={}, reviews=[], gd=[], itch=[], news=news, reddit=reddit, stats=stats)
    kept = {s["url"] for s in out if s["source"] in ("news", "reddit")}
    assert kept == {"https://n/1", "https://n/3", "https://r/1"}
    assert stats["dropped_news_old"] == 2 and stats["dropped_news_off_topic"] == 1 and stats["dropped_reddit_off_topic"] == 1


def test_fix8_brief_orders_chart_games_by_spread_across_stores_and_labels_them():
    today = date(2026, 11, 14)
    rel = today - timedelta(days=20)
    entries = [_entry("wide", 50, release=rel, name="Wide Sort"), _entry("wide", 60, country="gb", release=rel, name="Wide Sort"),
               _entry("top", 1, release=rel, name="Top One"),
               _entry("com.wide", 40, store="play", genre="puzzle", release=rel, name="Wide Sort"),
               _entry("old", 2, release=date(2018, 1, 1), name="Old Giant")]
    apps = sig.derive(entries, None, today)
    out = sig.build(today=today, apps=apps, new_entries=[], ratings={}, prev_ratings={}, reviews=[], gd=[], itch=[], news=[], reddit=[])
    wide = next(s for s in out if s["meta"].get("store") == "apple" and s["title"] == "Wide Sort")
    assert wide["meta"]["spread_total"] == 3 and "also in 1 charts on Google Play" in wide["text"]
    md = brief_svc.build("r1", None, True, [{"key": "reddit", "ok": True, "items": 0, "error": None}], out)
    young = md.split("## Young games")[1].split("##")[0]
    assert young.index("Wide Sort") < young.index("Top One")  # more charts x countries first, then rank
    assert "Google Play" in young and "App Store" in young
    assert "## Established chart games" in md and "Old Giant" in md.split("## Established chart games")[1]
    assert "Sources skipped" not in md and "failed" not in md.split("\n## ")[0] and "YouTube" not in md


def test_brief_stays_under_its_budget_and_trims_the_least_useful_sections_first():
    def row(i, src, rising):
        return {"id": f"s{src}{i}", "source": src, "title": f"Game {src} {i}", "text": "pour sand " * 12,
                "meta": {"rising": rising, "spread_total": 1000 - i}}
    signals = ([row(i, "chart_young", True) for i in range(140)] + [row(i, "chart_new", True) for i in range(80)]
               + [row(i, "chart_climber", True) for i in range(80)] + [row(i, "apple_chart", True) for i in range(100)]
               + [row(i, "play_chart", False) for i in range(300)] + [row(i, "apple_reviews", False) for i in range(200)]
               + [row(i, "play_reviews", False) for i in range(200)] + [row(i, "news", False) for i in range(50)]
               + [row(i, "reddit", False) for i in range(50)] + [row(i, "web_itch", False) for i in range(100)])
    nl = chr(10)

    def section(md, head):  # (heading line, number of signal lines) of the section starting with head, or None
        part = next((p for p in md.split(nl + "## ") if p.startswith(head)), None)
        return None if part is None else (part.split(nl)[0], len(part.strip().split(nl)) - 1)

    md = brief_svc.build("r1", "drinks", False, [], signals)
    assert len(md) <= brief_svc.BUDGET
    assert section(md, "Young games")[0].endswith("(140 of 140)")  # the rising sections stay whole
    assert section(md, "Established chart games")[1] == 50  # only a list of what is crowded
    # over the budget: the least useful sections are trimmed first, down to a few lines; the rising ones stay whole
    total = len(md)
    md2 = brief_svc.build("r1", "drinks", False, [], signals, budget=total - 6000)
    assert len(md2) <= total - 6000
    assert section(md2, "Young games")[1] == 140 and section(md2, "New in a chart")[1] == 80
    assert section(md2, "Established chart games")[1] == brief_svc.MIN_LINES
    assert section(md2, "Players on Reddit")[1] >= brief_svc.MIN_LINES
    # a hard cap: whatever the signals, the brief fits
    tiny = brief_svc.build("r1", None, False, [], signals, budget=20_000)
    assert len(tiny) <= 20_000 and section(tiny, "Young games")[1] > 0


# ---------- collection with fake sources ----------
def _apple_feed(prefix, n=3):
    return {"feed": {"entry": [{"im:name": {"label": f"{prefix} {i}"}, "id": {"attributes": {"im:id": f"{prefix}{i}"}},
                                "summary": {"label": f"<b>Tap</b> to sort the shelves of {prefix} {i}"}, "im:releaseDate": {"label": "2029-12-01T00:00:00-07:00"},
                                "category": {"attributes": {"label": "Games"}},
                                "link": [{"attributes": {"rel": "alternate", "href": f"https://apps.apple.com/us/app/id{prefix}{i}?uo=2"}}]}
                               for i in range(n)]}}


class FakeFetcher(Fetcher):
    def __init__(self):
        super().__init__(sleep=lambda s: None)
        self.urls = []

    def get(self, url, **kw):
        self.urls.append(url)
        if "reddit" in url:
            raise FetchError("HTTP 429")
        if "/rss/top" in url or "/rss/newfree" in url:
            return json.dumps(_apple_feed("app")).encode()
        if "lookup" in url:
            return json.dumps({"results": [{"trackId": "app0", "userRatingCount": 1234}]}).encode()
        if "customerreviews" in url:
            return json.dumps({"feed": {"entry": [{"author": {"name": {"label": "A Person"}}, "im:rating": {"label": "2"},
                                                    "id": {"label": "r1"}, "title": {"label": "Ads"}, "content": {"label": "Too many ads"}}]}}).encode()
        if "gamedistribution" in url:
            return json.dumps([{"Title": "Web Sort", "Url": "https://gd/1", "Description": "sort it", "Category": ["Puzzle"]}]).encode()
        if "itch.io" in url:
            return b"<rss><channel><item><title>Itchy</title><link>https://itch/1</link><description>jump</description></item></channel></rss>"
        return (b"<rss><channel><item><title>News</title><link>https://news/1</link><description>the puzzle market</description>"
                b"<pubDate>Sat, 28 Dec 2029 10:00:00 GMT</pubDate></item></channel></rss>")


def fake_play(fail=None):
    """The Google Play Node script's answers (gplay.mjs output), per command."""
    calls = []

    def run(job):
        calls.append(job)
        if fail and job["cmd"] in fail:
            raise FetchError("Google Play script failed: boom")
        if job["cmd"] == "charts":
            return {"results": [{"country": "us", "chart": "TOP_FREE", "genre": "GAME_PUZZLE", "rank": 1, "app_id": "com.studio.shelfsort",
                                 "name": "Shelf Sort Master", "summary": "Sort goods on the shelves", "url": "https://play.google.com/store/apps/details?id=com.studio.shelfsort"},
                                {"country": "us", "chart": "GROSSING", "genre": "GAME_CASUAL", "rank": 2, "app_id": "com.casino.slots",
                                 "name": "Vegas Slots Casino", "summary": "spin", "url": "https://play.google.com/x"}],
                    "errors": ["jp/GROSSING/GAME_WORD: timeout"], "calls": 36}
        if job["cmd"] == "details":
            return {"results": [{"app_id": "com.studio.shelfsort", "released": "2029-11-20", "installs": "1,000,000+", "ratings": 5000,
                                 "genre_id": "GAME_PUZZLE", "summary": "Sort goods on the shelves"}], "errors": []}
        if job["cmd"] == "reviews":
            return {"results": [{"review_id": "g1", "app_id": a["appId"], "country": a["country"], "stars": 2, "title": "", "text": "ads every level"}
                                for a in job["apps"]], "errors": []}
        return {"results": [], "errors": ["?"]}
    run.calls = calls
    return run


@pytest.fixture
def research_dirs(tmp_path, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "research_path", str(tmp_path / "research"))
    games = tmp_path / "games.json"
    games.write_text(json.dumps({"games": [{"id": "pop-rush", "title": "Pop Rush", "description": "Pop balloons before they fly away."}]}))
    monkeypatch.setattr(s, "games_json_path", str(games))
    return tmp_path


def test_fix1_app_store_charts_are_casual_puzzle_word_only():
    f = FakeFetcher()
    st, rows = collectors.apple_charts(f)
    genres = {u.split("genre=")[1].split("/")[0] for u in f.urls}
    assert genres == {"7003", "7012", "7019"} and len(f.urls) == 6 * 2 * 3 and st["ok"]
    assert {u.split("/rss/")[1].split("/")[0] for u in f.urls} == {"topfreeapplications", "topgrossingapplications"}
    assert all(r["store"] == "apple" for r in rows)


def test_fix2_google_play_collectors_parse_the_node_output():
    run = fake_play()
    st, rows = collectors.play_charts(run)
    assert st["ok"] and "1 of 36 requests failed" in st["error"] and len(rows) == 2
    assert {k: rows[0][k] for k in ("store", "chart", "genre", "rank", "app_id")} == {"store": "play", "chart": "free", "genre": "puzzle",
                                                                                     "rank": 1, "app_id": "com.studio.shelfsort"}
    assert rows[1]["chart"] == "grossing" and run.calls[0]["categories"] == ["GAME_CASUAL", "GAME_PUZZLE", "GAME_WORD"]
    assert run.calls[0]["countries"] == list(collectors.COUNTRIES) and run.calls[0]["collections"] == ["TOP_FREE", "GROSSING"]
    st, det = collectors.play_details(run, ["com.studio.shelfsort"])
    assert det["com.studio.shelfsort"]["release"] == date(2029, 11, 20) and det["com.studio.shelfsort"]["installs"] == "1,000,000+"
    st, rev = collectors.play_reviews(run, [{"app_id": "com.studio.shelfsort", "name": "Shelf Sort Master", "country": "br"}])
    assert rev[0]["stars"] == 2 and rev[0]["store"] == "play" and run.calls[-1]["apps"][0]["lang"] == "pt"
    with pytest.raises(FetchError):
        fake_play(fail={"charts"})({"cmd": "charts"})


def test_fix2_node_runner_fails_cleanly_without_node(monkeypatch):
    monkeypatch.setattr(get_settings(), "node_bin", "definitely-not-node-xyz")
    with pytest.raises(FetchError, match="Node.js was not found"):
        collectors.NodeRunner()({"cmd": "charts"})


def test_start_collects_writes_files_and_reports_failed_sources(research_dirs, monkeypatch):
    with SessionLocal() as db:
        r = runs.start(db, focus="sort puzzles", fetcher=FakeFetcher(), play_runner=fake_play())
        run = r["run"]
        assert run.status == "collecting" and r["first_run"]
        by = {s["key"]: s for s in r["sources"]}
        assert by["apple_chart"]["ok"] and by["apple_chart"]["items"] == 3 * 36
        assert not by["reddit"]["ok"] and "429" in by["reddit"]["error"] and by["reddit"]["items"] == 0
        assert by["play_chart"]["ok"] and by["play_details"]["ok"] and by["play_reviews"]["ok"]
        assert "youtube" not in by  # YouTube is not a source
        data = json.loads((research_dirs / "research" / run.id / "signals.json").read_text(encoding="utf-8"))
        assert data["run_id"] == run.id and data["focus"] == "sort puzzles" and data["cleaning"]["dropped_gambling"] == 1
        srcs = [s["source"] for s in data["signals"]]
        assert srcs.count("chart_young") == 4  # 3 App Store apps + the young Google Play one; the Play casino game is dropped
        play = next(s for s in data["signals"] if s["meta"].get("store") == "play")
        assert play["title"] == "Shelf Sort Master" and "Google Play" in play["text"] and "1,000,000+ installs" in play["text"]
        assert "play_reviews" in srcs and "Vegas" not in json.dumps(data["signals"])
        assert "apple_reviews" in srcs and "web_itch" in srcs and "news" in srcs and "reddit" not in srcs
        review = next(s for s in data["signals"] if s["source"] == "apple_reviews")
        assert "A Person" not in json.dumps(review)  # no reviewer names
        assert "1,234 ratings" in next(s for s in data["signals"] if s["meta"].get("app_id") == "app0")["text"]
        cx = json.loads((research_dirs / "research" / run.id / "context.json").read_text(encoding="utf-8"))
        assert set(cx) >= {"asset_kinds", "our_games", "rules"} and "brand_demand" not in cx  # fix 5: no brand demand
        assert cx["our_games"] == [{"id": "pop-rush", "title": "Pop Rush", "description": "Pop balloons before they fly away."}]  # no analytics
        stored = db.query(ResearchChartRank).filter(ResearchChartRank.run_id == run.id, ResearchChartRank.store == "play").all()
        assert {x.app_id for x in stored} == {"com.studio.shelfsort", "com.casino.slots"}
        assert next(x for x in stored if x.app_id == "com.studio.shelfsort").release_date == date(2029, 11, 20)
        brief = (research_dirs / "research" / run.id / "brief.md").read_text(encoding="utf-8")
        assert "Google Play" in brief and "YouTube" not in brief
        # a second run compares with the first (per store); Google Play failing is a failed source, never filled in
        r2 = runs.start(db, fetcher=FakeFetcher(), play_runner=fake_play(fail={"charts", "details", "reviews"}))
        assert not r2["first_run"] and r2["previous_run"] == run.id
        by2 = {s["key"]: s for s in r2["sources"]}
        assert not by2["play_chart"]["ok"] and "boom" in by2["play_chart"]["error"]
        data2 = json.loads((research_dirs / "research" / r2["run"].id / "signals.json").read_text(encoding="utf-8"))
        assert not any(s["meta"].get("store") == "play" for s in data2["signals"])


# ---------- mechanics checked in code ----------
def test_fix10_fix11_mechanics_evidence_must_match_and_one_game_backs_one_mechanic():
    signals = {s["id"]: s for s in [
        _chart("g1", "chart_young", text="sort the goods onto the shelves"),
        _chart("g2", "chart_young", text="park the cars and clear the traffic jam"),
        _chart("g3", "chart_young", text="sort the cars by colour in the parking lot"),
        _chart("g4", "chart_young", text="a cosy farm life"),
        _chart("w1", "web_itch", text="sort it"), {"id": "n1", "source": "news", "url": "u", "title": "t", "text": "big quarter"}]}
    m = {"m1": {"id": "m1", "verb": "sort", "summary": "sort goods", "seen_in": ["g1", "g3", "g4", "n1", "gone"]},
         "m2": {"id": "m2", "verb": "clear-jam", "summary": "tap cars out of a parking lot", "seen_in": ["g2", "g3"]},
         "m3": {"id": "m3", "verb": "sort", "family": "sort", "seen_in": ["w1"]}}
    out, rep = mech.check(m, signals)
    assert out["m1"]["seen_in"] == ["g1", "n1"] or out["m1"]["seen_in"] == ["g1", "g3", "n1"]
    assert {"mechanic": "m1", "signal_id": "g4", "title": "Game g4"} in rep["mismatched"]  # a farm game doesn't back "sort"
    assert {"mechanic": "m1", "signal_id": "gone"} in rep["missing"]
    moved = next(x for x in rep["moved"] if x["signal_id"] == "g3")
    assert (moved["kept_in"] in ("m1", "m2")) and len(moved["removed_from"]) == 1
    assert sum("g3" in out[k]["seen_in"] for k in ("m1", "m2")) == 1  # one game backs one mechanic
    assert out["m3"]["evidence"]["unproven"] and not out["m1"]["evidence"]["unproven"]
    assert m["m1"]["seen_in"][2] == "g4"  # the agent's file is not changed
    assert "dropped from a mechanic" in mech.summary(rep)


# ---------- finish end to end ----------
def _ideas():
    ok = [idea(title=f"Idea {v}", core_verb=v, pitch=f"A fresh {v} game number {i} with brand pieces.", twist=f"twist {i} {v}",
               self_scores={"hook": 5 - i % 3, "feel": 4, "depth": 3, "reasons": "r"}) for i, v in enumerate(("sort", "stack", "pop", "slice", "merge"))]
    same_verb = idea(title="Second Sort", core_verb="sort", pitch="Another sorting take on bottles with brand drinks.", twist="conveyor",
                     self_scores={"hook": 5, "feel": 5, "depth": 5, "reasons": "r"})
    failing = idea(title="Casino Night", core_verb="spin", twist="spin the slot machine", session_seconds=400)
    return ok + [same_verb, failing, "not an object"]


def _run_with_files(db, research_dirs, ideas_payload, mechanics=True):
    run = runs.create(db, focus=None, started_by="test", status="ideas")
    db.commit()
    folder = research_dirs / "research" / run.id
    folder.mkdir(parents=True)
    run.folder = str(folder)
    db.commit()
    (folder / "signals.json").write_text(json.dumps({"run_id": run.id, "signals": SIGNALS}), encoding="utf-8")
    if mechanics:
        (folder / "mechanics.json").write_text(json.dumps({"mechanics": list(MECHANICS.values())}), encoding="utf-8")
    (folder / "ideas.json").write_text(ideas_payload if isinstance(ideas_payload, str) else json.dumps({"ideas": ideas_payload}), encoding="utf-8")
    return run, folder


def test_finish_stores_scores_and_picks_top5(research_dirs):
    with SessionLocal() as db:
        run, folder = _run_with_files(db, research_dirs, _ideas())
        r = runs.finish(db, run.id, fetch_reviews=False)
        assert r["run"].status == "done" and r["run"].finished_at is not None
        stored = list(db.query(GameIdea).filter(GameIdea.run_id == run.id))
        assert len(stored) == 8  # every idea is kept, failing ones too
        top = sorted((g for g in stored if g.rank), key=lambda g: g.rank)
        assert [g.rank for g in top] == [1, 2, 3, 4, 5] and all(g.status == "top" and g.passed for g in top)
        verbs = [g.data["core_verb"] for g in top]
        assert len(set(verbs)) == 5
        assert [g.score for g in top] == sorted((g.score for g in top), reverse=True)
        sorts = [g for g in stored if g.data.get("core_verb") == "sort"]
        assert len(sorts) == 2 and all(g.passed for g in sorts)  # both pass; only the better one takes "sort"
        assert sorted(g.status for g in sorts) == ["candidate", "top"]
        assert max(sorts, key=lambda g: g.score).status == "top"
        casino = next(g for g in stored if g.title == "Casino Night")
        assert not casino.passed and not casino.checks["policy"]["ok"] and not casino.checks["format"]["ok"]
        assert casino.checks["policy"]["reason"]
        junk = next(g for g in stored if g.title == "not an object")
        assert not junk.passed and not junk.checks["schema"]["ok"]
        res = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        assert len(res["top"]) == 5 and len(res["rest"]) == 3
        assert res["top"][0]["why_now"][0]["url"] == "https://apps.apple.com/us/app/id1"
        assert res["top"][0]["similar_games"][0]["complaints"][0]["quote"] == "Too many ads after every level, I quit"
        assert "brands_ready" not in json.dumps(res)
        assert any("policy" in x["reasons"] for x in res["rest"])
        assert "self-score used" in res["pairwise"] and "mechanics_report" in res
        assert r["run"].counts["ideas"] == 8 and r["run"].counts["top"] == 5 and r["run"].counts["failed_policy"] == 2  # Casino Night, and the non-object
        runs.finish(db, run.id, fetch_reviews=False)  # a second idea round replaces the run's undecided ideas
        assert db.query(GameIdea).filter(GameIdea.run_id == run.id).count() == 8


def test_fix14_finish_fails_the_fourth_idea_of_a_family(research_dirs):
    looks = [("desert dunes", "Camels carry spice jars to market stalls by colour.", "sandstorm hides two stalls", "sand gold"),
             ("space station", "Robots file glowing crystals into airlock racks.", "gravity flips every wave", "neon chrome"),
             ("underwater reef", "Fish guide pearls into shells that open and close.", "currents drift the shells", "teal coral"),
             ("jungle temple", "Monkeys toss fruit onto totem ledges of their tribe.", "vines swing the ledges", "mossy stone")]
    four = [idea(title=f"Sort {i}", pitch=p, twist=tw, theme=t, look=lk, run_ends=f"when the {t} overflows",
                 fantasy=f"you keep the {t} stores in order for everyone who trades there",
                 self_scores={"hook": 5 - i, "feel": 4, "depth": 3, "reasons": "r"}) for i, (t, p, tw, lk) in enumerate(looks)]
    with SessionLocal() as db:
        run, _ = _run_with_files(db, research_dirs, four)
        r = runs.finish(db, run.id, fetch_reviews=False)
        caps = [row["checks"]["family_cap"] for row in r["rows"]]
        assert sum(not c["ok"] for c in caps) == 1 and r["passed"] == 3
        worst = min(r["rows"], key=lambda x: x["score"])
        assert not worst["checks"]["family_cap"]["ok"] and "too many ideas of the same kind" in worst["checks"]["family_cap"]["reason"]


def test_fix18_pairs_then_judgements_then_finish(research_dirs, capsys):
    ideas = _ideas()
    with SessionLocal() as db:
        run, folder = _run_with_files(db, research_dirs, ideas)
        p = runs.pairs(db, run.id)
        assert p["passing"] == 6 and p["ideas"] == 8 and set(p["failing"]) == {6, 7}
        data = json.loads((folder / "pairs.json").read_text(encoding="utf-8"))
        assert all(set(x) == {"id", "a", "b", "a_title", "b_title"} for x in data["pairs"]) and set(data["criteria"]) == {"hook", "feel", "depth"}
        runs.pairs(db, run.id)
        assert json.loads((folder / "pairs.json").read_text(encoding="utf-8"))["pairs"] == data["pairs"]  # seeded by the run id
        # the agent's verdict: idea 1 ("Idea stack") wins every hook comparison it is in, loses every feel one
        js = [{"pair": x["id"], "hook": "a" if x["a"] == 1 else "b" if x["b"] == 1 else "a",
               "feel": "b" if x["a"] == 1 else "a" if x["b"] == 1 else "b", "depth": "a", "why": "clearer goal"} for x in data["pairs"]]
        (folder / "judgements.json").write_text(json.dumps({"judgements": js}), encoding="utf-8")
        r = runs.finish(db, run.id, fetch_reviews=False)
        stack = next(row for row in r["rows"] if row["idea"]["title"] == "Idea stack")
        assert stack["breakdown"]["hook"]["note"].startswith("won ") and stack["breakdown"]["hook"]["points"] > 9
        assert stack["breakdown"]["feel"]["points"] < 5
        assert "pairs judged" in r["pairwise"] and r["run"].counts["pairs_judged"] == 1
        casino = next(row for row in r["rows"] if row["idea"]["title"] == "Casino Night")
        assert "not in the pairwise comparisons" in casino["breakdown"]["hook"]["note"]
        # new pairs move the old judgements aside; a changed ideas.json makes finish fall back to the self-scores
        assert runs.pairs(db, run.id)["old_judgements"] and (folder / "judgements.previous.json").exists()
        (folder / "judgements.json").write_text(json.dumps({"judgements": js}), encoding="utf-8")
        ideas2 = [dict(i, title=i["title"] + " v2") if isinstance(i, dict) else i for i in ideas]
        (folder / "ideas.json").write_text(json.dumps({"ideas": ideas2}), encoding="utf-8")
        r2 = runs.finish(db, run.id, fetch_reviews=False)
        assert "made for another ideas.json" in r2["pairwise"]
        assert "self-score" in r2["rows"][0]["breakdown"]["hook"]["note"]


def test_fix13_fix15_cards_show_new_objects_and_known_game_notes(client, viewer, research_dirs):
    suika = idea(title="Melon Drop", pitch="Drop fruit into a jar; two of the same merge into a bigger one.", core_verb="merge",
                 player_action="one thumb: tap to drop a fruit", twist="the jar tilts every ten drops", new_objects=[NEW_OK],
                 ad_objects=idea()["ad_objects"][1:])
    with SessionLocal() as db:
        run, _ = _run_with_files(db, research_dirs, [suika])
        runs.finish(db, run.id, fetch_reviews=False)
    card = client.get(f"/api/v1/admin/research/runs/{run.id}", headers=viewer).json()["ideas"][0]
    assert card["known_game_note"] == "Plays like Suika (Watermelon Game); twist: the jar tilts every ten drops"
    assert card["new_objects"][0]["name"] == "Sticker" and card["new_objects"][0]["key"] == "sticker"
    assert card["checks"]["objects"]["ok"] and all("brands_ready" not in o for o in card["ad_objects"])


@pytest.mark.parametrize("payload, needle", [("{not json", "not valid JSON"), (json.dumps({"ideas": []}), "at least one idea"),
                                             (json.dumps({"other": 1}), "at least one idea")])
def test_finish_with_a_malformed_ideas_file_fails_the_run(research_dirs, payload, needle):
    with SessionLocal() as db:
        run, _ = _run_with_files(db, research_dirs, payload)
        with pytest.raises(runs.RunError, match=needle):
            runs.finish(db, run.id, fetch_reviews=False)
        db.refresh(run)
        assert run.status == "failed" and needle in run.error and run.finished_at is not None


def _script():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("research_script", Path(__file__).resolve().parents[1] / "scripts" / "research.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_research_script_finish_exit_codes(research_dirs, capsys):
    mod = _script()
    with SessionLocal() as db:
        good, _ = _run_with_files(db, research_dirs, _ideas())
        bad, _ = _run_with_files(db, research_dirs, "[[[")
    assert mod.main(["pairs", good.id]) == 0
    out = capsys.readouterr().out
    assert "6 of 8 ideas pass" in out and "pairs to judge" in out
    assert mod.main(["pairs", bad.id]) == 1
    capsys.readouterr()
    assert mod.main(["finish", good.id]) == 0
    out = capsys.readouterr().out
    assert "8 ideas" in out and "hook/feel/depth: self-score used: judgements.json is missing" in out
    assert mod.main(["finish", bad.id]) == 1
    assert "marked failed" in capsys.readouterr().out
    assert mod.main(["status", good.id, "mechanics"]) == 0
    assert mod.main(["status", "nope", "done"]) == 1


# ---------- API ----------
def test_run_detail_and_idea_decisions(client, admin, viewer, research_dirs):
    with SessionLocal() as db:
        run, _ = _run_with_files(db, research_dirs, _ideas())
        runs.finish(db, run.id, fetch_reviews=False)
    r = client.get(f"/api/v1/admin/research/runs/{run.id}", headers=viewer)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["status"] == "done" and isinstance(d["feed"], list) and d["running"] is False
    ranks = [i["rank"] for i in d["ideas"]]
    assert ranks[:5] == [1, 2, 3, 4, 5] and all(x is None for x in ranks[5:])
    passed = [i["passed"] for i in d["ideas"][5:]]
    assert passed == sorted(passed, reverse=True)  # passing before failing
    card = d["ideas"][0]
    for f in ("title", "pitch", "core_verb", "twist", "theme", "player_action", "run_ends", "mode", "session_seconds", "look", "themes",
              "build_effort", "self_scores", "rank", "passed", "score", "status", "checks", "breakdown", "new_objects", "known_game_note"):
        assert f in card
    assert set(card["why_now"][0]) >= {"url", "title", "quote", "source"}
    assert set(card["similar_games"][0]) >= {"url", "name", "what_players_complain_about", "complaints"}
    assert set(card["similar_games"][0]["complaints"][0]) >= {"quote", "url"}
    assert set(card["ad_objects"][0]) >= {"asset_kind", "name", "role_in_play", "why_brandable"} and "brands_ready" not in card["ad_objects"][0]
    lst = client.get("/api/v1/admin/research/runs", headers=viewer).json()
    assert isinstance(lst, list) and lst[0]["id"] == run.id and isinstance(lst[0]["counts"], dict)

    assert client.patch(f"/api/v1/admin/ideas/{card['id']}", headers=viewer, json={"status": "picked"}).status_code == 403
    r = client.patch(f"/api/v1/admin/ideas/{card['id']}", headers=admin, json={"status": "picked", "note": "build this one"})
    assert r.status_code == 200 and r.json()["status"] == "picked" and r.json()["note"] == "build this one"
    assert r.json()["decided_by"] == "admin@test.dev"
    assert client.patch(f"/api/v1/admin/ideas/{card['id']}", headers=admin, json={"status": "top"}).status_code == 422
    picked = client.get("/api/v1/admin/ideas?status=picked", headers=viewer).json()
    assert [i["id"] for i in picked] == [card["id"]]
    r = client.patch(f"/api/v1/admin/ideas/{card['id']}", headers=admin, json={"status": "candidate"})
    assert r.json()["status"] == "top"  # undoing the decision puts a top-5 idea back in the top


def test_own_idea(client, admin, viewer, research_dirs):
    body = idea(title="Our Own Stack", core_verb="stack")
    body.pop("why_now")
    body.pop("mechanic_id")
    assert client.post("/api/v1/admin/ideas", headers=viewer, json=body).status_code == 403
    r = client.post("/api/v1/admin/ideas", headers=admin, json=body)
    assert r.status_code == 201, r.text
    c = r.json()
    assert c["status"] == "own" and c["run_id"] is None and c["rank"] is None
    assert c["checks"]["evidence"]["ok"] and c["passed"], c["checks"]
    assert set(c["breakdown"]) == {"rising", "hook", "feel", "session_depth", "brands", "buildable", "fresh"}
    assert "brands_ready" not in c["ad_objects"][0]
    bad = client.post("/api/v1/admin/ideas", headers=admin, json=idea(title="Kids Casino", theme="for kids", session_seconds=5))
    assert bad.status_code == 201 and not bad.json()["passed"] and not bad.json()["checks"]["policy"]["ok"]
    assert client.post("/api/v1/admin/ideas", headers=admin, json={"pitch": "no title"}).status_code == 422
    own = client.get("/api/v1/admin/ideas?status=own", headers=viewer).json()
    assert {i["title"] for i in own} == {"Our Own Stack", "Kids Casino"}


def test_one_run_at_a_time(client, admin, viewer, research_dirs, monkeypatch):
    started, alive = [], {4242: True}
    monkeypatch.setattr(jobs, "launch", lambda run_id, focus, log: started.append((run_id, focus)) or 4242)
    monkeypatch.setattr(jobs, "alive", lambda pid: alive.get(pid, False))
    stopped = []
    monkeypatch.setattr(jobs, "stop", lambda pid: stopped.append(pid) or alive.update({pid: False}))
    assert client.post("/api/v1/admin/research/runs", headers=viewer, json={}).status_code == 403
    r = client.post("/api/v1/admin/research/runs", headers=admin, json={"focus": "drinks as power-ups; rm -rf &"})
    assert r.status_code == 201, r.text
    run = r.json()
    assert run["status"] == "queued" and run["running"] and run["pid"] == 4242 and run["started_by"] == "admin@test.dev"
    assert started[0][1] == "drinks as power-ups rm -rf"  # shell characters are dropped from the focus
    again = client.post("/api/v1/admin/research/runs", headers=admin, json={})
    assert again.status_code == 409 and again.json()["error"]["code"] == "run_in_progress"
    r = client.post(f"/api/v1/admin/research/runs/{run['id']}/stop", headers=admin)
    assert r.status_code == 200 and r.json()["status"] == "failed" and stopped == [4242]
    assert client.post("/api/v1/admin/research/runs", headers=admin, json={}).status_code == 201


def test_a_run_whose_process_died_is_marked_failed(client, admin, research_dirs, monkeypatch):
    monkeypatch.setattr(jobs, "launch", lambda run_id, focus, log: 777)
    monkeypatch.setattr(jobs, "alive", lambda pid: False)
    run = client.post("/api/v1/admin/research/runs", headers=admin, json={}).json()
    d = client.get(f"/api/v1/admin/research/runs/{run['id']}", headers=admin).json()
    assert d["status"] == "failed" and "ended before" in d["error"]


def test_feed_is_readable(tmp_path):
    log = tmp_path / "claude.log"
    events = [{"type": "system", "subtype": "init", "model": "sonnet"},
              {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "Bash",
                                                             "input": {"command": "PY D:/AdForge/backend/scripts/research.py start --run x"}}]}},
              {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "a1", "name": "Agent",
                                                             "input": {"subagent_type": "market-researcher", "description": "mechanics and ideas"}}]}},
              {"type": "assistant", "parent_tool_use_id": "a1", "message": {"content": [{"type": "tool_use", "id": "w1", "name": "Write",
                                                                                         "input": {"file_path": "D:/AdForge/studio/research/x/ideas.json"}}]}},
              {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a1", "content": "done"}]}},
              {"type": "result", "subtype": "success", "result": "Top 5 ready", "duration_ms": 120000}]
    log.write_text("$ claude -p ...\n\n" + "\n".join(json.dumps(e) for e in events) + "\n{half", encoding="utf-8")
    f = jobs.read_feed(log)
    assert f["lines"] == ["research lead: started (sonnet)", "research lead: research.py start", "market-researcher: started: mechanics and ideas",
                          "market-researcher: wrote x/ideas.json", "market-researcher: finished", "research lead: finished (2.0 min)"]
    assert f["finished"] and f["result"] == "Top 5 ready"


def test_parse_feed_rss_and_atom():
    rss = b"<rss><channel><item><title>T</title><link>https://a</link><description>&lt;p&gt;Hi&lt;/p&gt;</description></item></channel></rss>"
    atom = (b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><author><name>/u/someone</name></author><title>P</title>'
            b'<link href="https://b"/><content type="html">body submitted by /u/someone [link] [comments]</content></entry></feed>')
    assert collectors.parse_feed(rss)[0] == {"title": "T", "url": "https://a", "text": "Hi", "date": None}
    assert collectors.parse_feed(atom)[0]["url"] == "https://b"


def test_command_line():
    cmd = jobs.command("claude.exe", "run1", "puzzle drinks")
    py, script = str(venv_python()).replace("\\", "/"), str(ROOT / "backend" / "scripts" / "research.py").replace("\\", "/")
    # the skill gets the exact python and script it is allowed to run, so it works on Windows and elsewhere
    assert cmd[:3] == ["claude.exe", "-p", f"/game-ideas run=run1 py={py} r={script} puzzle drinks"]
    for flag in ("--output-format", "stream-json", "--verbose", "--model", "--permission-mode", "acceptEdits", "--add-dir"):
        assert flag in cmd
    assert f"Bash({py} {script} *)" in cmd  # start, pairs, status and finish are all allowed


def test_parse_feed_with_html_entities():
    body = b"<rss><channel><item><title>It&rsquo;s&nbsp;here</title><link>https://a</link><description>x</description></item></channel></rss>"
    assert collectors.parse_feed(body)[0]["title"] == "It’s here"


# ---------- cited reviews ----------
def test_cited_games_get_their_real_complaints_and_web_games_say_so():
    from app.services.research import cited_reviews
    signals = [
        {"id": "a1", "source": "chart_young", "url": "u1", "title": "Sorty", "text": "sort it", "meta": {"app_id": "111", "country": "us"}},
        {"id": "p1", "source": "play_chart", "url": "u3", "title": "Play Sorty", "text": "sort it",
         "meta": {"app_id": "com.x.sorty", "country": "gb", "store": "play"}},
        {"id": "w1", "source": "web_itch", "url": "u2", "title": "Web Sort", "text": "sort on the web", "meta": {}},
    ]
    ideas = [{"title": "X", "why_now": [{"signal_id": "a1", "quote": "q"}],
              "similar_games": [{"signal_id": "a1", "what_players_complain_about": "no complaint reviews in this run"},
                                {"signal_id": "w1", "what_players_complain_about": "no complaint reviews in this run"},
                                {"signal_id": "p1"}]}]

    class FakeFetcher:  # the App Store reviews feed for app 111: one 2-star, one 5-star review
        def json(self, url, retries=0):
            assert "id=111" in url
            entry = lambda i, stars, text: {"id": {"label": i}, "im:rating": {"label": str(stars)}, "title": {"label": "t"}, "content": {"label": text}}  # noqa: E731
            return {"feed": {"entry": [entry("r1", 2, "Too many ads after every level"), entry("r2", 5, "Love it")]}}

    new, src = cited_reviews.fetch(signals, ideas, FakeFetcher(), fake_play())
    assert src["ok"] and src["key"] == "cited_reviews" and len(new) == 3 and all(s["meta"]["fetched_for"] == "cited" for s in new)
    assert {s["source"] for s in new} == {"apple_reviews", "play_reviews"}
    all_signals = signals + new
    cited_reviews.fill_complaints(ideas, all_signals)
    app_game, web_game, play_game = ideas[0]["similar_games"]
    low = [s for s in new if s["meta"]["stars"] <= 3 and s["source"] == "apple_reviews"]
    assert app_game["complaint_signal_ids"] == [low[0]["id"]] and app_game["what_players_complain_about"] == "from its recent 1-3 star reviews"
    assert web_game["what_players_complain_about"] == cited_reviews.NO_REVIEWS_WEB and web_game["complaint_signal_ids"] == []
    assert play_game["complaint_signal_ids"] and play_game["what_players_complain_about"] == "from its recent 1-3 star reviews"
    assert cited_reviews.fetch(all_signals, ideas, FakeFetcher(), fake_play())[0] == []  # already reviewed: nothing fetched again


def test_original_ignores_ordinary_words_used_as_game_names():
    """'Arrows' and 'Layers' are chart games but also plain words; 'Rotate Rings' only describes an action."""
    plain = {"arrows", "layers", "rotate", "rings"}
    assert not chk._uses_name("Harvest Arrows", "tap arrow leaves", "Arrows", plain)
    assert not chk._uses_name("Terrarium Layers", "pour sand", "Layers", plain)
    assert not chk._uses_name("Orbit Mail", "Rotate rings of a space station", "Rotate Rings", plain)
    assert chk._uses_name("Rotate Rings", "a ring puzzle", "Rotate Rings", plain)  # as its own title: a copy
    assert chk._uses_name("Wordle Garden", "guess words", "Wordle", plain)  # a made-up name still counts
    assert chk._uses_name("Fizz", "a new Block Blast for drinks", "Block Blast", plain | {"block"})  # "blast" is not plain here
    sig = [{"id": f"s{i}", "source": "news", "url": f"u{i}", "title": "t", "text": "slide the arrows out"} for i in range(3)]
    ctx = chk.Context.make(sig, {}, [])
    assert "arrows" in ctx.plain_words and "slide" in ctx.plain_words


def test_ideas_must_say_their_fun_and_why_play_again():
    bad = chk.check_schema(idea(fun="fun", replay="", idle="you lose"))
    assert not bad["ok"] and "fun must say" in bad["reason"] and "replay must say" in bad["reason"] and "idle must say" in bad["reason"]
    assert chk.check_schema(idea())["ok"]
    own = {k: v for k, v in idea().items() if k not in ("fun", "replay", "idle", "why_now", "similar_games", "mechanic_id")}
    assert chk.check_schema(own, own=True)["ok"]  # optional for your own ideas
    assert chk.check_idle(own, own=True)["ok"]
    missing = idea()
    del missing["idle"]
    assert not chk.check_idle(missing)["ok"] and not chk.check_schema(missing)["ok"]


@pytest.mark.parametrize("text", [
    "the balloons pile up under the ceiling and the level is lost in about ten seconds",
    "nothing happens: the level waits for your next move",  # a thinking game may wait
    "the ceiling fills with balloons and the run ends within twenty seconds",
    "the timer runs out and you finish with zero points",
    "you score nothing and the stack never grows",
    "three balloons float away and you lose the round",
])
def test_idle_lines_that_need_the_player_pass(text):
    assert chk.check_idle(idea(idle=text))["ok"], text


@pytest.mark.parametrize("text", [
    "kernels keep popping and the score climbs on its own",  # Popcorn Panic played itself
    "the bucket fills with popcorn and you earn points every second",
    "the cups fill slowly and you still score a few points, but the round eventually ends",
    "the level completes itself as the conveyor collects every item",
])
def test_idle_lines_where_the_game_plays_itself_fail(text):
    r = chk.check_idle(idea(idle=text))
    assert not r["ok"] and "plays itself" in r["reason"], text


def test_a_game_that_plays_itself_fails_the_run_checks(ctx):
    c = chk.checks(idea(idle="kernels pop by themselves and the score keeps going up"), ctx)
    assert not c["idle"]["ok"] and all(v["ok"] for k, v in c.items() if k != "idle")


def test_shots_take_portrait_screenshots_of_each_mechanics_best_games(tmp_path):
    import io

    from PIL import Image

    from app.services.research import shots

    def png(w, h):
        b = io.BytesIO()
        Image.new("RGB", (w, h), (200, 80, 40)).save(b, "PNG")
        return b.getvalue()

    sigs = [{"id": "a1", "source": "chart_young", "title": "Sand Blocks: Drop Puzzle", "text": "pour sand",
             "meta": {"store": "apple", "app_id": "111", "rising": True, "spread_total": 5}},
            {"id": "p1", "source": "play_chart", "title": "Sand Blocks: Drop Puzzle", "text": "pour sand",
             "meta": {"store": "play", "app_id": "com.sand", "rising": True, "spread_total": 9}},
            {"id": "a2", "source": "apple_chart", "title": "Old Sand", "text": "pour sand", "meta": {"store": "apple", "app_id": "222"}}]
    (tmp_path / "signals.json").write_text(json.dumps({"signals": sigs}), encoding="utf-8")
    (tmp_path / "mechanics.json").write_text(json.dumps({"mechanics": [{"id": "m1", "verb": "pour", "family": "pour sand",
                                                                        "seen_in": ["a1", "p1", "a2"]}]}), encoding="utf-8")

    class F:
        def json(self, url, **kw):
            assert "lookup?id=222" in url  # Sand Blocks is the same game on both stores: only its Play copy is used
            return {"results": [{"trackId": 222, "screenshotUrls": ["https://img/wide", "https://img/tall1"]}]}

        def get(self, url, **kw):
            return png(800, 400) if url.endswith("wide") else png(400, 800)

    def runner(job):
        assert job["cmd"] == "details" and job["apps"][0]["appId"] == "com.sand"
        return {"results": [{"app_id": "com.sand", "screenshots": ["https://img/p1", "https://img/p2", "https://img/p3"]}], "errors": []}

    r = shots.take(tmp_path, fetcher=F(), play_runner=runner)
    assert (r["mechanics"], r["games"], r["shots"]) == (1, 2, 3)  # 2 from Play, 1 portrait of 2 from the App Store
    saved = sorted(p.name for p in (tmp_path / "shots" / "m1").iterdir())
    assert saved == ["apple-222-1.jpg", "play-com.sand-1.jpg", "play-com.sand-2.jpg"]
    assert max(Image.open(tmp_path / "shots" / "m1" / "play-com.sand-1.jpg").size) <= shots.MAX_SIDE
    assert "Sand Blocks" in (tmp_path / "shots" / "index.md").read_text(encoding="utf-8")


def test_improve_adds_revisions_beside_the_originals(tmp_path):
    from app.services.research import improve
    ideas = [idea(title="Fizz Party"), idea(title="Other One")]
    (tmp_path / "ideas.json").write_text(json.dumps({"ideas": ideas}))
    (tmp_path / "revisions.json").write_text(json.dumps({"revisions": [
        {"from": 0, "what_changed": "five play pieces, low build effort", "idea": idea(title="Fizz Party Plus", build_effort="low")},
        {"from": 9, "idea": idea(title="Nowhere")},  # no such idea: skipped
    ]}))
    r = improve.add(tmp_path, ideas)
    assert r["added"] == 1 and len(r["skipped"]) == 1
    saved = json.loads((tmp_path / "ideas.json").read_text())["ideas"]
    assert [i["title"] for i in saved] == ["Fizz Party", "Other One", "Fizz Party Plus"]
    assert saved[2]["revised_from"] == "Fizz Party" and "five play pieces" in saved[2]["revision_note"]
    assert json.loads((tmp_path / "ideas.original.json").read_text())["ideas"][0]["title"] == "Fizz Party"
    fixed = [{"from": 0, "what_changed": "uses the coin, not a new medal", "idea": idea(title="Fizz Party Plus")}]
    (tmp_path / "revisions.json").write_text(json.dumps({"revisions": fixed}))
    again = improve.add(tmp_path, saved)  # the fix pass replaces the earlier revision of the same idea
    after = json.loads((tmp_path / "ideas.json").read_text())["ideas"]
    assert again["added"] == 1 and len(after) == 3 and "coin" in after[2]["revision_note"]


def test_improve_lists_mechanics_with_room():
    from app.services.research import improve
    crowded = [_chart(f"s{i}", "chart_young", stage="young", rising=True, text="sort the shelves") for i in range(30)]
    roomy = [_chart(f"p{i}", "chart_young", stage="young", rising=True, spread=6, text="pour sand into bottles") for i in range(2)]
    other = [_chart(f"o{i}", "chart_new", stage="new", text="race cars") for i in range(200)]
    sigs = crowded + roomy + other
    m_ = {"m1": {"id": "m1", "verb": "sort", "seen_in": [s["id"] for s in crowded]},
          "m2": {"id": "m2", "verb": "pour", "seen_in": [s["id"] for s in roomy]}}
    rooms = improve.room(m_, sctx(m_, sigs))
    assert [r["mechanic_id"] for r in rooms] == ["m2"]  # 30 of 232 sorters is crowded; 2 pourers is room


def test_an_idea_and_its_revision_never_both_stay():
    better = idea(title="Fizz Party Plus", revised_from="Fizz Party", build_effort="low", core_verb="pour",
                  pitch="Pour fizzy sand into party bottles before the fizz overflows the counter.")
    worse = idea(title="Fizz Party", build_effort="high")
    rows = runs.evaluate([worse, better], signals=SIGNALS, mechanics=MECHANICS, kinds=KINDS, our_games=[])
    assert rows[1]["score"] > rows[0]["score"]
    assert rows[0]["checks"]["distinct"]["ok"] is False and "its revision 'Fizz Party Plus'" in rows[0]["checks"]["distinct"]["reason"]
    assert rows[1]["checks"]["distinct"]["ok"] is True


def test_a_revision_that_fails_a_check_never_removes_its_original():
    bad_rev = idea(title="Fizz Party Plus", revised_from="Fizz Party", build_effort="low", core_verb="pour",
                   pitch="Pour fizzy sand into party bottles before the fizz overflows the counter.",
                   why_now=[{"signal_id": "s1", "quote": "nothing like this idea at all"}])
    orig = idea(title="Fizz Party", build_effort="high")
    rows = runs.evaluate([orig, bad_rev], signals=SIGNALS, mechanics=MECHANICS, kinds=KINDS, our_games=[])
    assert rows[1]["passed"] is False and rows[0]["checks"]["distinct"]["ok"] is True and rows[0]["passed"] is True
    assert "is kept" in rows[1]["checks"]["distinct"]["reason"]


def test_ideas_need_a_fantasy_purpose_usp_and_the_theme_in_play():
    no_why = idea()
    for k in ("fantasy", "purpose", "usp"):
        no_why.pop(k)
    errs = chk.check_schema(no_why)["reason"]
    assert all(k in errs for k in ("fantasy", "purpose", "usp"))
    painted_on = idea(theme="luxury perfume boutique", fantasy="you clear a cabinet of coloured screws one by one",
                      player_action="one thumb: tap a screw to move it", fun="a box of screws snaps shut with a chime")
    r = chk.check_schema(painted_on)
    assert r["ok"] is False and "must be in the play" in r["reason"]
    in_play = idea(theme="luxury perfume boutique", fantasy="you are a perfumer blending scents to each customer's wish",
                   player_action="one thumb: tap an essence vial to pour it", fun="the perfume clears to a perfect gold")
    assert chk.check_schema(in_play)["ok"] is True
