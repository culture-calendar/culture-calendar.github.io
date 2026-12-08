"""Off-Broadway producing houses, read from each house's own season pages (Dec 2026).

Why: the Playbill Off-Broadway listing only covers what is running or opens in the next couple
of months, so a season announced further out (Man to Man at the Lortel, Feb 2027) never reached
the calendar. No aggregator carries announced Off-Broadway seasons with dates, so each flagship
house is read directly.

One generic importer, configured per house (`HOUSES`):
  listing page(s) -> links to show pages (`House.link`) -> each show page -> title + run.
The run is read from a short window after the title (house pages repeat other shows' dates
further down), by `parse_run`, which understands the formats the houses actually use:
"Feb 21 – Apr 18, 2027", "JAN 15—FEB 14, 2027", "02.16.27–03.28.27", "Performances begin
December 15, 2026", "Begins February 2027", "Previews begin Spring 2027", year-less
"February 23 - March 21".

Discipline (same as Playbill Off-Broadway): future openings only — a show already running
("Now through…", a start date in the past) is skipped; one-night events, readings, galas and
classes are skipped. A stated opening night wins over the first performance as the date.
"""

from __future__ import annotations

import datetime as dt
import html
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin, urlparse

from . import legacy as L
from .core.config import ROOT, MONTH_RE, Source
from .theatre_credits import extract_house_credits

CACHE_DIR = ROOT / "offbroadway_capture"


@dataclass(frozen=True)
class House:
    id: str
    name: str
    url: str                          # the listing page (validated fetch; sources.json url)
    link: str                         # regex on a show page's URL path
    extra: tuple[str, ...] = ()       # further listing pages, fetched inside the parser
    season: str | None = None         # season pages linked from a listing: followed one level
    aliases: tuple[str, ...] = ()     # house names as they appear in page titles ("NYTW")
    venue: str | None = None
    mode: str = "pages"               # "pages" | "wp" (WordPress pages feed) | "elfsight" (calendar widget feed)
    venue_after: str | None = None    # wp mode: a run must be followed by this venue
    must_contain: tuple[str, ...] = ()
    # Ticketing pages that state the REMAINING run ("When December 8 – 13" mid-run): demand a
    # week's lead so a running show can't pose as opening at its next performance. A show that
    # really opens sooner was caught by an earlier weekly run and is held by the cache.
    lead_days: int = 1
    dance: str | None = None          # title/URL regex for dance bookings -> the dance lane ("ballet")
    captured: bool = False            # bot-walled: refreshed by hand in the monthly Chrome session


HOUSES: tuple[House, ...] = (
    House("lortel", "Lucille Lortel Theatre",
          "https://lortel.org/wp-json/wp/v2/pages?per_page=40&orderby=modified&order=desc"
          "&_fields=link,title,content",
          link="", mode="wp", venue_after="Lucille Lortel Theatre", must_contain=('"rendered"',)),
    House("playwrights_horizons", "Playwrights Horizons", "https://www.playwrightshorizons.org/shows",
          link=r"^/shows/production-history/20\d0s/\d{4}/[a-z0-9-]+/?$"),
    House("nytw", "New York Theatre Workshop", "https://www.nytw.org/",
          link=r"^/show/[a-z0-9-]+/$", season=r"^/20\d\d-\d\d-season/$", aliases=("NYTW",)),
    House("signature", "Signature Theatre", "https://signaturetheatre.org/productions/",
          link=r"^/show/[a-z0-9-]+/$", venue="The Pershing Square Signature Center"),
    House("mtc", "Manhattan Theatre Club", "https://www.manhattantheatreclub.com/upcoming/",
          link=r"^/shows/\d{4}-\d{2}-season/[a-z0-9-]+/$", aliases=("MTC",)),
    House("atlantic", "Atlantic Theater Company", "https://atlantictheater.org/productions/",
          link=r"^/production/[a-z0-9-]+/$", aliases=("Atlantic Theater",)),
    House("second_stage", "Second Stage Theater", "https://2st.com/",
          link=r"^/shows/(?!season-)[a-z0-9-]+$", season=r"^/shows/season-\d+$", aliases=("2ST",)),
    House("roundabout", "Roundabout Theatre Company", "https://www.roundabouttheatre.org/shows",
          link=r"^/production/\d{4}-\d{4}-season/[a-z0-9-]+/$"),
    House("lct", "Lincoln Center Theater", "https://www.lct.org/shows/",
          link=r"^/shows/(?!shows-archive|the-reading-series|the-composer-series|\d\d-\d\d-season)[a-z0-9-]+/$",
          season=r"^/shows/\d\d-\d\d-season/$", aliases=("LCT",)),
    House("tfana", "Theatre for a New Audience", "https://tfana.org/current-season",
          link=r"^/events/[a-z0-9-]+-20\d\d-\d\d-\d\d-\d+-[ap]m/?$", season=r"^/current-season/\d\d-\d\d-season$",
          aliases=("TFANA",), venue="Polonsky Shakespeare Center", lead_days=7),
    House("st_anns", "St. Ann's Warehouse", "https://stannswarehouse.org/current-season",
          link=r"^/show/[a-z0-9-]+/$"),
    House("vineyard", "Vineyard Theatre", "https://vineyardtheatre.org/showsevents/",
          link=r"^/shows/[a-z0-9-]+/$"),
    House("new_group", "The New Group", "https://thenewgroup.org/current-season/",
          link=r"^/events/[a-z0-9-]+-20\d\d-\d\d-\d\d-\d+-[ap]m/?$", lead_days=7),
    House("csc", "Classic Stage Company", "https://www.classicstage.org/26-27/",
          link=r"^/(?!26-27|flexpass|show-|calendar|ticket|our-|rediscovery|20\d\d-gala|classics-gone|for-|patron"
               r"|london|summer|nextgen|students|mission|commitment|staff|board|theater-rental|box-office"
               r"|donations|policies|simple-|season)[a-z0-9-]+/?$",
          extra=("https://www.classicstage.org/",), aliases=("CSC",)),
    House("mcc", "MCC Theater", "https://mcctheater.org/tix/", link=r"^/tix/(?!anon/?$)[a-z0-9-]+/?$",
          extra=("https://mcctheater.org/",), season=r"^/our-20\d\d-\d\d-season/$",
          venue="The Robert W. Wilson MCC Theater Space"),
    House("soho_rep", "Soho Rep", "https://sohorep.org/", link=r"^/shows/[a-z0-9-]+/$"),
    House("irish_rep", "Irish Repertory Theatre", "https://irishrep.org/whats-on",
          link=r"^/whats-on/(?!calendar$)[^/]+$", aliases=("Irish Rep",)),
    House("primary_stages", "Primary Stages", "https://www.primarystages.org/current-season",
          link=r"^/(?!current-season|shows-events|book|benefits|learn-more|ways-to-give|partners|planned-giving"
               r"|the-andrew|flex-pass|rush-tickets|fresh-ink|variety-show|gala|special-events|writing|acting"
               r"|directing|espa|staff|we-will-not|tickets|production-history|programs|summary-info)[a-z0-9-]+$"),
    House("wp_theater", "WP Theater", "https://wptheater.org/", link=r"^/show/(?!feelin-fresh)[a-z0-9-]+/$",
          season=r"^/season-year/20\d\d-20\d\d/$"),
    House("nbt", "National Black Theatre", "https://nationalblacktheatre.org/", link=r"^/event/[a-z0-9-]+/$",
          season=r"^/season/20\d\d-20\d\d-season/$", aliases=("NBT",)),
    House("mint", "Mint Theater Company", "https://minttheater.org/current-production/",
          link=r"^/production/[a-z0-9-]+/$", extra=("https://minttheater.org/",)),
    House("transport_group", "Transport Group", "https://transportgroup.org/",
          link=r"^/project/[a-z0-9-]+/$", season=r"^/20\d\d-\d\d-season/$"),
    House("here_arts", "HERE Arts Center", "https://here.org/shows", link=r"^/shows/(?!type/)[^/]+/$"),
    House("ps122", "Performance Space New York", "https://performancespacenewyork.org/",
          link=r"^/shows/[a-z0-9-]+/$", season=r"^/series/20\d\d-20\d\d-season/$"),
    House("clubbed_thumb", "Clubbed Thumb", "https://www.clubbedthumb.org/",
          link=r"^/(?!productions/|affiliated|funders|keep-in|intern)[a-z0-9-]+-20\d\d/$"),
    House("ars_nova", "Ars Nova", "https://arsnovanyc.com/upcoming-events/", link=r"^/events/[a-z0-9-]+/$"),
    # Venues that book visiting and commercial productions.
    House("city_center", "New York City Center", "https://www.nycitycenter.org/",
          link=r"^/events/20\d\d-20\d\d-[a-z0-9-]+$", aliases=("City Center",),
          dance=r"ballet|dance|ailey|flamenco|\bndt|gibney|hispanico|vildwerk|martha graham|paul taylor"),
    House("e59", "59E59 Theaters", "https://www.59e59.org/shows/", link=r"^/show/[a-z0-9-]+$",
          extra=("https://www.59e59.org/",), aliases=("59E59",)),
    House("theaterlab", "Theaterlab", "https://theaterlabnyc.com/",
          link=r"^/(?!about|announcements|news|productions|programs|rentals|support|feed|comments|wp-)"
               r"[a-z0-9-]+-(?:20)?\d\d/?$",
          aliases=("Theaterlab Presents", "First Look Series", "TLAB Shares")),
    House("cherry_lane", "Cherry Lane Theatre", "https://www.cherrylanetheatre.org/",
          link=r"^/(?:shows?|productions?|events?)/[a-z0-9-]+/?$"),
    House("daryl_roth", "Daryl Roth Theatre", "https://www.darylroththeatre.com/",
          link=r"^/(?:shows?|productions?|events?)/[a-z0-9-]+/?$"),
    # Bot-walled to every script (Cloudflare 403, home IP included): the importer still tries,
    # then serves the fixture, which the monthly Claude-in-Chrome session refreshes
    # (capture/README.md). Covers the Delacorte (Shakespeare in the Park).
    # Squarespace site whose calendar is an Elfsight widget filled in by script; its boot feed is
    # plain JSON. `link` is unused here (the feed is the listing).
    House("the_flea", "The Flea",
          "https://core.service.elfsight.com/p/boot/?page=https%3A%2F%2Ftheflea.org%2Fcalendar"
          "&w=a701e8dc-067c-42f6-a17e-a8bceeecb270",
          link="", mode="elfsight", must_contain=('"events"',)),
    House("public_theater", "The Public Theater", "https://publictheater.org/",
          link=r"^/productions/season/(?:\d{4}|ptp)/(?:[a-z]+/)?[a-z0-9-]+/$",
          aliases=("The Public",), captured=True),
)
BY_ID = {h.id: h for h in HOUSES}

# Not productions: skip by title.
_NOT_A_PRODUCTION = re.compile(
    r"\b(gala|benefit|fundrais\w*|reading series|readings?|class(?:es)?|workshops?|subscriptions?|gift|"
    r"membership|lectures?|talkback|conversation|panel|party|cabaret night|open house|auditions?|"
    r"flex ?pass|camp|intensive|fellowship|residency|book club|tour|writers'? group|showcase)\b", re.I)

_M = rf"(?:{MONTH_RE})\.?"
_YEAR = r"(?:20\d\d|[’']\d\d(?!\d))"   # "2027", or "’26" as some houses write it
# "Feb 21 – Apr 18, 2027", "December 1-15, 2026", "JAN 15—FEB 14, 2027", "May 26 2027 - June 20 2027",
# "From December 15 through January 24", "February 23 - March 21" (year-less).
_RANGE = re.compile(
    rf"(?P<m1>{MONTH_RE})\.?\s+(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?(?:,?\s*(?P<y1>{_YEAR}))?"
    rf"\s*(?:[–—-]|\bto\b|\bthrough\b|\bthru\b)\s*"
    rf"(?:(?P<m2>{MONTH_RE})\.?\s+)?(?P<d2>\d{{1,2}})(?:st|nd|rd|th)?(?![\d:])(?:,?\s*(?P<y2>{_YEAR}))?", re.I)
# Signature's "02.16.27–03.28.27" (US month.day.year).
_NUMERIC = re.compile(r"\b(\d{2})\.(\d{2})\.(\d{2})\s*[–—-]\s*(\d{2})\.(\d{2})\.(\d{2})\b")
_WHEN = (rf"(?:(?P<wm>{MONTH_RE})\.?\s+(?P<wd>\d{{1,2}})(?:st|nd|rd|th)?(?![\d:]),?\s*(?P<wy>{_YEAR})"
         rf"|(?P<mm>{MONTH_RE})\.?\s+(?P<my>{_YEAR})"
         rf"|(?P<season>Spring|Summer|Fall|Autumn|Winter)\s+(?P<sy>{_YEAR}))")
_BEGINS = re.compile(rf"\b(?:(?:performances?|previews?|shows?)\s+)?begins?\s*:?\s*(?:on\s+)?{_WHEN}", re.I)
_OPENING = re.compile(rf"\b(?:opening night|opens)\s*:?\s*(?:on\s+)?(?:[A-Z][a-z]+day,?\s+)?"
                      rf"(?P<om>{MONTH_RE})\.?\s+(?P<od>\d{{1,2}})(?:st|nd|rd|th)?,?\s*(?P<oy>{_YEAR})?", re.I)
_RUNNING = re.compile(r"\b(?:now (?:playing|running|extended)?\s*through|now through|final weeks?|"
                      r"must close|extended through)\b", re.I)


def _year(value: str | int) -> int:
    value = str(value).lstrip("’'")
    return int(value) + 2000 if len(value) == 2 else int(value)


def _date(year: int, month: str, day: str | int) -> dt.date | None:
    try:
        return dt.date(int(year), L.parse_month(month), int(day))
    except (ValueError, KeyError):
        return None


def run_label(start: dt.date, end: dt.date) -> str:
    """'Feb 21 – Apr 18, 2027', 'Jan 6 – 24, 2027'; the year is repeated only when the run crosses one."""
    if (start.year, start.month) == (end.year, end.month):
        return f"{start.strftime('%b')} {start.day} – {end.day}, {end.year}"
    if start.year == end.year:
        return f"{start.strftime('%b')} {start.day} – {L.format_us_date(end)}"
    return f"{L.format_us_date(start)} – {L.format_us_date(end)}"


def _nearest_year(month: str, day: str, ref: dt.date) -> int:
    """Year-less dates: the occurrence nearest to today (so a run that just ended reads as past,
    and one a few months out reads as upcoming)."""
    best = None
    for year in (ref.year - 1, ref.year, ref.year + 1):
        d = _date(year, month, day)
        if d and (best is None or abs((d - ref).days) < abs((best - ref).days)):
            best = d
    return best.year if best else ref.year


def parse_run(window: str, ref: dt.date | None = None) -> dict[str, Any] | None:
    """The first run statement in `window`. Returns {start, end, precision, label, kind} where
    kind is "range" | "begins"; start is None for a season ("Spring 2027")."""
    ref = ref or L.today()
    window = L.normalize_space(html.unescape(window))
    found: list[tuple[int, dict[str, Any]]] = []

    m = _RANGE.search(window)
    if m:
        y2 = m.group("y2") or m.group("y1")
        m2 = m.group("m2") or m.group("m1")
        if y2:
            end = _date(_year(y2), m2, m.group("d2"))
            y1 = _year(m.group("y1")) if m.group("y1") else _year(y2)
            start = _date(y1, m.group("m1"), m.group("d1"))
            if start and end and start > end and not m.group("y1"):
                start = _date(y1 - 1, m.group("m1"), m.group("d1"))
        else:
            y1 = _nearest_year(m.group("m1"), m.group("d1"), ref)
            start = _date(y1, m.group("m1"), m.group("d1"))
            end = _date(y1, m2, m.group("d2"))
            if start and end and end < start:
                end = _date(y1 + 1, m2, m.group("d2"))
            if start and end and (end - start).days > 180:
                start = end = None   # a guessed year that stretches a run past six months: distrust it
        if start and end and end >= start and (end - start).days <= 400:
            found.append((m.start(), {"start": start, "end": end, "precision": "exact", "kind": "range",
                                      "label": run_label(start, end)}))

    n = _NUMERIC.search(window)
    if n:
        mo1, d1, y1, mo2, d2, y2 = (int(x) for x in n.groups())
        try:
            start, end = dt.date(2000 + y1, mo1, d1), dt.date(2000 + y2, mo2, d2)
        except ValueError:
            start = end = None
        if start and end and end >= start:
            found.append((n.start(), {"start": start, "end": end, "precision": "exact", "kind": "range",
                                      "label": run_label(start, end)}))

    b = _BEGINS.search(window)
    if b:
        run = None
        if b.group("wm"):
            start = _date(_year(b.group("wy")), b.group("wm"), b.group("wd"))
            if start:
                run = {"start": start, "precision": "exact", "label": f"Begins {L.format_us_date(start)}"}
        elif b.group("mm"):
            start = _date(_year(b.group("my")), b.group("mm"), 1)
            if start:
                run = {"start": start, "precision": "month",
                       "label": f"Begins {start.strftime('%B')} {start.year}"}
        elif b.group("season"):
            run = {"start": None, "precision": "season",
                   "label": f"Begins {b.group('season').title()} {_year(b.group('sy'))}"}
        if run:
            run.update(end=None, kind="begins")
            found.append((b.start(), run))

    if not found:
        return None
    run = min(found, key=lambda pair: pair[0])[1]
    o = _OPENING.search(window)
    if o and run.get("start"):
        oy = _year(o.group("oy")) if o.group("oy") else run["start"].year
        opening = _date(oy, o.group("om"), o.group("od"))
        if opening and opening >= run["start"] and (not run.get("end") or opening <= run["end"]):
            run["opening"] = opening
    return run


def clean_title(raw: str, house: House) -> str:
    """'MILES FOR MARY | Signature Theatre' -> 'Miles for Mary'; 'NYTW / Wild Rose' -> 'Wild Rose'."""
    title = L.normalize_space(html.unescape(raw or ""))
    names = [house.name.lower(), *(a.lower() for a in house.aliases)]
    for sep in (" | ", " – ", " — ", " - ", " / "):
        parts = [p.strip() for p in title.split(sep)]
        if len(parts) > 1:
            kept = [p for p in parts if not any(n in p.lower() or p.lower() in n for n in names)]
            if kept and len(kept) < len(parts):
                title = sep.join(kept)
    title = title.strip(" -–—|/").strip("‘’“”'\"").strip()
    # A date fragment some houses put in the title ("'The Boy From Bantay' Jan 13-24, 2027").
    title = re.sub(rf"[\s|,–—-]*(?:{MONTH_RE})\.?\s+\d{{1,2}}\b.*$", "", title, flags=re.I).strip(" |–—-‘’“”'\"")
    # Trailing byline ("Where We Meet by Kate Eberstadt"): the calendar names the work.
    title = re.sub(r"\s+by\s+[A-Z][\w.'’-]+(?:\s+[A-Z][\w.'’-]+){0,3}$", "", title)
    if title.isupper() and len(title) > 3:
        small = {"a", "an", "and", "as", "at", "by", "for", "in", "of", "on", "or", "the", "to", "with"}
        words = title.lower().split()
        orig = title.split()
        title = " ".join(
            orig[i] if (orig[i].isalpha() and not re.search(r"[aeiouy]", w)) else   # NDT, CSC
            w if (i and w in small and not words[i - 1].endswith(":")) else w[:1].upper() + w[1:]
            for i, w in enumerate(words))
    return title


def _page_text(page: str) -> str:
    page = re.sub(r"(?is)<head\b.*?</head>", " ", page)
    page = re.sub(r"(?is)<(script|style|noscript|nav|footer|svg)\b.*?</\1>", " ", page)
    return L.normalize_space(html.unescape(re.sub(r"<[^>]+>", " ", page)))


def _page_title(page: str) -> str:
    for pattern in (r'<meta[^>]+property="og:title"[^>]+content="([^"]*)"',
                    r'<meta[^>]+content="([^"]*)"[^>]+property="og:title"',
                    r"(?is)<h1\b[^>]*>(.*?)</h1>", r"(?is)<title>(.*?)</title>"):
        m = re.search(pattern, page)
        if m and L.normalize_space(L.strip_tags(m.group(1))):
            return L.strip_tags(m.group(1))
    return ""


def run_after_title(text: str, title: str, span: int = 700) -> dict[str, Any] | None:
    """The run stated just after the show's own title (house pages list other shows' dates
    further down). Falls back to the top of the page when the title isn't found verbatim."""
    starts = [m.start() for m in re.finditer(re.escape(title[:40]), text, re.I)] if title else []
    for pos in starts[:6]:
        run = parse_run(text[pos:pos + span])
        if run:
            return run
    return parse_run(text[:span * 2])


_FETCHED: dict[str, str | None] = {}


def _fetch(url: str) -> str | None:
    """Per-process memo: `_count_listed` re-runs a parser, and shows recur across listing pages."""
    if url not in _FETCHED:
        try:
            _FETCHED[url] = L.fetch_text(url)
        except Exception:
            _FETCHED[url] = None
    return _FETCHED[url]


def _show_key(path: str) -> str:
    """One key per production: TFANA / New Group link each performance (…-2027-02-28-730-pm)."""
    return re.sub(r"-20\d\d-\d\d-\d\d-\d+-[ap]m/?$", "", path.rstrip("/"))


def _links(page: str, base: str, pattern: str) -> list[str]:
    out: list[str] = []
    for href in re.findall(r'href="([^"]+)"', page):
        full = urljoin(base, html.unescape(href).split("#")[0].split("?")[0])
        parsed = urlparse(full)
        if parsed.netloc == urlparse(base).netloc and re.search(pattern, parsed.path) and full not in out:
            out.append(full)
    return out


def _item(house: House, title: str, url: str, run: dict[str, Any]) -> dict[str, Any] | None:
    if not title or _NOT_A_PRODUCTION.search(title):
        return None
    start, end = run.get("start"), run.get("end")
    if run["precision"] == "exact" and end and end == start:
        return None                                   # one night only: an event, not a production
    date = run.get("opening") or start
    if date is not None:
        if run["precision"] == "month":
            last = (date.replace(day=28) + dt.timedelta(days=4)).replace(day=1) - dt.timedelta(days=1)
            if last < L.today() or date > L.end_date():
                return None
        elif date < L.today() + dt.timedelta(days=house.lead_days) or date > L.end_date():
            return None                               # already running, past, or beyond the horizon
    label = run["label"]
    if run.get("opening"):
        label = f"Opens {L.format_us_date(run['opening'])} (performances {run['label'].lower()})" \
            if run["kind"] == "begins" else f"{run['label']}; opens {L.format_us_date(run['opening'])}"
    dance = bool(house.dance and re.search(house.dance, f"{title} {url}", re.I))
    return {
        "title": title, "category": "ballet" if dance else "theatre",
        "date_start": date.isoformat() if date else None,
        "date_end": end.isoformat() if end else None,
        "date_label": label, "date_precision": run["precision"],
        "venue_or_platform": house.venue or house.name, "city": "New York",
        "source_url": url, "external_id": f"{house.id}:{urlparse(url).path.rstrip('/')}",
        "description": f"{house.name}. {label}", "importance_score": 13,
    }


def _credit(item: dict[str, Any], text: str, title: str) -> None:
    """Playwright / director / leads from the show page, as Playbill rows carry them. Rides in
    the cache JSON with the row, so a cache-held show keeps its credits."""
    people = extract_house_credits(text, title)
    if people:
        item["people"] = people


def parse_house_pages(house: House, source: Source, text: str) -> list[dict[str, Any]]:
    listings = [(source.url, text)]
    for url in house.extra:
        page = _fetch(url)
        if page:
            listings.append((url, page))
    if house.season:
        for base, page in list(listings):
            for url in _links(page, base, house.season)[:3]:
                season_page = _fetch(url)
                if season_page:
                    listings.append((url, season_page))
    shows: dict[str, str] = {}
    for base, page in listings:
        for url in _links(page, base, house.link):
            shows.setdefault(_show_key(urlparse(url).path), url)
    items, seen = [], set()
    for url in list(shows.values())[:40]:
        page = _fetch(url)
        if not page:
            continue
        title = clean_title(_page_title(page), house)
        text = _page_text(page)
        run = run_after_title(text, title)
        item = _item(house, title, url, run) if run else None
        if item and L.normalized_dedupe_title(title) not in seen:
            seen.add(L.normalized_dedupe_title(title))
            _credit(item, text, title)
            items.append(item)
    return items


def parse_house_wp(house: House, source: Source, text: str) -> list[dict[str, Any]]:
    """WordPress pages feed (the Lortel): keep pages whose run is followed by the venue name —
    mainstage productions; streaming readings and development programs say "Streaming"."""
    import json
    items, seen = [], set()
    for page in json.loads(text):
        body = _page_text(page.get("content", {}).get("rendered", ""))
        body = re.sub(r"\[/?vc_[^\]]*\]", " ", body)  # WPBakery shortcodes left in the content
        title = clean_title(page.get("title", {}).get("rendered", ""), house)
        for m in re.finditer(re.escape(house.venue_after or ""), body):
            run = parse_run(body[max(0, m.start() - 120):m.start()])
            if run:
                item = _item(house, title, page.get("link", ""), run)
                if item and item["external_id"] not in seen:
                    seen.add(item["external_id"])
                    _credit(item, body, title)
                    items.append(item)
                break
    return items


# A guest booking (rental) shorter than this is a one-off event, not a production worth a row.
_GUEST_MIN_DAYS = 7


def parse_house_elfsight(house: House, source: Source, text: str) -> list[dict[str, Any]]:
    """Elfsight event-calendar feed (The Flea). The house's own and resident-company productions
    are kept; guest bookings only when they run a week or more (most are a night or a weekend)."""
    import json
    widgets = json.loads(text)["data"]["widgets"]
    settings = next(iter(widgets.values()))["data"]["settings"]
    types = {t["id"]: t["name"] for t in settings.get("eventTypes", [])}
    items, seen = [], set()
    for ev in settings.get("events", []):
        kinds = " ".join(types.get(t, "") for t in ev.get("eventType", [])).upper()
        try:
            start = dt.date.fromisoformat(ev["start"]["date"])
            end = dt.date.fromisoformat((ev.get("end") or ev["start"])["date"])
        except (KeyError, TypeError, ValueError):
            continue
        own = "PRODUCTION" in kinds and "GUEST" not in kinds
        if not own and (end - start).days + 1 < _GUEST_MIN_DAYS:
            continue
        title = clean_title(ev.get("name", ""), house)
        title = re.sub(r"\s*•.*$", "", title)        # "The Worthy • Juneteenth": the series tag
        run = {"start": start, "end": end, "precision": "exact", "kind": "range",
               "label": run_label(start, end)}
        item = _item(house, title, "https://theflea.org/calendar", run)
        if item and ev.get("id") and ev["id"] not in seen:
            seen.add(ev["id"])
            item["external_id"] = f"{house.id}:{ev['id']}"
            if not own:
                item["description"] = f"Guest production at {house.name}. {item['date_label']}"
            items.append(item)
    return items


def parser_for(house: House):
    def parse(source: Source, text: str) -> list[dict[str, Any]]:
        fn = {"wp": parse_house_wp, "elfsight": parse_house_elfsight}.get(house.mode, parse_house_pages)
        return fn(house, source, text)
    return parse


def importer_for(house: House):
    def import_house(conn, source: Source) -> int:
        return L.import_with_cache(conn, source, CACHE_DIR / f"{house.id}.json", parser_for(house),
                                   must_contain=house.must_contain)
    import_house.__name__ = f"import_{house.id}"
    return import_house
