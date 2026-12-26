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

