"""Credits (playwright / director / leads) from an Off-Broadway house's own show page (Dec 2026).

Why: the house sources (theatre_houses.py) read only title + run, so every show that reached
the calendar from a house page alone had no credit line, while the Playbill / Broadway.org rows
had one. The houses do print the principals, in a few recurring shapes:

  byline under the title   "Faydra by Sarah Ruhl directed by Les Waters with April Matthis, …"
                           "Wold Meteor Written by Kate Attwell Songs by … Directed by Dustin Wills"
                           "WORK OF DEVOTION BY MIRANDA ROSE HALL DIRECTED BY SHAYOK MISHA CHOWDHURY"
  label-first grid         "Playwright Dominique Morisseau Director Kamilah Forbes" (Roundabout)
  prose                    "Written by Pulitzer Prize finalist and Tony® nominee Sarah Ruhl and
                            directed by Tony nominee Les Waters" (MTC)

The byline right after the show's own title is trusted first: it names this production's team,
where the page body also names other shows' people (bios, "previously directed by…"). The grid,
then prose, only fill a role the byline left empty. Precision over recall: a missing credit
reads as nothing; a wrong one ("Directed by Tony Award") reads as an error.
"""

from __future__ import annotations

import re

from .core.config import MONTH_RE

# Label -> roles. Longest first: "Written and directed by" must win over "directed by".
_LABELS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (r"written and directed by", ("Writer", "Director")),
    (r"adapted and directed by", ("Writer", "Director")),
    (r"written and performed by", ("Writer", "Cast")),
    (r"written by and starring", ("Writer", "Cast")),
    (r"book,? music,? (?:and|&) lyrics by", ("Writer",)),
    (r"music (?:and|&) lyrics by", ("Composer",)),
    (r"book (?:and|&) lyrics by", ("Writer",)),
    (r"written by", ("Writer",)),
    (r"(?<!the )book by", ("Writer",)),     # not "Based on the book by Annie Ernaux"
    (r"adapted by", ("Writer",)),
    (r"(?:music|songs) by", ("Composer",)),
    (r"lyrics by", ("Lyricist",)),
    # Not "Music Directed by" / "Musical Direction by" (the music director).
    (r"(?<!music )(?<!musical )(?:directed|direction) by", ("Director",)),
    (r"choreograph(?:ed|y) by", ("Choreographer",)),
    (r"starring|featuring|performed by", ("Cast",)),
    # The bare byline: "<Title> by Clare Barron", "GLORIA BY BRANDEN JACOBS-JENKINS" — not
    # "Produced by", "supported by", "Musical Direction by", "Based on the novel by".
    (r"by", ("Playwright",)),
)
# Capitalised words that put a "by" in someone else's credit: "Produced by Red Bull Theater",
# "Show art by Ben Wiseman". (Lowercase prose — "based on the play by", "released by" — is already
# out: a bare byline "by" must follow a capitalised title word.)
_NOT_BYLINE = re.compile(
    r"\b(?:produced|presented|supported|sponsored|underwritten|made possible|photo(?:graphy|s)?|"
    r"art|artwork|images?|illustrations?|commissioned|developed|inspired|created|conceived|"
    r"designed|hosted|curated|directed|direction|written|music|lyrics|book|songs|adapted|"
    r"choreograph(?:y|ed)|performed|translated|revised|edited|funded|powered|organized)\s*$", re.I)
_LABEL_RE = re.compile(r"(?<![\w’'])(?:" + "|".join(f"(?:{p})" for p, _ in _LABELS) + r")(?![\w’'])",
                       re.I)

# "with A, B and C" counts as cast only straight after a director/writer name in the byline
# ("… directed by Les Waters with April Matthis"), never "A Co-Production with Fiasco Theater".
_WITH_RE = re.compile(r"\s*,?\s*(?:with|featuring|starring)\s+", re.I)

# Honorifics in front of a name in prose: "Tony Award winner", "Pulitzer Prize finalist and Tony®
# nominee", "MacArthur Fellow", "playwright and actor". Skipped only when they end in a role noun,
# so "Written by Tony Kushner" keeps its Tony.
_HONOR_WORD = (r"(?:two|three|four|five)-time|Tony|Olivier|Pulitzer|Obie|Drama|Desk|Lortel|MacArthur|"
               r"Emmy|Grammy|Oscar|Academy|Award|Awards|Prize|Nobel|Award-winning|Tony-winning|"
               r"Obie-winning|Olivier-winning|award-winning|acclaimed|celebrated|renowned|beloved|"
               r"former|resident|British|Irish|American|French|German|the|and")
_HONOR_END = (r"winner|nominee|finalist|Fellow|playwright|director|writer|actor|actress|artist|"
              r"composer|choreographer|performer|star|auteur")
_HONOR_RE = re.compile(rf"(?:(?:(?:{_HONOR_WORD})[®,]?\s+)*(?:{_HONOR_END})[®,]?\s+(?:and\s+)?)+")

_PARTICLES = {"de", "van", "von", "da", "del", "della", "di", "du", "la", "le", "der", "den", "bin", "y"}
# A capitalised word that ends a name rather than continuing it.
_STOP = {
    "A", "An", "The", "And", "By", "With", "In", "On", "At", "For", "From", "Of", "To", "Now", "Full",
    "Songs", "Book", "Music", "Lyrics", "Directed", "Direction", "Written", "Adapted", "Based",
    "Translated", "Revised", "Featuring", "Starring", "Performed", "Produced", "Presented",
    "Choreography", "Choreographed", "Tickets", "Ticket", "Get", "Buy", "Previews",
    "Performances", "Extended", "Welcome", "Creative", "Team", "Cast", "Director", "Playwright",
    "Design", "Designer", "Scenic", "Costume", "Lighting", "Sound", "Season", "Mainstage", "Running",
    "Run", "Time", "Close", "Learn", "More", "Join", "Save", "Read", "Watch", "Additional",
    "Co-Production", "Production", "Developed", "Commissioned", "Originally", "World", "Premiere",
    "New", "York", "Off-Broadway", "Broadway", "Theater", "Theatre", "Company", "Presents",
    "Adaptation", "Translation", "Orchestrations", "Orchestrator", "Composer", "Lyricist",
    "Choreographer", "Set", "Projection", "Projections", "Video", "Hair", "Wig", "Wigs", "Makeup",
    "Props", "Dramaturg", "Casting", "Stage", "Manager", "Associate", "Assistant", "Press",
    "Photo", "Photos", "Photography", "Musical", "Original", "Story", "Concept", "Conceived",
    "Inspired", "Special", "Thanks", "Support", "Supported", "Sponsored",
    # Schedule words that follow a credit on a ticketing page: "Directed by Tina Satter Begins
    # March 3", "Directed by Arin Arbus When February 28".
    "Begins", "Begin", "Opens", "Opening", "Starts", "Runs", "When", "Where", "Through", "Until",
    "Dates", "Showtimes", "Schedule", "Info", "Information", "Location", "Venue", "Price", "Prices",
}
_MONTH_TOKEN = re.compile(rf"^(?:{MONTH_RE})\.?,?$", re.I)
# A capture containing one of these is an institution or an award, not a person. ("Tony" alone
# is a first name: "Tony Award" goes out on "Award", "Tony Kushner" stays.)
_JUNK = re.compile(r"\b(?:Awards?|Prize|Pulitzer|Obie|Fellow|Theat(?:er|re)|Company|"
                   r"Productions?|LLC|Inc|Festival|Ensemble|Group|Studios?|Foundation|Fund|Center|"
                   r"Centre|University|College|Season|Series|Rep|Repertory|Producing|Producers|Collective|"
                   r"Projects?|Players|Orchestra|Band|Records|Media|Pictures|Entertainment|Arts)\b")
_TOKEN = re.compile(r"[^\s,;:!?()\[\]\"“”/|·•–—]+")
_INITIAL = re.compile(r"^[A-Z]\.(?:[A-Z]\.)*$")
_SHORT_CAPS = re.compile(r"^[A-Z]{2,3}$")
_ROMAN = re.compile(r"^(?:II|III|IV|VI|VII|VIII|Jr|Sr)$")


def _caps(word: str) -> bool:
    """ALL-CAPS word ("BECHTEL", "McLEAN"): every letter after a Mc/Mac/O' prefix is upper."""
    core = re.sub(r"^(?:Mc|Mac|O[’'])", "", word)
    letters = [c for c in core if c.isalpha()]
    return len(letters) >= 2 and all(c.isupper() for c in letters)


def _title_case(word: str) -> str:
    if not _caps(word):
        return word
    m = re.match(r"^(Mc|Mac|O[’'])(.*)$", word)
    if m:
        return m.group(1) + m.group(2)[:1].upper() + m.group(2)[1:].lower()
    return "-".join(p[:1].upper() + p[1:].lower() for p in word.split("-"))


def _name_at(text: str, pos: int) -> tuple[str | None, int]:
    """One proper name starting at `pos`: 2–3 words (initials and particles extra), or one
    ALL-CAPS mononym like SHAKINA. A fourth capitalised word makes the run ambiguous — unpunctuated
    "BOOK BY ALEX BECHTEL GRACE McLEAN EVA STEINMETZ" — and yields nothing rather than a guess."""
    words: list[str] = []
    full = 0
    caps_name: bool | None = None
    end = pos
    for m in _TOKEN.finditer(text, pos):
        if text[end:m.start()].strip(" "):          # punctuation between words ends the name
            break
        raw = m.group(0)
        word = raw.rstrip(".’'")
        if raw.endswith(("’s", "'s")):
            break
        if word in _PARTICLES and words:
            words.append(word)
            end = m.end()
            continue
        if not word[:1].isupper() or word in _STOP:
            break
        # "Garry Hynes APR 17", "Miranda Cornell April 3" — but "May Adrales" is a name.
        if _MONTH_TOKEN.match(word) and (_caps(word) or re.match(r"\s*\d", text[m.end():])):
            break
        if _caps(word) and word.upper() in {s.upper() for s in _STOP}:
            break
        # "DJ Hills", "Jack Cummings III", "EVA STEINMETZ": a two- or three-letter capitals token
        # rides along like an initial (doesn't count, doesn't set the name's case).
        initial = bool(_INITIAL.match(raw)) or bool(_SHORT_CAPS.match(word))
        if not initial and full == 3:
            return None, pos
        if not initial:
            full += 1
            if caps_name is None:
                caps_name = _caps(word)
            elif _caps(word) != caps_name:            # "Garry Hynes APR", "Grace McLean Welcome"
                break
        words.append(raw if initial else word)
        end = m.end()
        if raw.endswith(".") and not initial:       # sentence end
            break
    while words and words[-1] in _PARTICLES:
        words.pop()
    if not words or full == 0 or (len(words) == 1 and not caps_name):
        return None, pos
    name = " ".join(w if (_ROMAN.match(w) or (_SHORT_CAPS.match(w) and not caps_name)) else _title_case(w)
                    for w in words)
    if _JUNK.search(name):
        return None, pos
    return name, end


def _names_at(text: str, pos: int, many: bool) -> tuple[list[str], int]:
    """A name, or with `many` a list ("A, B, and C" / "A and B") — skipping honorifics first."""
    honor = _HONOR_RE.match(text, pos)
    if honor:
        pos = honor.end()
    names: list[str] = []
    while True:
        name, end = _name_at(text, pos)
        if not name:
            break
        names.append(name)
        pos = end
        sep = re.match(r"\s*(?:,\s*(?:and\s+|&\s+)?|\s+and\s+|\s*&\s*)", text[pos:])
        if not sep or not many or len(names) >= 4:
            break
        nxt, _ = _name_at(text, pos + sep.end())
        if not nxt:
            break
        pos += sep.end()
    return names, pos


def _roles_for(label: str) -> tuple[str, ...]:
    for pattern, roles in _LABELS:
        if re.fullmatch(pattern, label, re.I):
            return roles
    return ()


def _scan(text: str, people: list[dict[str, str]], seen: set[tuple[str, str]],
          *, allow_bare_by: bool, allow_cast: bool = True, start: int = 0,
          chain: int | None = None) -> None:
    """Read labelled credits from `text[start:]`. With `chain` (the byline), each label must follow
    the previous credit within `chain` characters — the byline ends where the blurb begins."""
    filled: set[str] = set()
    last = start

    def add(name: str, role: str) -> None:
        # One credit per creative role: the first label that names it wins (the byline, then
        # the grid, then prose); a label's own list ("by A, B, and C") is kept whole.
        if (name, role) in seen or (role != "Cast" and role in filled):
            return
        people.append({"name": name, "role": role})
        seen.add((name, role))

    for m in _LABEL_RE.finditer(text, start):
        if chain is not None and m.start() - last > chain:
            break
        filled = {p["role"] for p in people} | ({"Writer"} if any(
            p["role"] == "Playwright" for p in people) else set()) | ({"Playwright"} if any(
            p["role"] == "Writer" for p in people) else set())
        roles = _roles_for(m.group(0))
        # Prose cast ("starring Viola Davis" in a bio) is never trusted; a capitalised credit
        # label ("Starring Tilda Swinton" in the credit block) is.
        if not allow_cast and "Cast" in roles and m.group(0) not in ("Starring", "STARRING"):
            roles = tuple(r for r in roles if r != "Cast")
        if roles == ("Playwright",):
            before = text[max(0, m.start() - 30):m.start()]
            prev = re.search(r"(\S+)\s*$", before)
            # "Old Actress by …", "GLORIA BY …", "Sing! by …" — a bare "by" follows a title word,
            # never prose ("was recently released by Joy Machine Records").
            if not allow_bare_by or _NOT_BYLINE.search(before) or not prev or \
                    not (prev.group(1)[:1].isupper() or prev.group(1)[:1].isdigit()):
                continue
        if not roles:
            continue
        names, end = _names_at(text, m.end() + len(text[m.end():]) - len(text[m.end():].lstrip()),
                               many=True)
        if not names:
            continue
        last = end
        for role in roles:
            for name in (names if role in {"Cast", "Writer", "Playwright"} else names[:1]):
                add(name, role)
        if allow_cast and set(roles) & {"Director", "Playwright", "Writer"}:
            w = _WITH_RE.match(text, end)
            if w:
                cast, cast_end = _names_at(text, w.end(), many=True)
                last = max(last, cast_end)
                for name in cast:
                    add(name, "Cast")


# Label-first credit grid: "Playwright Dominique Morisseau Director Kamilah Forbes".
_GRID_RE = re.compile(r"(?<![\w’'])(Playwright|Director|Book|Music|Lyrics|Choreographer|Choreography)\s+"
                      r"(?=[A-ZÀ-Þ])")
_GRID_ROLE = {"Playwright": "Playwright", "Director": "Director", "Book": "Writer", "Music": "Composer",
              "Lyrics": "Lyricist", "Choreographer": "Choreographer", "Choreography": "Choreographer"}
# Not someone else's title: "Music Director Clint Ramos", "Artistic Director …". (Name-first
# grids — Atlantic's "Clare Barron Playwright Anne Kauffman Director" — come with a byline that
# has already filled these roles, so the grid never reads them.)
_TITLE_BEFORE = re.compile(r"(?:Music|Musical|Artistic|Associate|Assistant|Creative|Resident|Movement|"
                           r"Fight|Casting|Technical|Production|Managing|Executive|Literary|Education|"
                           r"Marketing|Development|Producing|Founding|Company|Stage|Dance|Vocal)\s*$", re.I)


def _grid(text: str, people: list[dict[str, str]], seen: set[tuple[str, str]]) -> None:
    have = {p["role"] for p in people}
    for m in _GRID_RE.finditer(text):
        role = _GRID_ROLE[m.group(1)]
        if role in have or (role == "Playwright" and "Writer" in have):
            continue
        if _TITLE_BEFORE.search(text[max(0, m.start() - 30):m.start()]):
            continue
        name, _ = _name_at(text, m.end())
        if name and (name, role) not in seen:
            people.append({"name": name, "role": role})
            seen.add((name, role))
            have.add(role)


def _title_keys(title: str) -> list[str]:
    """The title as the page's byline may print it: "Clubbed Thumb's The Family Dog" is bylined
    "The Family Dog by …", "Clifford Odets' Awake and Sing!" as "Awake and Sing! by …"."""
    keys = [title[:40].strip()]
    bare = re.sub(r"^[^’']{2,40}[’'](?:s)?\s+", "", title)
    if bare != title:
        keys.append(bare[:40].strip())
    return [k for k in keys if len(k) >= 3]


# Where the bios start: "Talene Monahon (Playwright) is a …", "Crystal Finn ( Playwright ) is …".
_BIO = re.compile(r"\(\s*(?:Playwright|Director|Writer|Composer|Lyricist|Book[^)]*|Music[^)]*|"
                  r"Choreographer|Co-Director|Performer)\s*\)\s+(?:is|was|has|returns|makes)\b")


def _head(text: str, title: str, span: int = 1800) -> str:
    """The top of the page: everything before the show's first title mention (HERE prints the
    credits above a title set as an image) plus `span` after it, cut where the bios begin."""
    starts = [m.start() for key in _title_keys(title) for m in re.finditer(re.escape(key), text, re.I)]
    cut = (min(starts) if starts else 0) + span
    space = text.find(" ", cut)
    head = text[:space if space != -1 else len(text)]
    bio = _BIO.search(head)
    return head[:bio.start()] if bio else head


def extract_house_credits(text: str, title: str, span: int = 420) -> list[dict[str, str]]:
    """Role-labelled principals from a house show page's visible text (`_page_text`).

    1. The byline just after the show's own title (the first title mention with a credit label
       close behind) — the bare "by X" counts only here.
    2. A label-first credit grid, for roles still empty.
    3. Labelled prose anywhere on the page, for roles still empty.
    """
    people: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for key in _title_keys(title):
        for m in re.finditer(re.escape(key), text, re.I):
            cut = m.end() + span
            space = text.find(" ", cut)
            window = text[m.start():space if space != -1 else len(text)]   # never cut a word
            bio = _BIO.search(window)
            window = window[:bio.start()] if bio else window
            first = _LABEL_RE.search(window, m.end() - m.start())
            gap = window[m.end() - m.start():first.start()] if first else ""
            # The credit line follows the title (and maybe a subtitle or the run) with no sentence
            # in between: "God's Spies The Making of King Lear January 19 - February 14 2027 Produced by".
            if first and len(gap) <= 120 and not re.search(r"[.!?]\s+[A-Z]", gap):
                _scan(window, people, seen, allow_bare_by=True, start=m.end() - m.start(), chain=120)
                if people:
                    break
        if people:
            break
    # Grid and prose only from the top of the page (title through the blurb): further down come
    # bios, where "directed by David Cromer" is someone's earlier show.
    head = _head(text, title)
    _grid(head, people, seen)
    if not any(p["role"] in {"Director"} for p in people) or \
            not any(p["role"] in {"Writer", "Playwright"} for p in people):
        _scan(head, people, seen, allow_bare_by=False, allow_cast=False)
    order = {"Playwright": 0, "Writer": 0, "Composer": 1, "Lyricist": 2, "Director": 3,
             "Choreographer": 4, "Cast": 5}
    people.sort(key=lambda p: order.get(p["role"], 9))
    return people[:8]
