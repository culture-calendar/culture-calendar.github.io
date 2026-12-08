# Capture tier — refresh procedure (no Playwright)

Most sources refresh unattended (HTTP + `requests`, including the JSON APIs for TMDb, TVMaze,
Carnegie/Algolia, and **NY Phil**). A few art sources cannot be fetched by any script — their
data is server-rendered behind bot protection that 403s `requests`/`curl`, so they're
refreshed by hand through a real browser (Claude-in-Chrome):

| Source | Why it needs a real browser | Fixture |
|--------|-----------------------------|---------|
| MoMA   | Akamai-style bot check serves a contentless shell / 403 to non-browser clients; data is in the page HTML, no API. | `moma_capture/moma-exhibition-links.json` |
| Frick  | Yottaa returns HTTP 418 / blank to automated Chromium (headless and headful). | `frick_capture/frick-exhibitions.json` |
| Ocula  | Cloudflare-walls scripts (curl/requests 403); a real browser passes. Aggregates major-gallery NY shows + fairs. | `ocula_capture/ocula-ny.json` |
| Park Avenue Armory | Cloudflare bot wall. Hand-maintained items; re-check the current-season page and bump `capturedAt`. | `armory_capture/armory-events.json` |
| Met Opera | Since Sept 2026 metopera.org serves a JavaScript bot check to every script, home IP included; the season index `/season/2026-27-season/` was also removed (404). | `met_opera_capture/met-opera-season.json` |
| Fondation Louis Vuitton | Since Nov 2026 `/en/programme/a-venir` (once server-rendered) is the same Akamai SPA shell as the rest of the site; no feed or API. `import_flv` still tries the page and serves the fixture when walled. | `flv_capture/flv-exhibitions.json` |
| The Public Theater | Cloudflare-walls every script, home IP included; a real browser passes. Covers the Delacorte (Free Shakespeare in the Park). The importer still tries `publictheater.org` and serves the fixture when walled. | `offbroadway_capture/public_theater.json` |

**Cadence and alerting.** These seven are refreshed in the monthly Claude-in-Chrome session (first
Saturday). `registry.BROWSER_CAPTURED` lists them; if any fixture's `capturedAt` is more than 45
days old, the weekly GitHub run opens a `refresh-alert` issue. Sources that only refuse GitHub's
runners are refreshed unattended by the Sunday Mac job instead (`tools/README-mac-refresh.md`).

We tried headless Playwright; it worked only for MoMA and not Frick, for a heavy dependency.
Since the cadence is seasonal, these are refreshed by hand through **Claude-in-Chrome**
(a real, trusted browser session). The importer then parses the fixtures as before.

## How to refresh (run inside the connected browser)

### MoMA — `https://www.moma.org/calendar/exhibitions`
Run this in the page via the Chrome `javascript_tool`, then write the result to
`moma_capture/moma-exhibition-links.json` as `{capturedAt, url, exhibitionLinks:[{text,href}]}`.
Build `href` from the id (the DOM returns raw URLs blocked by the MCP):

```js
(() => {
  const seen = new Set(), out = [];
  for (const a of document.querySelectorAll('a[href*="/calendar/exhibitions/"]')) {
    const m = (a.getAttribute('href')||'').match(/\/calendar\/exhibitions\/(\d+)/);
    if (!m || seen.has(m[1])) continue; seen.add(m[1]);
    let card = a; for (let i=0;i<4;i++){ card = card.parentElement || card; if (card.innerText.length>40) break; }
    out.push({ id:m[1], text:a.innerText.replace(/\s+/g,' ').trim(),
               cardText:card.innerText.replace(/\s+/g,' ').trim().slice(0,160) });
  }
  return out;            // reconstruct href = `https://www.moma.org/calendar/exhibitions/${id}`
})();
```

### Frick — `https://www.frick.org/exhibitions`
Get the page text (`get_page_text`), read the entries under the **UPCOMING** heading
(title + "Month D, YYYY to Month D, YYYY"), and write them to
`frick_capture/frick-exhibitions.json` as `{capturedAt, source, note, exhibitions:[{title,start,label}]}`.
`parse_frick_capture` keeps only future openings within the horizon, so out-of-horizon 2027
entries can be listed safely.

### Ocula — major NY galleries + fairs
Two pages, both in the connected browser:
- Exhibitions: `https://ocula.com/cities/usa/new-york-art-galleries/exhibitions/?gallery-type=gallery&date=upcoming`
- Fairs: `https://ocula.com/art-fairs/`

For each, run the snippet below and write the rows to `ocula_capture/ocula-ny.json` under
`exhibitions` / `fairs` as raw `{href|slug, gallery_slug, text}`. The importer
(`parse_ocula_exhibitions` / `parse_ocula_fairs`) does all parsing — allowlist
(`OCULA_MAJOR_GALLERIES`, which excludes Gagosian/Pace since we scrape those directly),
New-York filter, future-only, and date parsing — so the fixture is just the raw capture.

```js
[...document.querySelectorAll('a[href*="/art-galleries/"][href*="/exhibitions/"], a[href*="/exhibition-previews/"]')]
  .map(a => { const h=a.getAttribute('href')||''; const m=h.match(/\/(?:art-galleries|exhibition-previews)\/([^/]+)\//);
    let c=a; for(let i=0;i<7;i++){ if(!c.parentElement)break; c=c.parentElement; if(/\d{1,2}\s+[A-Za-z]+.*20\d{2}/.test(c.textContent))break; }
    return m ? {href:h, gallery_slug:m[1], text:c.textContent.replace(/\s+/g,' ').trim().slice(0,200)} : null; })
  .filter(Boolean);
```

Use `textContent` here, not `innerText`: Ocula styles artist names `text-transform: uppercase`,
and `innerText` returns them in capitals. (MoMA is the opposite: it needs `innerText` for spacing.)

**Discipline:** an empty/blocked capture must never overwrite a good fixture — if the page
didn't render, leave the existing JSON in place.

### Met Opera — `https://www.metopera.org/season/tickets/explore-by-opera/`
The listing has no dates, so verify each production against its own page from inside the
browser session (same-origin `fetch` carries the session's cookies past the bot check). Run in
the connected tab, then compare with `met-opera-season.json`; if the runs match, bump
`capturedAt` (and fix any moved `source_url`); if a production is added or its run changes,
edit that item. Return the rows in chunks (`window.__metd.slice(...)`) — tool output truncates.

```js
await (async () => {
  const links = [...new Set([...document.querySelectorAll('a[href*="/season/2026-27-"]')].map(a => a.href)
    .filter(h => /\/season\/2026-27-(season|special-presentation)\/[^/?#]+\/?$/.test(h)))];
  const M = '(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\\.?';
  const re = new RegExp(`${M} \\d{1,2}(?:, 20\\d\\d)?(?:\\s*[–-]\\s*(?:${M} )?\\d{1,2})?(?:, 20\\d\\d)?`);
  window.__metd = [];
  for (const h of links) {
    const doc = new DOMParser().parseFromString(await (await fetch(h, {credentials: 'include'})).text(), 'text/html');
    const d = (doc.querySelector('main') || doc.body).innerText.replace(/\s+/g, ' ').match(re);
    window.__metd.push([h.split('/').filter(Boolean).pop(), d ? d[0] : '?']);
  }
  return JSON.stringify(window.__metd.slice(0, 11));
})()
```

### Park Avenue Armory — `https://www.armoryonpark.org/season-events/current-season/`
Hand-maintained items. Dated headings on the listing give the big productions; recital and
Artists Studio dates are on each event's own page (fetch them in-browser as for Met Opera).
If nothing changed, bump `capturedAt`.

### Fondation Louis Vuitton — `https://www.fondationlouisvuitton.fr/en/programme/a-venir`
Let the page render, then read each upcoming card (title, link, "From DD.MM.YYYY to DD.MM.YYYY";
European day-first dates). Write `flv_capture/flv-exhibitions.json` as `{capturedAt, items:[...]}`
with each item shaped like the existing ones: `title`, `date_start` (ISO), `date_label`
("Oct 9, 2026 – Mar 8, 2027"), `date_precision: "exact"`, `venue_or_platform: "Fondation Louis
Vuitton"`, `city: "Paris"`, `source_url` = `external_id` = the card's `/en/events/…` link (no
query string), `description: "Fondation Louis Vuitton, Paris"`, `importance_score: 15`. Shows
already open can stay; the importer drops past openings. If nothing new is announced, bump
`capturedAt`.

### The Public Theater — `https://publictheater.org/`
The homepage and `/your-2627-season/` (next year `/your-2728-season/`) link every production as
`/productions/season/<2627|ptp>/[<series>/]<slug>/`; Shakespeare in the Park shows are under
`…/sftc/`. In the browser, fetch each production page and read the run stated under the title
("February 18, 2027 - March 14, 2027", or "Spring 2027" for an unscheduled one). Skip forums,
readings, family one-offs and shows already running. Write
`offbroadway_capture/public_theater.json` as `{capturedAt, items:[...]}`, each item shaped like
`theatre_houses._item()` output: `title`, `category: "theatre"`, `date_start`/`date_end` (ISO, or
null for a season), `date_label` ("Feb 18 – Mar 14, 2027" / "Spring 2027"), `date_precision`
(`exact` or `season`), `venue_or_platform` ("The Public Theater", or "Delacorte Theater (Free
Shakespeare in the Park)"), `city: "New York"`, `source_url`, `external_id`
(`public_theater:/productions/season/…` without the trailing slash), `description`,
`importance_score: 13`. Easiest: list (title, path, run text, venue) and build the items with
`theatre_houses.parse_run` + `_item`, as the Dec 8, 2026 capture did. Once the summer's
Delacorte dates are posted, replace the "Summer 2027" runs with them.

### When Cloudflare asks for a human
Ocula sometimes holds the tab on "Just a moment..." with a "verify you are human" checkbox.
Claude must not tick it: ask Henry to complete it in the Chrome tab, then continue.
