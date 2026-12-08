# Cultural Calendar Project Skill

Use this skill when working on the Cultural Calendar in this workspace.

## Purpose

Cultural Calendar is an editorial planning tool for The New Yorker. It tracks culturally
significant upcoming items across a rolling ~18-month horizon (see Date policy) — film,
television, theatre, art (now including major London/Paris institutions), music, opera, and
New York-focused ballet.

The goal is not comprehensive listings. It is a useful forward-looking editorial horizon —
reviews, profiles, Talk pieces, Goings On coverage, and longer-lead planning. Favor signal
over volume.

## Workspace

- `cultural_calendar/` — the package:
  - `core/` — config (paths, dates, the `Source` dataclass) and HTML parsers.
  - `legacy.py` — the engine plus all per-source parse/import logic.
  - `sources/base.py` — the four fetch tactics + `SourcePlugin`.
  - `registry.py` — declarative `id → tactic → importer` dispatch and per-source health ranges.
  - `cli.py` / `__main__.py` — run loop, dedupe, render, drift warnings.
  - `capture/README.md` — how to refresh the capture-fixture sources by hand.
- `sources.json` — the source list.
- `tests/` — pytest suite (dates, credits/discipline, registry/health, parsers).
- `data/` — generated: `calendar.db`, `toy-calendar.html`, `raw/`, `details/` (all gitignored).
- `moma_capture/`, `frick_capture/`, `met_capture/`, `met_opera_capture/`, `carnegie_capture/`,
  and per-venue capture fixtures (`armory_capture/`, `tate_capture/`, `serpentine_capture/`,
  `grand_palais_capture/`, …) — committed fixtures; see `CAPTURE_FIXTURE_SOURCES`.
- `handover.md` — fuller architecture map and session history.
- `toy_calendar.py` — back-compat shim for `python3 -m cultural_calendar`.

Run: `python3 -m cultural_calendar [--source ID] [--reset]`. Tests: `python3 -m pytest`.
Needs Python 3.10+ (macOS's `/usr/bin/python3` is 3.9). Both iMacs are Apple silicon. On Tribeca use
the repo's `.venv` (`.venv/bin/python -m pytest -q`). A Mac migrated from Intel keeps a dead x86
Homebrew in `/usr/local` ("Bad CPU type in executable"): use native `/opt/homebrew`.

## Architecture and automation

Every source maps to one of four fetch **tactics**, dispatched from `registry.py`:

- `json_api` — configured request → JSON (TMDb, TVMaze, Carnegie/Algolia, NY Phil/CloudFront).
- `html` — `fetch_text` → parser, optionally hydrating detail pages (Broadway.org, IBDB,
  Playbill, the museum framework, Met Opera, NYCB, Metacritic, LACMA).
- `embedded_json` — fetch HTML, extract an embedded JSON blob (Gagosian Next.js, Guggenheim
  WordPress JSON, New Museum GraphQL).
- `capture` — read a committed fixture (MoMA, Frick, Park Avenue Armory; Met museum and Met
  Opera also fall back to a self-refreshing fixture when their live `html` parse comes back
  empty on a blocked IP). The Armory is Cloudflare-bot-walled with no scriptable path at all,
  so its `armory_capture/armory-events.json` is hand-maintained — refresh each season from the
  live current-season page via a browser.

**Deployment:** the repo is `culture-calendar/culture-calendar.github.io`, published at
https://culture-calendar.github.io. A weekly GitHub Actions cron (`.github/workflows/
weekly-refresh.yml`) runs the tests, refreshes every source, and redeploys the page.
`TMDB_API_KEY` is a repo Actions secret. Per-source failures are isolated, and a source whose
row count falls outside its `EXPECTED_ROWS` range prints a drift warning.

**The repeatable procedure for a JS or anti-bot source** (this is the core skill): open it in
the browser, find the real data — a dedicated upcoming URL, embedded JSON, or the backend API
the page calls — then script that endpoint directly in Python. Carnegie Hall (Algolia) and NY
Phil (a CloudFront events API) were both cracked this way and need no browser at refresh time.
Only fall back to a committed fixture when there is genuinely no scriptable path.

## Operating rules

- Keep source facts separate from interpretation: `items` holds normalized calendar rows,
  `item_details` holds scraped detail text, `item_model_enrichment` is reserved for future
  model-generated summaries/tags/notes.
- Do not commit secrets. TMDb needs `TMDB_API_KEY` in the environment.
- Prefer source-specific parsers over generic link scraping — generic scraping repeatedly
  let stale/current pages into the calendar.

## Date policy

The calendar is forward-looking. A row appears in dated items only with a future
start/opening/release/premiere date within the horizon — `config.end_date()`, a rolling
~18-month window (floored at `2026-12-31`, overridable with `CALENDAR_END_DATE`). `config.today()`
is anchored to America/New_York. Always gate on `end_date()`/`today()`, never a hardcoded year.

Vague planning rows are allowed only on a genuine future signal (`Fall 2026`, `Summer 2026`,
`2026`) from a forward-facing context; they go to **"On the horizon."** Never let a `Through…`,
`Ongoing`, or `Closes…` label become a primary planning date, and never treat "currently
running, date unknown" as undated-future.

## Fetching

`fetch_text` sends a full browser header set, **falls back to curl on a 403** (some sources,
e.g. Metacritic, TLS-fingerprint `urllib3`), and **retries on a 429** honoring `Retry-After`.
It also retries a 403 with a plainer UA (Tate's WAF blocks the Chrome/125 Client-Hints string).

**Integrity rule — a failed scrape makes data STALE, never empty.** For bot-walled/flaky sites
(Serpentine, Park Avenue Armory), `fetch_valid_page` returns `None` on a challenge / redirect /
truncated / wrong-shape page, and the importer then serves the committed last-good cache and
records a `stale` status instead of publishing zero. The cache is overwritten only after a clean,
validated fetch (separate "fetch" from "publish"); a good run merges live results with the cache
(`merge_by_title`) so a known future item never vanishes. Zero imports are valid only after a
clean fetch of the expected shape. (404 on a paginated crawl = end-of-pages, not a block.)

**The integrity rule's blind spot — and the fix (Oct 2026).** "Stale, never empty" also hides
breakage: six parsers broke silently for weeks behind their caches. So:
- **Empty vs broken.** On an empty parse `import_with_cache` re-parses with the future filter off
  (`_count_listed`): records recognized → `ok`, "0 upcoming, page lists N" (a quiet venue);
  none → `stale`, "page fetched but nothing recognizable" (the site changed — fix the parser).
  A quiet fetch re-dates the existing cache even when every cached show has opened (it loads
  empty). Otherwise a quiet venue looks overdue indefinitely, which is what happened to Lisson in Nov 2026.
- **Judge a source by its run status, never its row count** — counts include cached rows.
- **Who refreshes what.** GitHub weekly; `registry.MAC_REFRESHED` (sites that refuse GitHub's
  runners) by the Sunday launchd job on the Pennington iMac (`tools/mac_refresh.sh`);
  `registry.BROWSER_CAPTURED` (bot-walled for every script) in the monthly Claude-in-Chrome
  session. Add a source to the right set when you find it blocked.
- **Labels describe the data, not the fetch.** `registry.relabel_by_capture_age` (run loop) re-labels
  Mac-refreshed sources refused by GitHub, and all browser-captured sources, by their capture's age:
  within 15 / 45 days → `ok` ("refreshed from the Pennington Mac on Oct 3" / "browser capture of Oct 3");
  older → `stale` with the age. An unreadable page is never re-labelled. So "stale" on the page means
  something genuinely needs refreshing, and matches the alert.
- **Alarm.** `tools/refresh_alert.py` (in the workflow) keeps one `refresh-alert` GitHub issue for
  unreadable pages, unexpected failures, and overdue caches (`capturedAt` > 15 / 45 days).
- **"Overdue Mac refresh" ≠ Mac job down.** `git log` the "Weekly Mac refresh" commits and see which
  `*_capture` files each touched. If the job runs but one cache never changes, that source fails on
  the Mac too.
- **Diagnose a stale source** by first opening it in a browser and seeing where it lands. Sites
  move: `lissongallery.com` → `lisson.com` (Nov 2026), and the old domain served scripts a
  Cloudflare challenge instead of a redirect. Then run it from the Mac: works there → GitHub is refused (add to
  `MAC_REFRESHED`); fails there too → look at the page — usually a site change (new link format,
  redesigned cards, a JS-rendered list with a WordPress REST feed behind it), occasionally a
  season ending or a bot wall for everyone (→ `BROWSER_CAPTURED`).

## Film (`tmdb_movies`)

TMDb discover, US releases. Require a real US theatrical/limited release
(`with_release_type=2|3`) — this excludes pure direct-to-streaming films (TMDb release type 4),
which is the quality gate (most prestige streaming films still get an awards-qualifying limited
theatrical run and are caught). Coverage is **two passes** so the whole horizon is represented,
not just the buzzy near term: a global popularity slate (`TMDB_GLOBAL_FILMS`) plus a per-month
walk taking each month's top releases (`TMDB_PER_MONTH`), deduped by id. Every kept film is
credit-enriched (director/writer/cast).

## Television (`tvmaze_full_schedule`)

A signal feed, not an episode dump. Keep new-series premieres, season premieres,
limited-series launches, and major streamer/network events; drop ordinary mid-season episodes.

`/schedule/full` includes streaming (web channels), so a premiere's `network` may be null and
the platform lives on `webChannel`. `is_relevant_tv_episode` admits non-US shows only on a
**global-streamer allowlist** (`major_global_streamers`) — **watch for streamer name drift**:
TVmaze renamed Apple's service "Apple TV+" → "Apple TV" (Apple's 2025 rebrand), which silently
dropped every Apple premiere until the allowlist was updated. If a marquee streamer's shows
vanish, check the live `webChannel.name` against the allowlist *and* the `major_platforms`
score map first. Non-English shows pass only as **prestige globals**: on a `major_global_streamers` service,
type Scripted or Documentary, and `tv_importance_score` ≥ `NON_ENGLISH_MIN_SCORE` (90) — so
Netflix's *One Hundred Years of Solitude* gets in; foreign reality and broadcast TV stay out.

## Theatre

**Broadway** comes from two sources, deduped by `dedupe_theatre` (priority
`broadway_org > ibdb > playbill_broadway > playbill_offbroadway > bam > pac > shed > armory > houses`):

- `broadway_org` is canonical for opening dates but is a near-term "now playing / on sale"
  list. Follow its detail pages; store First Preview / Opening / Closing dates; use Opening as
  the main date and Closing as `date_end`.
- `ibdb` (ibdb.com/shows) is the forward-looking companion — it carries announced 2026–27
  productions before they're on sale. `import_ibdb` scopes to the **"Current & Upcoming"**
  section (skip the embedded "Opening Nights in History" block), pre-filters carried-over
  long-runs, and reads each detail's Opening Date (firm `Mon DD, YYYY` → exact; vague
  `Mon YYYY` → month precision; TBD/year-only → skipped). Credits via `extract_theatre_principals`.

Exclude carried-over long-running shows by **date** (`broadway_already_open`: opening date in
the past = a carried-over run, not upcoming — e.g. Chess opened Nov 2025).
`CARRIED_OVER_BROADWAY_TITLES` (Wicked, Hamilton, The Lion King, Chicago, Aladdin, Hadestown,
The Book of Mormon, Operation Mincemeat, Titaníque, …) is only a backstop.

**Off-Broadway** is the Playbill Off-Broadway aggregator plus the houses' own sites. Playbill
only lists about two months ahead (Dec 2026: eight shows, the last opening Feb 2), so a show
announced for late winter or spring — Man to Man at the Lortel — never reached the calendar.
No dated aggregator exists (offbroadway.com is a poster reel; BroadwayWorld is news plus running
shows), so `cultural_calendar/theatre_houses.py` reads 33 houses directly:

- **One generic importer, one `House` entry per venue.** `mode="pages"` fetches the house's
  season/listing page (plus `extra` pages and linked `season` pages one level down), follows
  show links matching `link`, takes each page's og:title/h1 as the title (`clean_title` drops
  the house name, bylines, trailing dates, ALL CAPS) and reads the run stated just after the
  title (`run_after_title` → `parse_run`). `mode="wp"` (the Lortel) reads the WordPress pages
  feed and keeps a page only when its run is followed by `venue_after` ("Lucille Lortel
  Theatre"), which leaves out streaming readings. `mode="elfsight"` (The Flea) reads the boot
  feed of the Elfsight calendar widget on its Squarespace calendar page — the page itself looks
  empty to a script, which is why The Flea was first wrongly listed as having nothing upcoming.
  The Flea's own and resident-company productions are kept; guest bookings only if they run a
  week or more.
- **`parse_run`** knows "Feb 21 – Apr 18, 2027", "December 1-15, 2026", "Jan 13-24, ’27",
  Signature's "02.16.27–03.28.27", year-less ranges (nearest year; a guessed-year run over 180
  days is distrusted, any run over 400 days rejected), "Performances/Previews begin <date | Month
  YYYY | Spring YYYY>", and an "Opening night" date inside the run, which becomes the row's date.
- **`_item` filters:** one-night runs (events), titles matching `_NOT_A_PRODUCTION` (galas,
  readings, classes, showcases…), and anything starting before today + `lead_days`. TFANA and
  the New Group state the *remaining* run of a show in previews, so they use `lead_days=7`.
  City Center routes dance bookings (`dance` regex) to category `ballet`.
- **Credits** (`theatre_credits.extract_house_credits`, Dec 2026). House rows used to carry no
  credit line at all. The show page's own byline is read first — the credit labels right after
  the title ("Faydra by Sarah Ruhl directed by Les Waters with April Matthis, …", ALL CAPS
  bylines, "Written and directed by", several authors) — then a label-first grid ("Playwright
  Eugène Ionesco … Director Diane Paulus"), then labelled prose, only from the top of the page
  and only for empty roles. Bios ("Talene Monahon (Playwright) is …") cut the page off: a bio's
  "directed by David Cromer" is another show. Precision over recall — sponsors, producers,
  "based on the book by", prose cast and award honorifics are refused, and an unpunctuated
  run of four capitalised words yields nothing rather than a merged name. Credits ride in the
  cache JSON with the row, so they appear as each house's cache is next refreshed.
- **Dedupe.** `dedupe_theatre` has a second pass: contained titles ("Clubbed Thumb's The Family
  Dog" vs "The Family Dog") starting within 60 days of each other — or either undated — are one
  production, and the better-ranked source wins (aggregators outrank houses: they carry opening
  nights and credits). Between two *house* rows the window is 14 days, so a co-production listed
  by both houses merges but two Hamlets in one season don't.
- **The Public** (with the Delacorte / Free Shakespeare in the Park) is Cloudflare-walled to
  every script, so it is `captured=True`: `offbroadway_capture/public_theater.json` is refreshed
  in the monthly browser session (capture/README.md). Every other house's cache is refreshed by
  the weekly run.
- **Covered elsewhere:** the Mitzi Newhouse (via LCT), City Center Stage II (via MTC and City
  Center), Park Avenue Armory, PAC NYC and BAM (their own sources).
- **Not covered, and why (Dec 2026):** Minetta Lane (no listing of its own; Audible's theater
  page lists nothing), Rattlestick (renovating),
  Astor Place (Blue Man only — an open run), Westside, New World Stages and the SoHo Playhouse
  (commercial running shows, which Playbill covers), and La MaMa, the Kitchen, Keen, York,
  Japan Society and the Bushwick Starr (not added: small, JavaScript-only or mostly
  non-theatre). Add a house by appending a `House(...)` entry and a `sources.json` row, then run
  `--source <id>` and read what it finds.

- Admit a Playbill Off-Broadway card only with a future **opening or preview** date. A card
  showing only `Closes …` is still-running — skip it. Never read an opening date off a closing
  field (`extract_offbroadway_open_date` honors only opening/preview verbs).
- BAM: keep discrete future-dated events and the fall festival (Next Wave) as a season row;
  drop year-long umbrellas and past/current seasons.
- Playbill Broadway cards are not safe as rows (they expose current status / closing dates,
  not openings).

## Art

Museum pages mix current, ongoing-collection, and future exhibitions — always be
section-aware, and list **newly-opening shows only** (never currently-on-view).

- **The Met** (`met_exhibitions`): parse only the `Upcoming Exhibitions` section; require a
  future start; skip `Through…`/`Ongoing`. For an open-ended label (`July 25, 2026–Ongoing`)
  use the opening date and keep the label as detail. `metmuseum.org` 429s datacenter/CI IPs,
  so a successful fetch refreshes `met_capture/met-exhibitions.json` and a blocked fetch falls
  back to it — the Met always appears, and the fixture self-refreshes from any non-blocked IP.
- **MoMA** (`moma_exhibitions`): parse the **"Upcoming exhibitions"** section only
  (`moma_upcoming_section` bounds it at the "Installations and projects" heading), keep
  `/calendar/exhibitions/<digits>` links, future exact/vague openings only; drop
  `Through…`/`Ongoing`; normalize sponsor prefixes to the editorial subject (`Hyundai Card
  FirstLook: Joan Snyder` → `Joan Snyder`). Date patterns are **year-agnostic (`\d{4}`)** — do
  not reintroduce hard-coded years. moma.org **still 403s scripts**, so it's browser-capture:
  the live path is behind `MOMA_LIVE` (default off) and falls back to
  `moma_capture/moma-exhibition-links.json`; refresh via Claude-in-Chrome.
- **Other museums/galleries** (`MUSEUMS` + `parse_museum_listing` + `hydrate_museum_dates`):
  scrape each venue's **upcoming** listing, hydrate each detail page for the opening date
  (`extract_exhibition_window`, title from `og:title`), keep future-in-horizon. Where a listing
  has `<section id="upcoming">` (Whitney-style), scope to it and keep undated upcoming shows as
  horizon items. **Galleries are NY-only** (Pace, Gagosian filter to New York).
  - Wired directly: Met, MoMA, Whitney, Brooklyn Museum, MOCA, LACMA, Pace, Gagosian,
    Guggenheim, New Museum, Frick, **Marian Goodman** (`import_marian_goodman` — its own
    `/exhibitions/` listing is server-rendered; NY-only, future-opening, cache-backed).
  - Wired via the **Ocula** browser-capture aggregator (`import_ocula`; NY major-gallery
    allowlist that excludes Gagosian/Pace since those are scraped directly, so no dedup):
    White Cube, Gladstone, Lehmann Maupin, David Zwirner, Hauser & Wirth, Sprüth Magers, Sean Kelly,
    etc. — the JS/RSC gallery sites that resist direct scripting. (Lisson and Tanya Bonakdar are
    scraped directly instead: `import_lisson` reads `lisson.com/exhibitions`.) Allowlist keys must
    match Ocula's **`gallery_slug`** exactly. `sprueth-magers` vs Ocula's `spruth-magers` silently
    dropped Sprüth Magers until Nov 2026. If a major gallery is missing, compare the slugs. Ocula Cloudflare-walls
    scripts, so it's a browser-capture fixture (`ocula_capture/`, refresh via Claude-in-Chrome).
- **International art (London/Paris)** — a deliberate scope expansion beyond NY.
  - **Live (scriptable):** V&A (schema.org microdata; `import_va`), Tate Modern and Tate Britain
    (whats-on cards, UK day-first dates; `import_tate`), Fondation Louis Vuitton — **now browser-captured** (Nov 2026:
    `/en/programme/a-venir`, the last server-rendered surface, became the same Akamai SPA shell as
    the rest of the site; `import_flv` still tries it and serves `flv_capture/` when walled). `fetch_text`
    retries a 403 with a plainer UA before curl, since Tate's WAF blocks the Chrome/125 UA.
    Serpentine (`import_serpentine`) crawls /whats-on/ + /whats-on/page/N/ teaser cards (future
    exhibitions can sit on page 2+), filtering to the "Exhibitions" category.
  - **Capture fixtures (hand-refresh each season; see `CAPTURE_FIXTURE_SOURCES`):** National
    Portrait Gallery (London); Centre Pompidou (off-site "Constellation"), Grand Palais, Musée
    d'Art Moderne de Paris (Paris) — Grand Palais/Pompidou are JS apps with no server-rendered
    listing, and MAM's site lists only current shows. The lesson (FLV/Serpentine): look for the
    smallest server-rendered surface (an "upcoming"/"à venir" page, or later pagination) before
    concluding a site needs a fixture.

Name exhibitions for the artist/subject; we generally don't care about the curator.

## Music

Two lanes, NYC-first / nationally-notable, never a firehose. The render splits them into
**Music · Concerts** and **Music · Albums** (`CONCERT_MUSIC_SOURCES`).

- **Albums** (`metacritic_albums`): Metacritic's Upcoming Album Release Calendar. Keep firm
  dates and the anticipated vague-date section ("2026", "Dec 2026", "TBA"). Notable artists
  (`NOTABLE_MUSIC_ARTISTS`) are boosted in `importance_score`, not used to filter. The album
  artist is in the title, so it is not repeated as a credit.
- **Concerts**, NYC-only (`CONCERT_MUSIC_SOURCES`):
  - `nyphil_concerts` — NY Philharmonic via its public CloudFront events API
    (`import_nyphil_api`, through `fetch_text`'s curl fallback). The API pre-collapses
    multi-night runs into one event with a `DateDescription` range; `NYPHIL_NON_NYC` drops the
    summer Bravo! Vail residency and other out-of-town venues.
  - `carnegie_hall` — Carnegie's own programming via direct Algolia query (`import_carnegie`);
    marquee halls only, rental-mill events dropped. `carnegie_hall_label` maps the Algolia
    `facility` to a specific hall — "Stern Auditorium, Carnegie Hall" / "Zankel Hall, Carnegie
    Hall" (Weill Recital Hall stays excluded — it's almost all rentals).
  - `bargemusic` — Bargemusic via its WordPress **Tribe Events** REST API (`json_api`,
    scriptable, but GitHub's runners are refused since Nov 2026, so it is `MAC_REFRESHED`).
  - `merkin` — Merkin Hall / Kaufman Music Center. Parse the **paginated buy-tickets list**
    record-by-record (`/mch/buy-tickets-default/` — the old `/mch/buy-tickets/` 404s to scripts since Dec 2026 — then `/P20`,`/P40`… until a
    page is empty or past the horizon), dates inline per `<div class="event">`. **Filtered to
    Kaufman-presented** (presenter contains "Kaufman Music Center", incl. co-presentations) —
    Merkin's calendar is mostly external rentals, dropped (same call as Carnegie's Weill).
    GitHub's runners are refused since Nov 2026, so it is `MAC_REFRESHED`.
  - `alice_tully` — Alice Tully Hall via the **Chamber Music Society of Lincoln Center**
    at-Lincoln-Center season; event pages carry `swiftype` metas (`internal_title`,
    `start_date`, `venue`), filtered to `venue == "Alice Tully Hall"`. (LC's own venue page is
    an unscriptable SPA — see the Lincoln Center note below.)
  - `jalc` — Jazz at Lincoln Center (Rose Theater / The Appel Room); season pages list
    `jazz.org/concert/<slug>`, each detail a schema.org `Event` with `startDate` (shared
    `_jsonld_event`).
  - `summer_city` (multidiscipline — its music rows land here) — see Lincoln Center note.

Tours are **deferred** (launch data is API-key-gated: Ticketmaster/Songkick/Bandsintown).

### Lincoln Center is a campus, not one source

`lincolncenter.org` is both a presenter and host for ~11 resident orgs, and its own site has
**no scriptable calendar** (`/v/calendar` 404s; `/calendar` 302→`/home`; Cloudflare SPA). So
each venue routes to its **resident organization** (deeper, scriptable season data): Geffen
Hall→`nyphil_concerts`, Alice Tully→`alice_tully` (CMS), Met Opera House→`met_opera_2026_27` /
`nycb_seasons` / `abt`, Rose Theater & Appel Room→`jalc`. LC-the-presenter's only scriptable
surface is its **festival landing pages** (plain HTML, unlike the calendar): `summer_city`
two-passes `/series/summer-for-the-city` — subseries `/s/<label>` taxonomy tags + per-card
`<h4 class="event-date">` events — and keeps **marquee performances** via a denylist of
participatory subseries (Silent Disco, World at Play, Kids/Teens/Families, wellbeing, social
dance). Category from the per-event discipline icon.

## Opera and dance

Dance uses the category key **`ballet`** (it renders as "Dance"). Use `ballet`, not `"dance"` —
a `"dance"` key produces a stray duplicate section. (`joyce`, `abt`, and SFTC dance rows all use
`ballet`.)

- `met_opera_2026_27` — Met Opera season; season-year date normalization. Like the Met museum,
  `metopera.org` serves CI/datacenter IPs a JS shell that parses to 0 links, so a good fetch
  refreshes `met_opera_capture/met-opera-season.json` and an empty parse falls back to it — the
  season always appears on the live page, and the fixture self-refreshes from any non-blocked IP.
- `nycb_seasons` — New York City Ballet; keep discrete future-dated programs.
- `abt` — American Ballet Theatre. No Event JSON-LD; season pages link each performance as
  `/event_dates/<ballet>-<YYYY-MM-DD>-<time>/`, so **the ISO date is in the slug** — group by
  ballet, earliest in-horizon = opening, label the run, title from each `/events/<slug>/`
  `og:title`. Venue from the season page (Met Opera House summer; Koch spring/fall).
- `joyce` — The Joyce Theater (dance). Season page → per-performance `/performances/<co>` detail,
  hydrate the JSON-LD `startDate`.

## Presentation

The render (`render_html`) is **month → category**, on a styled editorial "sheet":

- Within a category, order by a **hidden** within-source relevance percentile. Do not show the
  relevance number, the precision column, or the source.
- Each entry shows a **role-aware credit line** (`format_credits`): "Directed by … · Written
  by … · With …". TV credits are **Creator (pilot writer) + leads only** — drop Executive
  Producer, but keep an explicit "Showrunner" when a source labels one.
- **Music renders as two columns** (date + title), split into Concerts and Albums.
- Undated future signals go to **"On the horizon."**

## Verification

After parser changes:

```bash
python3 -m py_compile cultural_calendar/legacy.py
python3 -m cultural_calendar --source SOURCE_ID
python3 -m pytest
sqlite3 data/calendar.db "select source_id,title,date_start,date_label,date_precision \
  from items where date_start is null order by source_id,title limit 100;"
```

Before handing off, confirm:

- No old/current/closing-only rows in undated planning (art or theatre).
- Theatre rows use the opening date — never a preview or closing date.
- Broadway and IBDB don't double-list the same production (dedupe works).
- `data/toy-calendar.html` regenerated.

Preview locally: `python3 -m http.server 8765 --bind 127.0.0.1` →
`http://127.0.0.1:8765/data/toy-calendar.html`. Canonical view is the live Pages URL.
