"""Fun extras for the episode: national days and a fresh joke.

Every fetcher fails soft (empty list) - the episode publishes without the
garnish rather than failing the run.

Jokes come from several independent sources because the single-source
version broke: Reddit started blocking GitHub's servers on 18 Nov 2026, the
pipeline silently fell back to a six-joke list, and "the anti-gravity book"
ran six times in eight episodes. Now:
  1. JokeAPI (Pun category, safe-mode, sexist/explicit flags blacklisted)
  2. icanhazdadjoke (744 clean dad jokes)
  3. Reddit dad-joke/pun subs (still works from home connections)
  4. a built-in bank, only if all three are down
and every candidate is checked against jokes_used.json so nothing repeats.
"""

import html as html_lib
import json
import os
import random
import re
import time
import urllib.request
from datetime import datetime

import feedparser

from src.config import USER_AGENT
from src.extract import _strip_html

JOKES_USED_PATH = "jokes_used.json"
JOKE_HISTORY_LIMIT = 500  # ~2 years of weekdays
MAX_JOKE_CANDIDATES = 12

# Generic client name - joke APIs ask for an identifying User-Agent, but
# nothing about the person or project needs to go to a third party.
_JOKE_UA = "daily-podcast-joke-fetcher/1.0"


def _get(url: str, accept: str = "text/html", ua: str = USER_AGENT, attempts: int = 3):
    """GET with brief backoff - cloud runners see more transient blocks and
    429s than a home connection does."""
    for attempt in range(attempts):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": ua, "Accept": accept})
            with urllib.request.urlopen(req, timeout=15) as resp:
                return resp.read()
        except Exception:
            if attempt < attempts - 1:
                time.sleep(2 * (attempt + 1))
    return None


# --- National days ---------------------------------------------------------

_DOTY_LINK_RE = re.compile(
    r'<a[^>]*href="https://www\.daysoftheyear\.com/days/[^"]*"[^>]*>([^<]{4,60})</a>'
)
_DAY_NAME_RE = re.compile(r">([A-Z][A-Za-z0-9'’&\- ]{3,55}(?:Day|Week|Month))<")


def _national_days_doty(day: datetime) -> list[str]:
    raw = _get(f"https://www.daysoftheyear.com/days/{day.year}/{day.month:02d}/{day.day:02d}/")
    if not raw:
        return []
    names = []
    for match in _DOTY_LINK_RE.findall(raw.decode("utf-8", "ignore")):
        name = html_lib.unescape(match).strip()
        if re.search(r"(day|week|month)$", name, re.I) and name not in names:
            names.append(name)
    return names


def _national_days_nationaltoday(day: datetime) -> list[str]:
    # The date-specific page, not /today/ - that resolves to US time, which
    # is a day behind Australia for most of the morning.
    raw = _get(f"https://nationaltoday.com/{day.strftime('%B').lower()}-{day.day}-holidays/")
    if not raw:
        return []
    found = _DAY_NAME_RE.findall(raw.decode("utf-8", "ignore"))
    return list(dict.fromkeys(html_lib.unescape(n).strip() for n in found))


def fetch_national_days(day: datetime) -> list[str]:
    """Days for this AEST date. Falls back to a second site so a blocked
    fetch doesn't leave the prompt empty - an empty list is what led to an
    invented "National Refrigerator Day" on 20 Nov."""
    names = _national_days_doty(day) or _national_days_nationaltoday(day)
    return names[:15]


# --- Jokes -----------------------------------------------------------------

JOKE_SUBREDDITS = [("dadjokes", "day"), ("punny", "week"), ("cleanjokes", "week")]

# Substring blocklist - crude but it only has to be conservative, and Claude
# gets the final say on what's office-appropriate from whatever survives.
_NSFW_WORDS = re.compile(
    r"\b(sex|sexual|schtup|shtup|porn|penis|dick|cock|vagina|boobs?|tits?|breasts?|"
    r"orgasm|masturbat\w*|erect\w*|horny|whore|slut|hooker|prostitut\w*|condom|viagra|"
    r"fuck\w*|shit\w*|piss\w*|cunt|bastard|arsehole|asshole|butthole|butt|butts|"
    r"anal|anus|nipple|boner|fart|poop|pee|rape|incest|pedo\w*|molest\w*|"
    r"nazi|racist|suicide|abortion|drunk|beer|alcohol|religio\w*|god|jesus|"
    r"death|dead|die|dies|dying|kill\w*|murder\w*|corpse|funeral|cancer)\b",
    re.I,
)

# Gendered / relationship stereotype humour - the "my wife..." genre - is
# off-limits per request even when otherwise clean.
_GENDERED_WORDS = re.compile(
    r"\b(wife|wives|husband|girlfriend|boyfriend|marriage|married|mother-in-law|"
    r"father-in-law|blonde|blondes|feminis\w*|woman|women|man\b|men\b|"
    r"girl|girls|guy|guys|lady|ladies|gender)\b",
    re.I,
)


def _acceptable(joke: str) -> bool:
    return (
        20 <= len(joke) <= 300  # long shaggy-dog stories don't land in audio
        and not _NSFW_WORDS.search(joke)
        and not _GENDERED_WORDS.search(joke)
    )


def _jokes_jokeapi() -> list[str]:
    raw = _get(
        "https://v2.jokeapi.dev/joke/Pun,Programming,Misc"
        "?blacklistFlags=nsfw,religious,political,racist,sexist,explicit&safe-mode&amount=10",
        accept="application/json",
        ua=_JOKE_UA,
    )
    if not raw:
        return []
    try:
        data = json.loads(raw)
    except ValueError:
        return []
    if data.get("error"):
        return []
    out = []
    for j in data.get("jokes", []):
        text = j["joke"] if j.get("type") == "single" else f"{j.get('setup', '')} ... {j.get('delivery', '')}"
        out.append(text.strip())
    return out


def _jokes_icanhazdadjoke(rng: random.Random) -> list[str]:
    # The corpus is ~25 pages of 30; a random page per day keeps it varied.
    raw = _get(
        f"https://icanhazdadjoke.com/search?limit=30&page={rng.randint(1, 24)}",
        accept="application/json",
        ua=_JOKE_UA,
    )
    if not raw:
        return []
    try:
        return [r["joke"].strip() for r in json.loads(raw).get("results", [])]
    except (ValueError, KeyError):
        return []


def _jokes_reddit() -> list[str]:
    out = []
    for sub, window in JOKE_SUBREDDITS:
        raw = _get(f"https://www.reddit.com/r/{sub}/top/.rss?t={window}&limit=10", attempts=1)
        if not raw:
            continue  # Reddit blocks most cloud servers; this is a bonus source
        for entry in feedparser.parse(raw).entries:
            title = entry.get("title", "").strip()
            body = _strip_html(entry.get("summary", ""))
            body = re.split(r"submitted by", body, flags=re.I)[0].strip()
            if title and body:
                out.append(f"{title} ... {body}")
    return out


FALLBACK_JOKES = [
    "Why don't skeletons fight each other? ... They don't have the guts.",
    "I only know 25 letters of the alphabet ... I don't know y.",
    "What do you call a factory that makes okay products? ... A satisfactory.",
    "I used to hate facial hair ... but then it grew on me.",
    "I'm reading a book about anti-gravity ... It's impossible to put down.",
    "What do you call fake spaghetti? ... An impasta.",
    "Why did the scarecrow win an award? ... He was outstanding in his field.",
    "I told a chemistry joke ... but there was no reaction.",
    "Why can't a bicycle stand on its own? ... It's two-tired.",
    "What do you call a fish wearing a bowtie? ... Sofishticated.",
    "I'm on a seafood diet ... I see food and I eat it.",
    "Why did the coffee file a police report? ... It got mugged.",
    "How do you organise a space party? ... You planet.",
    "Why are elevator jokes so good? ... They work on many levels.",
    "What do you call a bear with no teeth? ... A gummy bear.",
    "I would tell you a joke about construction ... but I'm still working on it.",
    "Why did the designer break up with the font? ... It just wasn't their type.",
    "Why do UX designers make great comedians? ... Their timing is user-tested.",
    "Why was the computer cold? ... It left its Windows open.",
    "What's a pixel's favourite sport? ... Bitball.",
    "Why did the developer go broke? ... They used up all their cache.",
    "I tried to catch fog yesterday ... I mist.",
    "What do you call a sleeping dinosaur? ... A dino-snore.",
    "Why did the golfer bring two pairs of trousers? ... In case he got a hole in one.",
    "What did the ocean say to the beach? ... Nothing, it just waved.",
    "Why don't eggs tell jokes? ... They'd crack each other up.",
    "What do you call a can opener that doesn't work? ... A can't opener.",
    "I'm terrified of elevators ... so I'm taking steps to avoid them.",
    "Why did the cookie go to the doctor? ... It was feeling crumby.",
    "What did one wall say to the other? ... I'll meet you at the corner.",
    "Why do bees have sticky hair? ... They use honeycombs.",
    "How does a penguin build its house? ... Igloos it together.",
    "What do you call a dog that does magic? ... A labracadabrador.",
    "Why did the tomato blush? ... It saw the salad dressing.",
    "What's orange and sounds like a parrot? ... A carrot.",
    "Why did the stadium get hot after the game? ... All the fans left.",
    "What do you call an alligator in a vest? ... An investigator.",
    "Why did the math book look sad? ... It had too many problems.",
    "What kind of tree fits in your hand? ... A palm tree.",
    "Why are spiders great web designers? ... They're always building sites.",
]


# --- Joke history (so nothing repeats) -------------------------------------

def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower())) - {
        "a", "an", "the", "i", "it", "is", "to", "of", "and", "you", "what", "why",
        "do", "did", "was", "they", "he", "she", "on", "in", "s", "t", "that",
    }


def find_repeat(joke: str, history: list[str]) -> str | None:
    """The past joke this one repeats, if any. The same joke retold
    differently ("anti-gravity—it's impossible to put down" vs
    "...anti-gravity. It's impossible to put down.") still counts, so this
    compares content-word overlap rather than exact text."""
    words = _words(joke)
    if not words:
        return None
    for past in history:
        other = _words(past)
        if other and len(words & other) / len(words | other) >= 0.6:
            return past
    return None


def is_repeat(joke: str, history: list[str]) -> bool:
    return find_repeat(joke, history) is not None


def load_joke_history() -> list[str]:
    if not os.path.exists(JOKES_USED_PATH):
        return []
    try:
        with open(JOKES_USED_PATH) as f:
            return [entry["joke"] for entry in json.load(f)]
    except (ValueError, KeyError, OSError):
        return []


def record_joke(joke: str, date_str: str) -> None:
    if not joke.strip():
        return
    entries = []
    if os.path.exists(JOKES_USED_PATH):
        try:
            with open(JOKES_USED_PATH) as f:
                entries = json.load(f)
        except (ValueError, OSError):
            entries = []
    entries = [e for e in entries if e.get("date") != date_str]  # rerun-safe
    entries.insert(0, {"date": date_str, "joke": joke.strip()})
    with open(JOKES_USED_PATH, "w") as f:
        json.dump(entries[:JOKE_HISTORY_LIMIT], f, indent=2, ensure_ascii=False)


def fetch_jokes(date_str: str, history: list[str] | None = None) -> list[str]:
    """Fresh, clean, never-before-told joke candidates for today."""
    history = load_joke_history() if history is None else history
    rng = random.Random(date_str)  # varied day to day, stable on a rerun

    candidates, sources_hit = [], []
    for name, fetch in (
        ("JokeAPI", _jokes_jokeapi),
        ("icanhazdadjoke", lambda: _jokes_icanhazdadjoke(rng)),
        ("Reddit", _jokes_reddit),
    ):
        got = fetch()
        if got:
            sources_hit.append(f"{name}:{len(got)}")
            candidates.extend(got)
    if not candidates:
        sources_hit.append("built-in bank")
        candidates = list(FALLBACK_JOKES)

    fresh, seen = [], []
    for joke in candidates:
        joke = html_lib.unescape(" ".join(joke.split()))
        if _acceptable(joke) and not is_repeat(joke, history + seen):
            fresh.append(joke)
            seen.append(joke)

    rng.shuffle(fresh)
    print(f"  joke sources: {', '.join(sources_hit)} -> {len(fresh)} fresh candidates")
    return fresh[:MAX_JOKE_CANDIDATES]


if __name__ == "__main__":
    from src.summarize import AEST

    today = datetime.now(AEST)
    print("=== National days ===")
    for d in fetch_national_days(today):
        print(f"- {d}")
    print("\n=== Jokes ===")
    for j in fetch_jokes(today.strftime("%Y-%m-%d")):
        print(f"- {j[:150]}")
