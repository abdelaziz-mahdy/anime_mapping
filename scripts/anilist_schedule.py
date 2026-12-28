from datetime import timedelta

import requests
import time

# What catalog.json needs about a show (see catalog.py).
CATALOG_FIELDS = """
        fragment Catalog on Media {
          isAdult
          format
          status
          episodes
          duration
          season
          seasonYear
          averageScore
          genres
          tags { name }
          relations {
            edges { relationType node { idMal type } }
          }
        }
"""


class AnilistSchedule:
    def __init__(self,client):
        self.base_url = "https://graphql.anilist.co"
        if client:
            self.client = client
        else:
            self.client = requests.Session()
        # Cloudflare in front of AniList 403s the default
        # python-requests User-Agent from datacenter IPs (started
        # 2026-08-15); a browser-style UA passes.
        #
        # Since ~2026-09-06 AniList also answers every request without
        # an anilist.co Referer with 403 "The AniList API has been
        # temporarily disabled due to severe stability issues." Requests
        # carrying the site's own Referer still get 200, at a reduced
        # 30 req/min limit (was 90). Keep request volume low.
        self.client.headers.update({
            "User-Agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
            ),
            "Accept": "application/json",
            "Referer": "https://anilist.co/",
        })

    def make_request(self, query, variables):
        for _ in range(3):  # Retry logic
            try:
                response = self.client.post(self.base_url, json={'query': query, 'variables': variables})
                if response.status_code == 200:
                    return response.json()
                else:
                    print(f"Request failed with status code {response.status_code}. Retrying...")
                    time.sleep(3)  # Wait for 1 second before retrying
            except Exception as e:
                print(f"An error occurred: {e}. Retrying...")
                time.sleep(3)
        raise Exception("All retries failed")
        return None  # Return None if all retries fail

    def get_schedule_from_anilist(self):
        query = """
        query Q ($page: Int, $perPage: Int) {
          Page(page: $page, perPage: $perPage) {
            pageInfo {
              hasNextPage
            }
            media(sort: ID, type: ANIME,genre_not_in:["hentai"], status_not_in: [NOT_YET_RELEASED, FINISHED]) {
              id
              idMal
              nextAiringEpisode {
                episode
                # timeUntilAiring
                airingAt
              }
              coverImage {
                large
                extraLarge
              }
              title {
                userPreferred
                native
                romaji
              }
              # For catalog.json only; get_schedule.py keeps these out of
              # schedule.json.
              ...Catalog
            }
          }
        }
        """

        query += CATALOG_FIELDS
        results = []
        self.all_media = []
        page = 1
        has_next_page = True

        while has_next_page:
            variables = {"page": page, "perPage": 100}
            data = self.make_request(query, variables)
            if data:
                self.all_media.extend(data['data']['Page']['media'])
                # Filter out entries where nextAiringEpisode is not null
                filtered_media = [media for media in data['data']['Page']['media'] if media['nextAiringEpisode'] is not None]
                results.extend(filtered_media)
                has_next_page = data['data']['Page']['pageInfo']['hasNextPage']
                page += 1
            else:
                print("Failed to fetch data after 3 retries.")
                break
        print("Finished fetching data from AniList. total: ", len(results))
        return results

    def get_upcoming_from_anilist(self, today, days=120):
        """Series that start in the next [days] days, soonest first. Two to
        four small requests. Raises when a page can't be read, so a list with
        a hole in it is never returned."""
        query = """
        query Q ($page: Int, $after: FuzzyDateInt, $before: FuzzyDateInt) {
          Page(page: $page, perPage: 50) {
            pageInfo {
              hasNextPage
            }
            media(sort: START_DATE, type: ANIME, isAdult: false,
                  status: NOT_YET_RELEASED, format_in: [TV, TV_SHORT, ONA],
                  startDate_greater: $after, startDate_lesser: $before) {
              id
              idMal
              nextAiringEpisode {
                episode
                airingAt
              }
              startDate {
                year
                month
                day
              }
              coverImage {
                large
                extraLarge
              }
              title {
                userPreferred
                native
                romaji
              }
              ...Catalog
            }
          }
        }
        """ + CATALOG_FIELDS
        results = []
        for after, before in date_windows(today, today + timedelta(days=days)):
            page = 1
            while True:
                data = self.make_request(
                    query, {"page": page, "after": after, "before": before})
                found = data["data"]["Page"]
                results += [m for m in found["media"] if m["idMal"]]
                if not found["pageInfo"]["hasNextPage"]:
                    break
                page += 1
        for media in results:
            media["remake"] = is_remake(media)
        return results


def date_windows(first, last):
    """AniList dates as numbers (20270105), one window per year. A date that
    is only a year (20270000) sorts before January, so a window that ran over
    New Year would bring every show with no date yet."""
    windows = []
    for year in range(first.year, last.year + 1):
        after = (int(first.strftime("%Y%m%d")) - 1 if year == first.year
                 else year * 10000 + 99)
        before = (int(last.strftime("%Y%m%d")) + 1 if year == last.year
                  else (year + 1) * 10000)
        windows.append((after, before))
    return windows


def is_remake(media):
    """Another version of an anime, and not a later season of one."""
    links = {e["relationType"] for e in media["relations"]["edges"]
             if e["node"].get("type") == "ANIME"}
    return "ALTERNATIVE" in links and not links & {"PREQUEL", "PARENT"}

