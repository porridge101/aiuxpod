"""Daily pipeline: fetch -> extract -> dedupe -> summarise -> TTS -> feed -> email.

Environment switches:
  FORCE_RUN=1  regenerate today's episode even if it already exists (the
               workflow runs several times a morning; normally only the
               first one publishes and the rest exit straight away).
  DRY_RUN=1    do everything except publish: writes the MP3 and digest HTML
               to dry-run/, leaves episodes.json, feed.xml, the joke history
               and the inbox untouched.
"""

import os
import sys
from datetime import datetime, timezone

from src.config import (
    MAX_LOOKBACK_HOURS,
    MIN_LOOKBACK_HOURS,
    PODCAST_TITLE,
    RECENT_EPISODES_FOR_DEDUPE,
    SOURCES,
    TOOLKIT_SOURCES,
)
from src.dedupe import dedupe_items
from src.email_digest import render_html, send_digest
from src.extract import _strip_html, enrich_items
from src.extras import fetch_jokes, fetch_national_days, load_joke_history, record_joke
from src.feed_gen import EpisodeMeta, append_episode, episode_exists, latest_episode, recent_episodes
from src.fetch import fetch_recent_items, normalize_link
from src.newsletters import fetch_newsletter_items
from src.summarize import AEST, summarize
from src.tts import synthesize_episode, voice_for_date

DRY_RUN_DIR = "dry-run"


def _lookback_hours(now: datetime) -> float:
    """From the last episode to now, so Monday covers the weekend and a run
    that starts hours late doesn't leave a gap. Clamped to sane bounds."""
    last = latest_episode()
    if not last:
        return MIN_LOOKBACK_HOURS
    since = (now - datetime.fromisoformat(last["pub_date"])).total_seconds() / 3600
    return max(MIN_LOOKBACK_HOURS, min(MAX_LOOKBACK_HOURS, since + 1))


def _used_links(episodes: list[dict]) -> set[str]:
    links = set()
    for ep in episodes:
        for entry in ep.get("stories", []) + ep.get("toolkit", []):
            if entry.get("link"):
                links.add(normalize_link(entry["link"]))
    return links


def main() -> int:
    dry_run = os.environ.get("DRY_RUN") == "1"
    now = datetime.now(timezone.utc)
    date_str = datetime.now(AEST).strftime("%Y-%m-%d")  # matches the spoken date

    if episode_exists(date_str) and os.environ.get("FORCE_RUN") != "1" and not dry_run:
        print(f"Episode for {date_str} already published - nothing to do.")
        return 0

    recent = recent_episodes(RECENT_EPISODES_FOR_DEDUPE)
    used = _used_links(recent)
    hours = _lookback_hours(now)
    print(f"Looking back {hours:.0f}h; excluding {len(used)} links used in recent episodes.")

    print("Fetching recent items...")
    raw_items, failed_sources = fetch_recent_items(hours=hours, exclude_links=used)

    if len(failed_sources) == len(SOURCES):
        print("ERROR: all sources failed to fetch.", file=sys.stderr)
        return 1
    if failed_sources:
        print(f"  WARNING: {len(failed_sources)} source(s) failed: {', '.join(failed_sources)}")

    print("Scraping newsletter archives...")
    newsletter_items = fetch_newsletter_items(hours=hours, exclude_links=used)
    print(f"  {len(newsletter_items)} newsletter issues")
    raw_items += newsletter_items

    if not raw_items:
        print("No new items since the last episode - quiet day, skipping publish.")
        return 0

    print("Fetching toolkit updates...")
    toolkit_items, toolkit_failed = fetch_recent_items(
        hours=hours, sources=TOOLKIT_SOURCES, exclude_links=used
    )
    if toolkit_failed:
        print(f"  WARNING: toolkit source(s) failed: {', '.join(toolkit_failed)}")
    # Changelog feeds carry their content inline; strip markup but skip the
    # full-page fetch that news items get.
    for item in toolkit_items:
        item.content = _strip_html(item.content)
    print(f"  {len(toolkit_items)} toolkit items")

    print(f"Extracting full text for {len(raw_items)} items...")
    items = enrich_items(raw_items)

    print("Deduplicating...")
    deduped = dedupe_items(items)
    print(f"  {len(deduped)} unique stories")

    print("Fetching extras (national days, jokes)...")
    national_days = fetch_national_days(datetime.now(AEST))
    joke_history = load_joke_history()
    jokes = fetch_jokes(date_str, joke_history)
    print(f"  {len(national_days)} national days, {len(jokes)} candidate jokes")

    print("Summarizing with Claude...")
    episode = summarize(
        deduped,
        toolkit_items=toolkit_items,
        national_days=national_days,
        jokes=jokes,
        recent_episodes=recent[:5],
        joke_history=joke_history,
    )
    by_topic = {t: sum(1 for s in episode.stories if s.topic == t) for t in ("ai", "design", "tech")}
    print(
        f"  Script: {len(episode.script.split())} words, {len(episode.stories)} stories "
        f"({by_topic}), {len(episode.toolkit_updates)} toolkit updates"
    )
    for s in episode.stories:
        print(f"    - [{s.topic}] {s.headline} ({s.item.source})")
    print(f"  National day: {episode.national_day or '(none)'} | Joke: {episode.joke or '(none)'}")

    print("Generating audio...")
    out_dir = DRY_RUN_DIR if dry_run else None
    try:
        mp3_path = synthesize_episode(episode.full_script, date_str, out_dir=out_dir)
    except Exception as e:
        print(f"ERROR: TTS failed: {e}", file=sys.stderr)
        return 1
    if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) == 0:
        print("ERROR: TTS produced no audio output.", file=sys.stderr)
        return 1
    print(f"  Wrote {mp3_path}")

    if dry_run:
        html_path = os.path.join(DRY_RUN_DIR, f"{date_str}.html")
        with open(html_path, "w") as f:
            f.write(render_html(
                date_str, mp3_path, episode.stories, episode.toolkit_updates,
                episode.national_day, episode.joke,
            ))
        with open(os.path.join(DRY_RUN_DIR, f"{date_str}.txt"), "w") as f:
            f.write(episode.full_script)
        print(f"DRY RUN - nothing published. Review {html_path} and {mp3_path}.")
        return 0

    print("Updating feed.xml...")
    append_episode(
        EpisodeMeta(
            date=date_str,
            title=f"{PODCAST_TITLE} - {date_str}",
            description=episode.full_script,
            mp3_path=mp3_path,
            mp3_bytes=os.path.getsize(mp3_path),
            pub_date=now.isoformat(),
            stories=[
                {"headline": s.headline, "source": s.item.source, "topic": s.topic, "link": s.item.link}
                for s in episode.stories
            ],
            toolkit=[{"tool": u.tool, "link": u.item.link} for u in episode.toolkit_updates],
            joke=episode.joke,
            national_day=episode.national_day,
            voice=voice_for_date(date_str),
        )
    )
    record_joke(episode.joke, date_str)

    print("Sending email digest...")
    send_digest(
        date_str,
        mp3_path,
        episode.stories,
        episode.toolkit_updates,
        episode.national_day,
        episode.joke,
    )

    print("Done.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
