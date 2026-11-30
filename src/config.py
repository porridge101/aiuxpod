import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")

GMAIL_ADDRESS = os.environ.get("GMAIL_ADDRESS", "rog.pete@gmail.com")
# App Password from myaccount.google.com/apppasswords (requires 2FA).
GMAIL_APP_PASSWORD = os.environ.get("GMAIL_APP_PASSWORD", "")

# Haiku 5.5: ~10x cheaper per token than Haiku 4.5 and much better at
# following the prompt's rules (source variety, design balance, no invented
# national days) - the failure modes the 4.5 runs kept hitting.
CLAUDE_MODEL = "claude-haiku-5-5"

# edge-tts voice. Set to pin every episode to one voice; unset (default) rotates
# through VOICE_POOL below so the host isn't the same person every day.
TTS_VOICE = os.environ.get("TTS_VOICE", "")
# Slightly quicker than default reads as more natural speech, less newsreader.
TTS_RATE = os.environ.get("TTS_RATE", "+8%")

# Pool of English neural voices that episodes step through one per weekday
# (see tts.voice_for_date), so no voice repeats until the whole pool has had a
# turn. Ordered so neighbours always differ in BOTH accent and gender, and
# the two Australian voices sit a fortnight apart rather than together. US
# picks are the ones Microsoft tags casual/conversational rather than
# "Authority"/"Rational" - the authoritative ones read as newsreaders.
VOICE_POOL = [
    "en-AU-WilliamMultilingualNeural",  # Australian, male
    "en-US-EmmaNeural",  # American, female - cheerful, conversational
    "en-GB-RyanNeural",  # British, male
    "en-IE-EmilyNeural",  # Irish, female
    "en-US-BrianNeural",  # American, male - approachable, casual, sincere
    "en-NZ-MollyNeural",  # New Zealand, female
    "en-ZA-LukeNeural",  # South African, male
    "en-GB-SoniaNeural",  # British, female
    "en-CA-LiamNeural",  # Canadian, male
    "en-IN-NeerjaNeural",  # Indian, female
    "en-US-AndrewNeural",  # American, male - warm, authentic
    "en-AU-NatashaNeural",  # Australian, female
    "en-IE-ConnorNeural",  # Irish, male
    "en-GB-LibbyNeural",  # British, female
    "en-NZ-MitchellNeural",  # New Zealand, male
    "en-US-AvaNeural",  # American, female - expressive, friendly
    "en-GB-ThomasNeural",  # British, male
    "en-ZA-LeahNeural",  # South African, female
    "en-IN-PrabhatNeural",  # Indian, male
    "en-CA-ClaraNeural",  # Canadian, female
]

DIGEST_RECIPIENT_EMAIL = os.environ.get("DIGEST_RECIPIENT_EMAIL", "perogers@cotality.com")
DIGEST_SENDER_NAME = "AI UX Porridge"

EPISODES_DIR = "episodes"
EPISODES_INDEX_PATH = "episodes.json"
FEED_XML_PATH = "feed.xml"
RETENTION_EPISODES = 30

BASE_URL = os.environ.get("BASE_URL", "https://porridge101.github.io/aiuxpod")

PODCAST_TITLE = "AI UX Porridge"
PODCAST_DESCRIPTION = "A daily 1-2 minute briefing on the top AI and product design news."
PODCAST_AUTHOR = "Pete Rogers"
PODCAST_LANGUAGE = "en-AU"

# Below this many characters, a feed item's own content is treated as an
# excerpt and extract.py fetches the full article page instead of trusting
# per-source assumptions (which drift as sites change their feeds).
FULL_TEXT_MIN_CHARS = 1500

# Cap items kept per source per run so a high-volume outlet (TechCrunch runs
# ~20 AI posts a day) can't crowd out the rest. Keeps the pool varied.
MAX_ITEMS_PER_SOURCE = 5


@dataclass
class Source:
    name: str
    url: str
    category: str  # "ai", "design", "tech" or "toolkit"


# Reviewed 30 Nov 2026 against live feed health, freshness and how often each
# outlet actually made the cut. Removed: A List Apart (no post in 5 months),
# AI News (failed every run since at least October).
SOURCES = [
    # --- AI news: primary sources and trusted reporting/analysis ---
    Source("TechCrunch AI", "https://techcrunch.com/category/artificial-intelligence/feed/", "ai"),
    Source("The Verge AI", "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml", "ai"),
    Source("Ars Technica AI", "https://arstechnica.com/ai/feed/", "ai"),
    Source("MIT Technology Review AI", "https://www.technologyreview.com/topic/artificial-intelligence/feed/", "ai"),
    Source("Wired AI", "https://www.wired.com/feed/tag/ai/latest/rss", "ai"),
    Source("The Decoder", "https://the-decoder.com/feed/", "ai"),
    Source("MarkTechPost", "https://www.marktechpost.com/feed/", "ai"),
    Source("OpenAI News", "https://openai.com/news/rss.xml", "ai"),
    # Anthropic publishes no RSS; this is the widely used community-generated
    # feed (github.com/Olshansk/rss-feeds) - unofficial, so it may lag.
    Source("Anthropic News", "https://raw.githubusercontent.com/Olshansk/rss-feeds/main/feeds/feed_anthropic_news.xml", "ai"),
    Source("Google AI", "https://blog.google/technology/ai/rss/", "ai"),
    Source("Google DeepMind", "https://deepmind.google/blog/rss.xml", "ai"),
    Source("Hugging Face Blog", "https://huggingface.co/blog/feed.xml", "ai"),
    Source("Simon Willison", "https://simonwillison.net/atom/everything/", "ai"),
    Source("One Useful Thing", "https://www.oneusefulthing.org/feed", "ai"),  # Ethan Mollick
    # --- Tech in general: industry analysis and what the tech world reads ---
    Source("Platformer", "https://www.platformer.news/rss/", "tech"),  # Casey Newton
    Source("Hacker News (300+ points)", "https://hnrss.org/frontpage?points=300", "tech"),
    # --- Product / UX design ---
    Source("Jakob Nielsen (UX Tigers)", "https://jakobnielsenphd.substack.com/feed", "design"),
    Source("LukeW", "https://www.lukew.com/ff/rss.asp", "design"),
    Source("Figma Blog", "https://www.figma.com/blog/feed/atom.xml", "design"),
    Source("Lenny's Newsletter", "https://www.lennysnewsletter.com/feed", "design"),
    Source("UX Collective", "https://uxdesign.cc/feed", "design"),
    Source("Nielsen Norman Group", "https://www.nngroup.com/feed/rss/", "design"),
    Source("Smashing Magazine", "https://www.smashingmagazine.com/feed/", "design"),
    Source("UX Planet", "https://uxplanet.org/feed", "design"),
    Source("Fast Company Co.Design", "https://www.fastcompany.com/co-design/rss", "design"),
    Source("Sidebar.io", "https://sidebar.io/feed.xml", "design"),
    # Medium tag feeds - broad pool of recent UX/design writing (Medium has
    # no "top-ranked" RSS, so Claude's selection step ranks these).
    Source("Medium UX Design", "https://medium.com/feed/tag/ux-design", "design"),
    Source("Medium UX Research", "https://medium.com/feed/tag/ux-research", "design"),
    # The Rundown AI, TLDR AI, and Ben's Bites have no native RSS; they are
    # scraped from their web archives instead - see src/newsletters.py.
]

# Changelog/release-note feeds for the tools used day-to-day at work. Items
# from these land in the email's "Toolkit Updates" section, not the podcast
# script. Hotjar has no public feed (Beamer widget); claude.ai app updates
# have no feed either - Claude Code releases plus Anthropic News are the
# closest proxies.
TOOLKIT_SOURCES = [
    Source("Figma", "https://www.figma.com/release-notes/feed/atom.xml", "toolkit"),
    Source("GitHub Copilot", "https://github.blog/changelog/label/copilot/feed/", "toolkit"),
    # The Microsoft Copilot blog's own feed serves malformed XML; the
    # Microsoft 365 blog carries the same Copilot announcements.
    Source("Microsoft Copilot", "https://www.microsoft.com/en-us/microsoft-365/blog/feed/", "toolkit"),
    Source("Copilot Studio", "https://www.microsoft.com/en-us/microsoft-copilot/blog/copilot-studio/feed/", "toolkit"),
    Source("Gemini", "https://blog.google/products/gemini/rss/", "toolkit"),
    Source("Slack", "https://slack.com/release-notes/windows/rss", "toolkit"),
    Source("Microsoft Clarity", "https://clarity.microsoft.com/blog/feed/", "toolkit"),
    Source("Mixpanel", "https://docs.mixpanel.com/changelogs/rss.xml", "toolkit"),
    # Miro retired its product changelog feed (404); the developer changelog
    # is the only official one left and covers its AI/MCP features.
    Source("Miro", "https://developers.miro.com/changelog.rss", "toolkit"),
    Source("Claude", "https://github.com/anthropics/claude-code/releases.atom", "toolkit"),
    Source("Google Analytics", "https://blog.google/products/marketingplatform/rss/", "toolkit"),
    # Goose moved from block/goose to the Agentic AI Foundation in 2025;
    # goose-docs.ai is the homepage the repo itself lists.
    Source("Goose", "https://github.com/aaif-goose/goose/releases.atom", "toolkit"),
    Source("Goose", "https://goose-docs.ai/blog/rss.xml", "toolkit"),
]

# The only tools Toolkit Updates may cover. Anything else Claude proposes
# (Perplexity, VS Code, "Anthropic MCP" all slipped through in November) is
# dropped in summarize.py. Matched case-insensitively as a substring.
TOOLKIT_TOOL_NAMES = [
    "Figma", "Copilot", "Gemini", "Slack", "Clarity", "Mixpanel", "Miro",
    "Claude", "Hotjar", "Google Analytics", "Goose",
]

# How far back to look for news. The window runs from the previous episode
# (so Monday picks up the weekend, and a late run doesn't leave a gap),
# clamped to these bounds; stories already used are filtered by link anyway.
MIN_LOOKBACK_HOURS = 24
MAX_LOOKBACK_HOURS = 96

# Links from this many recent episodes can't be picked again, so the same
# article (or changelog entry) never runs on two days.
RECENT_EPISODES_FOR_DEDUPE = 10

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"
)
