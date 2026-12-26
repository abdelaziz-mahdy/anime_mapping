from datetime import date

from common import *
import cloudscraper
import catalog
from anilist_schedule import AnilistSchedule
scraper = cloudscraper.create_scraper()  # returns a CloudScraper instance

mappingFile="../schedule.json"

# The only fields clients of schedule.json read.
SCHEDULE_FIELDS=("id","idMal","nextAiringEpisode","coverImage","title")

latest=readJsonFile(mappingFile)

anilist=AnilistSchedule(scraper)
jsonObject=[{k:m[k] for k in SCHEDULE_FIELDS if k in m}
            for m in anilist.get_schedule_from_anilist()]
print(len(jsonObject),"shows in the schedule")

jsonObject={
    "__version__":latest.get("__version__",0),
    "data":jsonObject
}

writeJsonFileIfDifferent(mappingFile,jsonObject)

# The same answer also keeps catalog.json up to date, without another
# request. Once a week: clients download the whole file when it changes.
today=date.today()
saved=readJsonFile(catalog.FILE)
if catalog.is_due(saved,today):
    shows=catalog.unpack(saved)
    added=catalog.merge_anilist(shows,anilist.all_media,all_airing=True)
    print("Catalog:",added,"new shows")
    catalog.write(shows,today.isoformat())
