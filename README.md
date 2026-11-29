# anime_mapping

## mapping.json
> **Not updated since July 2023.** Its workflow's schedule is disabled; treat the data as a frozen snapshot.

has gogoanime urls to myanimelist ids mapping (and images in the ids keys)

## latest.json
has episodes of each anime (just to know if new episodes has aired). Refreshed every 15 minutes.

## schedule.json
Anime currently airing, from AniList, refreshed daily (00:00 UTC) and on every push to `main`.

```json
{
  "__version__": 980,
  "data": [
    {
      "id": 212888,
      "idMal": 64340,
      "nextAiringEpisode": { "episode": 11, "airingAt": 1796567400 },
      "coverImage": { "large": "…", "extraLarge": "…" },
      "title": { "userPreferred": "…", "native": "…", "romaji": "…" }
    }
  ]
}
```

- `nextAiringEpisode.airingAt`: Unix time (seconds) when `episode` airs.
- `nextAiringEpisode.episode`: which episode airs then.
- The file is a daily snapshot. On an airing day `airingAt` can already be in the past: that episode has aired and the next one is usually a week later.

## domains.json
> **Not updated since November 2024.** Its workflow's schedule is disabled.

Known mirror domains for gogoanime.

## *_version.json
Each file has a matching `<name>_version.json` holding its `__version__`. Fetch it first and download the full file only when the version changed.
