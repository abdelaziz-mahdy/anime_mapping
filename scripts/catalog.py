"""catalog.json: a compact list of shows with tags, scores and franchise links.

Base data comes from manami-project's anime-offline-database (ODbL 1.0, see
CATALOG_LICENSE.md), imported once with import_offline_database.py. That
project is archived, so get_schedule.py adds the shows airing now and the ones
starting in the next months, once a week, from the answers it already gets
every day.

Format, kept small because clients download it:

  tags   list of tag names; shows refer to them by position
  shows  one row per show:
         [mal_id, title, picture, type, episodes, status, year, season,
          score * 100, [tag positions], [mal ids in the same franchise],
          flags]
  type   0 TV, 1 ONA, 2 movie, 3 OVA, 4 special
  status 0 finished, 1 airing, 2 not aired yet
  season 0 winter, 1 spring, 2 summer, 3 fall
  flags  1 short episodes, 2 made for children, 4 recap
"""
import json
import re
from collections import Counter
from datetime import date

from common import (getPath, incrementJsonVersion, readJsonFile,
                    writeVersionJson)

FILE = "../catalog.json"
PICTURES = "https://cdn.myanimelist.net/images/anime/"
TYPES = ["TV", "ONA", "MOVIE", "OVA", "SPECIAL"]
STATUSES = ["FINISHED", "ONGOING", "UPCOMING"]
SEASONS = ["WINTER", "SPRING", "SUMMER", "FALL"]

# Left out of the file completely.
ADULT = {"hentai", "erotica"}
CHILDREN = {"kids", "family friendly", "educational"}
SHORT_SECONDS = 600

# A tag has to be on this many series to say anything about taste.
MIN_TAG_USES = 30
# A tag on more than this share of series says nothing.
MAX_TAG_SHARE = 0.5

_NOISE = {"the", "no", "a", "of", "to", "wa", "ga", "in", "and", "ni", "wo",
          "de", "season", "movie", "part", "2nd", "3rd", "ii", "iii", "tv"}


def title_keys(titles):
    """The first two telling words of each title, to spot one franchise."""
    keys = set()
    for title in titles:
        if not title or not title.isascii():
            continue
        words = [w for w in re.findall(r"[a-z0-9]+", title.lower())
                 if w not in _NOISE]
        if words:
            keys.add(" ".join(words[:2]))
    return keys


def same_franchise(a, b):
    """Related shows also include crossovers (Isekai Quartet links five
    series), which must not join franchises together: ask for a shared
    title too."""
    return bool(a & b)


_SEASON = re.compile(
    r"[\s:,-]*\b(?:(?:the )?final season|season \d+|\d+(?:st|nd|rd|th) season|"
    r"part \d+|cour \d+|ii|iii|iv|v|vi|\d+)\b.*$", re.I)


def base_title(title):
    """"Overlord IV" and "Overlord III" are both "overlord"."""
    base = _SEASON.sub("", title).strip(" :-!?.").lower()
    return base if len(base) >= 4 else None


def link_seasons(shows):
    """Joins series whose titles differ only by the season: the base data
    misses some of those links."""
    groups = {}
    for mal_id, s in shows.items():
        if s["type"] in ("TV", "ONA"):
            base = base_title(s["title"])
            if base:
                groups.setdefault(base, []).append(mal_id)
    for ids in groups.values():
        ids.sort(key=lambda i: (shows[i]["year"] or 9999, i))
        for a, b in zip(ids, ids[1:]):
            shows[a]["related"] = sorted({*shows[a]["related"], b})
            shows[b]["related"] = sorted({*shows[b]["related"], a})


def build(shows):
    """Rows and tag list from {mal_id: show dict}. A show dict has title,
    picture, type, episodes, status, year, season, score, tags, related and
    flags, with names instead of numbers."""
    link_seasons(shows)
    linked = {r for s in shows.values() for r in s["related"]}
    # A special only matters as part of a franchise.
    shows = {i: s for i, s in shows.items()
             if s["type"] != "SPECIAL" or s["related"] or i in linked}
    series = [s for s in shows.values() if s["type"] in ("TV", "ONA")]
    uses = Counter(t for s in series for t in set(s["tags"]))
    limit = MAX_TAG_SHARE * len(series)
    tags = sorted(t for t, n in uses.items() if MIN_TAG_USES <= n <= limit)
    position = {t: i for i, t in enumerate(tags)}
    rows = []
    for mal_id in sorted(shows):
        s = shows[mal_id]
        picture = s["picture"] or ""
        if picture.startswith(PICTURES):
            picture = picture[len(PICTURES):]
        rows.append([
            mal_id, s["title"], picture, TYPES.index(s["type"]),
            s["episodes"] or 0, STATUSES.index(s["status"]), s["year"] or 0,
            SEASONS.index(s["season"]) if s["season"] in SEASONS else 0,
            round((s["score"] or 0) * 100),
            [] if s["type"] == "SPECIAL" else
            sorted(position[t] for t in set(s["tags"]) if t in position),
            sorted(r for r in s["related"] if r in shows), s["flags"],
        ])
    return tags, rows


def unpack(catalog):
    """The inverse of build, to add shows to a saved file."""
    tags = catalog.get("tags", [])
    shows = {}
    for r in catalog.get("shows", []):
        picture = r[2]
        if picture and not picture.startswith("http"):
            picture = PICTURES + picture
        shows[r[0]] = {
            "title": r[1], "picture": picture, "type": TYPES[r[3]],
            "episodes": r[4], "status": STATUSES[r[5]], "year": r[6],
            "season": SEASONS[r[7]], "score": r[8] / 100,
            "tags": [tags[t] for t in r[9]], "related": r[10], "flags": r[11],
        }
    return shows


def is_due(saved, today):
    """Whether the weekly refresh should run. Never without a base file: a
    catalog of only this week's shows would replace the real one."""
    if not saved.get("shows"):
        return False
    return (today - date.fromisoformat(saved["updated"])).days >= 7


def write(shows, updated):
    old = readJsonFile(FILE)
    tags, rows = build(shows)
    new = {
        "__version__": old.get("__version__", 0),
        "updated": updated,
        "source": "https://github.com/manami-project/anime-offline-database",
        "license": "ODbL-1.0",
        "tags": tags,
        "shows": rows,
    }
    if rows == old.get("shows") and tags == old.get("tags"):
        print("Catalog: nothing changed")
        return
    incrementJsonVersion(new)
    # One show per line: small, and a weekly change stays a small diff.
    head = {k: v for k, v in new.items() if k != "shows"}
    dump = lambda v: json.dumps(v, ensure_ascii=False, separators=(",", ":"))
    with open(getPath(FILE), "w", encoding="utf-8") as f:
        f.write(dump(head)[:-1] + ',"shows":[\n')
        f.write(",\n".join(dump(r) for r in rows))
        f.write("\n]}\n")
    writeVersionJson(FILE, new["__version__"])
    print(f"Catalog: {len(rows)} shows, {len(tags)} tags, "
          f"version {new['__version__']}")


# --- shows airing now, from AniList ---------------------------------------

_FORMATS = {"TV": "TV", "TV_SHORT": "TV", "ONA": "ONA", "MOVIE": "MOVIE",
            "OVA": "OVA", "SPECIAL": "SPECIAL"}
_LINKS = {"PREQUEL", "SEQUEL", "PARENT", "SIDE_STORY", "ALTERNATIVE",
          "SPIN_OFF"}
_STATUS = {"FINISHED": "FINISHED", "RELEASING": "ONGOING",
           "HIATUS": "ONGOING", "NOT_YET_RELEASED": "UPCOMING"}


def merge_anilist(shows, media, all_airing=False):
    """Adds or refreshes shows from AniList media entries. Returns how many
    were new. With all_airing, media is every show airing now, so one that is
    missing has finished."""
    added = 0
    seen = set()
    for m in media:
        mal_id = m.get("idMal")
        kind = _FORMATS.get(m.get("format"))
        if not mal_id or not kind or m.get("isAdult"):
            continue
        seen.add(mal_id)
        tags = [g.lower() for g in m.get("genres") or []]
        tags += [t["name"].lower() for t in m.get("tags") or []]
        if ADULT & set(tags):
            continue
        related = [e["node"]["idMal"]
                   for e in (m.get("relations") or {}).get("edges", [])
                   if e["relationType"] in _LINKS and e["node"]["idMal"]
                   and e["node"].get("type") == "ANIME"]
        old = shows.get(mal_id)
        status = _STATUS.get(m.get("status"))
        if old:
            # The base has richer tags from several sites: keep them.
            old["tags"] = sorted(set(old["tags"]) | set(tags))
            old["related"] = sorted(set(old["related"]) | set(related))
            old["episodes"] = m.get("episodes") or old["episodes"]
            old["status"] = status or old["status"]
            if m.get("averageScore"):
                old["score"] = m["averageScore"] / 10
            continue
        flags = 0
        if m.get("duration") and m["duration"] * 60 < SHORT_SECONDS:
            flags |= 1
        if CHILDREN & set(tags):
            flags |= 2
        title = m["title"].get("romaji") or m["title"].get("userPreferred")
        if "recap" in title.lower():
            flags |= 4
        shows[mal_id] = {
            "title": title,
            "picture": (m.get("coverImage") or {}).get("large"),
            "type": kind, "episodes": m.get("episodes") or 0,
            "status": status or "ONGOING", "year": m.get("seasonYear") or 0,
            "season": m.get("season"),
            "score": (m.get("averageScore") or 0) / 10,
            "tags": tags, "related": related, "flags": flags,
        }
        added += 1
    if all_airing and seen:
        for mal_id, s in shows.items():
            if s["status"] == "ONGOING" and mal_id not in seen:
                s["status"] = "FINISHED"
    # A link counts both ways, so a new season is reachable from the old one.
    for mal_id in seen & shows.keys():
        for r in shows[mal_id]["related"]:
            if r in shows and mal_id not in shows[r]["related"]:
                shows[r]["related"] = sorted(shows[r]["related"] + [mal_id])
    return added
