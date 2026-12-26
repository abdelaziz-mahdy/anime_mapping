"""One-time import of anime-offline-database into catalog.json.

  python scripts/import_offline_database.py anime-offline-database-minified.json
"""
import json
import sys

from catalog import (ADULT, CHILDREN, SHORT_SECONDS, STATUSES, TYPES,
                     same_franchise, title_keys, write)

MAL = "https://myanimelist.net/anime/"


def mal_ids(urls):
    return [int(u[len(MAL):]) for u in urls if u.startswith(MAL)]


def main(path):
    with open(path, encoding="utf-8") as f:
        database = json.load(f)
    shows, keys = {}, {}
    for a in database["data"]:
        ids = mal_ids(a["sources"])
        tags = set(a["tags"])
        if not ids or a["type"] not in TYPES or tags & ADULT:
            continue
        status = a["status"] if a["status"] in STATUSES else "FINISHED"
        score = (a.get("score") or {}).get("arithmeticMean", 0)
        # Without a score it is too obscure to say anything about, unless it
        # just hasn't aired yet.
        if not score and status == "FINISHED":
            continue
        flags = 0
        seconds = (a.get("duration") or {}).get("value")
        if seconds and seconds < SHORT_SECONDS:
            flags |= 1
        if tags & CHILDREN:
            flags |= 2
        if "recap" in tags or "recap" in a["title"].lower():
            flags |= 4
        shows[ids[0]] = {
            "title": a["title"], "picture": a["picture"], "type": a["type"],
            "episodes": a["episodes"], "status": status,
            "year": a["animeSeason"].get("year"),
            "season": a["animeSeason"]["season"], "score": score,
            "tags": a["tags"], "related": mal_ids(a["relatedAnime"]),
            "flags": flags,
        }
        keys[ids[0]] = title_keys([a["title"], *a["synonyms"]])
    for i, s in shows.items():
        s["related"] = [r for r in s["related"]
                        if r in shows and same_franchise(keys[i], keys[r])]
    write(shows, database["lastUpdate"])


if __name__ == "__main__":
    main(sys.argv[1])
