"""Off-Broadway house sources (Dec 2026): Playbill's Off-Broadway listing only reaches about
two months out, so Man to Man at the Lortel (Feb 2027) never reached the calendar. Each house's
own site is now read directly; these tests pin the date grammar, the filters, and the dedupe
against the aggregators."""

import datetime as dt
import json

from cultural_calendar import legacy as L
from cultural_calendar import theatre_houses as T
from cultural_calendar.core.config import Source

TODAY = dt.date(2026, 12, 8)
D = dt.date


def _today(monkeypatch):
    monkeypatch.setattr(L, "today", lambda: TODAY)


def test_parse_run_reads_each_house_format(monkeypatch):
    _today(monkeypatch)
    cases = {
        "Feb 21 – Apr 18, 2027": (D(2027, 2, 21), D(2027, 4, 18), "exact"),
        "December 1-15, 2026": (D(2026, 12, 1), D(2026, 12, 15), "exact"),
        "JAN 15—FEB 14, 2027": (D(2027, 1, 15), D(2027, 2, 14), "exact"),
        "May 26 2027 - June 20 2027": (D(2027, 5, 26), D(2027, 6, 20), "exact"),
        "From December 15 through January 24": (D(2026, 12, 15), D(2027, 1, 24), "exact"),
        "Jan 13-24, ’27": (D(2027, 1, 13), D(2027, 1, 24), "exact"),          # TheaterLab
        "02.16.27–03.28.27": (D(2027, 2, 16), D(2027, 3, 28), "exact"),       # Signature
        "Performances begin March 3, 2027": (D(2027, 3, 3), None, "exact"),
        "Previews begin April 2027": (D(2027, 4, 1), None, "month"),
        "Performances begin Spring 2027": (None, None, "season"),
    }
    for text, (start, end, precision) in cases.items():
        run = T.parse_run(text)
        assert run, text
        assert (run["start"], run.get("end"), run["precision"]) == (start, end, precision), text


def test_parse_run_distrusts_a_guessed_year_that_stretches_a_run(monkeypatch):
    _today(monkeypatch)
    assert T.parse_run("March 3 - October 30") is None           # no year, eight months: not a run
    assert T.parse_run("Jan 1, 2027 - Dec 31, 2028") is None      # over 400 days


def test_opening_night_inside_the_run_becomes_the_date(monkeypatch):
    _today(monkeypatch)
    run = T.parse_run("Feb 3 – Mar 29, 2027. Opening night: February 17, 2027")
    assert run["opening"] == D(2027, 2, 17)
    house = T.BY_ID["mtc"]
    item = T._item(house, "Some Play", "https://www.manhattantheatreclub.com/shows/x/", run)
    assert item["date_start"] == "2027-02-17" and "opens Feb 17, 2027" in item["date_label"]


def test_run_label_compacts_same_month_and_same_year():
    assert T.run_label(D(2027, 1, 6), D(2027, 1, 24)) == "Jan 6 – 24, 2027"
    assert T.run_label(D(2027, 2, 21), D(2027, 4, 18)) == "Feb 21 – Apr 18, 2027"
    assert T.run_label(D(2026, 12, 15), D(2027, 1, 24)) == "Dec 15, 2026 – Jan 24, 2027"


def test_clean_title():
    sig, nbt = T.BY_ID["signature"], T.BY_ID["nbt"]
    assert T.clean_title("MILES FOR MARY | Signature Theatre", sig) == "Miles for Mary"
    assert T.clean_title("The Ballad of Something – NBT", nbt) == "The Ballad of Something"
    assert T.clean_title("NDT 1: AN EVENING", T.BY_ID["city_center"]) == "NDT 1: An Evening"
    assert T.clean_title("Where We Meet by Kate Eberstadt", sig) == "Where We Meet"
    assert T.clean_title("'The Boy From Bantay' Jan 13-24, 2027", T.BY_ID["theaterlab"]) == "The Boy From Bantay"


def test_item_filters(monkeypatch):
    _today(monkeypatch)
    lct, tfana, cc = T.BY_ID["lct"], T.BY_ID["tfana"], T.BY_ID["city_center"]
    url = "https://example.org/x"
    run = lambda s: T.parse_run(s)                                            # noqa: E731
    assert T._item(lct, "A Play", url, run("Mar 3 – Apr 5, 2027"))           # upcoming: kept
    assert T._item(lct, "One Night", url, run("Mar 3 – Mar 3, 2027")) is None  # one night: an event
    assert T._item(lct, "Running", url, run("Nov 1 – Dec 30, 2026")) is None   # already running
    # TFANA's pages state the *remaining* run of a show in previews; a week's lead filters it.
    assert T._item(tfana, "Mid-Run", url, run("Dec 12, 2026 – Jan 10, 2027")) is None
    assert T._item(lct, "Season Only", url, run("Performances begin Spring 2027"))["date_start"] is None
    assert T._item(lct, "Spring Gala", url, run("Mar 3 – Apr 5, 2027")) is None  # not a production
    ballet = T._item(cc, "Ballet Hispánico", "https://www.nycitycenter.org/events/2026-2027-ballet-hispanico",
                     run("Apr 1 – Apr 4, 2027"))
    assert ballet["category"] == "ballet"


def test_lortel_wordpress_feed_finds_man_to_man(monkeypatch):
    _today(monkeypatch)
    house = T.BY_ID["lortel"]
    feed = json.dumps([
        {"link": "https://lortel.org/man-to-man/", "title": {"rendered": "Man to Man"},
         "content": {"rendered": "[vc_row][vc_column]<p>Feb 21 – Apr 18, 2027</p><p>Lucille Lortel Theatre</p>"}},
        {"link": "https://lortel.org/a-reading/", "title": {"rendered": "Reading Room"},
         "content": {"rendered": "<p>Mar 2 – Mar 9, 2027</p><p>Streaming</p>"}},
    ])
    src = Source(id="lortel", name=house.name, category="theatre", type="html", url=house.url)
    items = T.parse_house_wp(house, src, feed)
    assert [(i["title"], i["date_start"]) for i in items] == [("Man to Man", "2027-02-21")]


def test_public_capture_is_well_formed():
    data = json.loads((T.CACHE_DIR / "public_theater.json").read_text())
    titles = {i["title"] for i in data["items"]}
    assert {"Welcome Table", "Henry IV, Parts 1 & 2"} <= titles
    for item in data["items"]:
        assert item["external_id"].startswith("public_theater:/productions/season/")


def _insert(conn, source_id, title, start):
    src = Source(id=source_id, name=source_id, category="theatre", type="html", url="https://example.com")
    L.upsert_item(conn, src, {"title": title, "category": "theatre", "date_start": start,
                              "date_label": start or "Spring 2027", "date_precision": "exact" if start else "season",
                              "source_url": f"https://example.com/{source_id}/{title}",
                              "external_id": f"{source_id}:{title}"})


def test_dedupe_merges_aggregator_and_house_but_keeps_two_hamlets(monkeypatch, tmp_path):
    monkeypatch.setattr(L, "DB_PATH", tmp_path / "t.db")
    conn = L.connect()
    _insert(conn, "playbill_offbroadway", "The Family Dog", "2027-01-20")    # opening night
    _insert(conn, "clubbed_thumb", "Clubbed Thumb's The Family Dog", "2027-01-08")  # first preview
    _insert(conn, "nytw", "Montauk", "2027-02-01")                           # co-production,
    _insert(conn, "second_stage", "Montauk", "2027-02-03")                   # listed by both houses
    _insert(conn, "csc", "Hamlet", "2027-02-10")                             # two different
    _insert(conn, "tfana", "Hamlet", "2027-05-01")                           # Hamlets
    L.dedupe_theatre(conn)
    rows = sorted((r["source_id"], r["title"]) for r in conn.execute("select source_id, title from items"))
    assert rows == [("csc", "Hamlet"), ("nytw", "Montauk"), ("playbill_offbroadway", "The Family Dog"),
                    ("tfana", "Hamlet")]


def test_flea_elfsight_feed_keeps_house_shows_and_long_guest_runs(monkeypatch):
    _today(monkeypatch)
    house = T.BY_ID["the_flea"]
    ev = lambda i, name, s, e, t: {"id": i, "name": name, "start": {"date": s}, "end": {"date": e},  # noqa: E731
                                     "eventType": [t]}
    feed = json.dumps({"data": {"widgets": {"w": {"data": {"settings": {
        "eventTypes": [{"id": "own", "name": "THE FLEA PRODUCTION"}, {"id": "guest", "name": "GUEST PRODUCTION"},
                       {"id": "res", "name": "RESIDENT COMPANY PRODUCTION - TRIBE"}],
        "events": [
            ev("1", "The Master's Tools", "2027-01-08", "2027-01-31", "own"),
            ev("2", "Jubilee 250", "2026-12-10", "2026-12-12", "guest"),          # a weekend rental
            ev("3", "Julius Caesar", "2027-02-09", "2027-02-26", "guest"),        # a real guest run
            ev("4", "Black Velvet", "2027-03-04", "2027-03-06", "res"),           # resident company
            ev("5", "Beyond the Stardust", "2026-09-10", "2026-10-28", "own"),    # past
        ]}}}}}})
    src = Source(id="the_flea", name=house.name, category="theatre", type="html", url=house.url)
    got = [(i["title"], i["date_start"]) for i in T.parse_house_elfsight(house, src, feed)]
    assert got == [("The Master's Tools", "2027-01-08"), ("Julius Caesar", "2027-02-09"),
                   ("Black Velvet", "2027-03-04")]
