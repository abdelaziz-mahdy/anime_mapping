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

# Shows that haven't started. Without an answer the last list stays: the
# schedule itself must not wait for it.
UPCOMING_FIELDS=SCHEDULE_FIELDS+("startDate","remake")
today=date.today()
coming=[]
upcoming=latest.get("upcoming",[])
try:
    coming=anilist.get_upcoming_from_anilist(today)
    upcoming=[{k:m[k] for k in UPCOMING_FIELDS} for m in coming]
    print(len(upcoming),"upcoming shows")
except Exception as e:
    print("Kept the last upcoming shows:",e)

jsonObject={
    "__version__":latest.get("__version__",0),
    "data":jsonObject,
    "upcoming":upcoming
}

writeJsonFileIfDifferent(mappingFile,jsonObject)

# The same answer also keeps catalog.json up to date, without another
# request. Once a week: clients download the whole file when it changes.
saved=readJsonFile(catalog.FILE)
if catalog.is_due(saved,today):
    shows=catalog.unpack(saved)
    added=catalog.merge_anilist(shows,anilist.all_media,all_airing=True)
    added+=catalog.merge_anilist(shows,coming)
    print("Catalog:",added,"new shows")
    catalog.write(shows,today.isoformat())
