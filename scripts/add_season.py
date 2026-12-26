"""Adds one season to catalog.json, for shows that aired between the base
data and the first weekly refresh:

  python scripts/add_season.py 2026 SUMMER
"""
import sys
import time

import requests

import catalog
from anilist_schedule import CATALOG_FIELDS, AnilistSchedule
from common import readJsonFile

QUERY = """
        query Q ($page: Int, $year: Int, $season: MediaSeason) {
          Page(page: $page, perPage: 50) {
            pageInfo { hasNextPage }
            media(type: ANIME, isAdult: false, seasonYear: $year,
                  season: $season, sort: ID) {
              idMal
              coverImage { large }
              title { userPreferred romaji }
              ...Catalog
            }
          }
        }
""" + CATALOG_FIELDS


def main(year, season):
    saved = readJsonFile(catalog.FILE)
    shows = catalog.unpack(saved)
    anilist = AnilistSchedule(requests.Session())
    media, page = [], 1
    while True:
        data = anilist.make_request(
            QUERY, {"page": page, "year": year, "season": season})
        data = data["data"]["Page"]
        media += data["media"]
        if not data["pageInfo"]["hasNextPage"]:
            break
        page += 1
        time.sleep(3)  # AniList allows 30 requests a minute
    print(page, "requests,", len(media), "shows,",
          catalog.merge_anilist(shows, media), "new")
    catalog.write(shows, saved["updated"])


if __name__ == "__main__":
    main(int(sys.argv[1]), sys.argv[2].upper())
