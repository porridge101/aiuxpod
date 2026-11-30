import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

import anthropic

from src.config import ANTHROPIC_API_KEY, CLAUDE_MODEL, TOOLKIT_TOOL_NAMES
from src.extras import _words, find_repeat
from src.fetch import Item
from src.newsletters import NEWSLETTER_NAMES

AEST = timezone(timedelta(hours=10))

PUBLISH_TOOL = {
    "name": "publish_episode",
    "description": "Publish today's podcast episode script and per-story digest.",
    "input_schema": {
        "type": "object",
        "properties": {
            "script": {
                "type": "string",
                "description": (
                    "The ~300 word (250-350 word) audio script for the news stories. "
                    "Casual spoken English. Open with the date, go straight into the "
                    "stories, no 'welcome to the show' fluff. Do NOT include the toolkit "
                    "updates or a sign-off here - they go in toolkit_script."
                ),
            },
            "toolkit_script": {
                "type": "string",
                "description": (
                    "A short spoken segment (50-110 words) read after the news stories. "
                    "Opens with a clear pivot like 'Quick toolkit check before you go.' "
                    "One casual sentence per toolkit update. If there are no toolkit "
                    "updates, don't mention the toolkit at all - no pivot, no 'nothing "
                    "today' line - go straight to the joke. Then deliver today's joke with exactly ONE short "
                    "lead-in - 'Oh, and before I go, heard this one today' - never two "
                    "stacked lead-ins. Keep the joke to 2-3 sentences, then the sign-off "
                    "given in today's delivery notes."
                ),
            },
            "national_day": {
                "type": "string",
                "description": (
                    "The national/world day you picked for the opening shoutout, copied "
                    "exactly from the list provided. Empty string if no list was provided "
                    "- never invent one."
                ),
            },
            "joke": {
                "type": "string",
                "description": (
                    "The joke you picked, as clean readable text for the email "
                    "(setup and punchline). Empty string if no candidates were provided."
                ),
            },
            "stories": {
                "type": "array",
                "minItems": 3,
                "maxItems": 5,
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {
                            "type": "integer",
                            "description": "The id of the source item this story is based on.",
                        },
                        "headline": {
                            "type": "string",
                            "description": "A short punchy headline for this story.",
                        },
                        "bullets": {
                            "type": "array",
                            "minItems": 3,
                            "maxItems": 3,
                            "items": {"type": "string"},
                            "description": "Exactly 3 bullet points with the key information.",
                        },
                        "topic": {
                            "type": "string",
                            "enum": ["ai", "design", "tech"],
                            "description": (
                                "What the story is actually about, regardless of which "
                                "outlet ran it: 'design' only for digital product design "
                                "(see the definition in the rules), 'tech' for general "
                                "tech-industry news, 'ai' for AI news."
                            ),
                        },
                    },
                    "required": ["id", "headline", "bullets", "topic"],
                },
            },
            "toolkit_updates": {
                "type": "array",
                "description": (
                    "Feature updates to the listener's own tools (the named list in the "
                    "rules). One entry per genuinely useful update. Empty array if "
                    "nothing noteworthy."
                ),
                "items": {
                    "type": "object",
                    "properties": {
                        "id": {
                            "type": "integer",
                            "description": "The id of the source item this update is based on.",
                        },
                        "tool": {
                            "type": "string",
                            "description": "The tool name, from the listener's tool list.",
                        },
                        "summary": {
                            "type": "string",
                            "description": "One sentence: what changed and why it matters.",
                        },
                    },
                    "required": ["id", "tool", "summary"],
                },
            },
        },
        "required": ["script", "toolkit_script", "stories", "toolkit_updates", "national_day", "joke"],
    },
}

SYSTEM_PROMPT = f"""You produce a daily AI + product-design news podcast script and email digest. The listener is an Australian principal product designer catching up over breakfast. They want to stay sharp on AI, digital product design, and the tech industry - what's changing, what it means for how products get designed and built, and what's worth trying.

Voice and tone for anything spoken (script and toolkit_script):
- Write the way a sharp, friendly colleague talks, not the way a news anchor reads. Contractions always ("it's", "they're", "won't"). Short sentences. Plain words over corporate ones.
- Signpost every story change so the listener always knows where they are. Use the signposts given in today's delivery notes - they change daily so the show doesn't sound templated. Never number stories like a list.
- Sound like an actual human recording in one take. Today's delivery notes name the human moment(s) to include - you MUST include them, written naturally into the script, not as stage directions. Ellipses and dashes read as natural pauses; use them for those moments.
- One conversational aside or reaction per episode is welcome ("which, honestly, was overdue"). Don't overdo it.
- Put a blank line between stories; it reads as a natural pause in the audio.
- No emojis, no headings, no square-bracket stage directions; this text is read aloud verbatim.

Opening (in the script):
- Open with the date, then the day-of-week greeting below if there is one for today.
- Then a quick shoutout to the funniest or most interesting national/world day from the list provided, and land a deliberately groan-worthy pun or bit of wordplay built off its name. "It's also National Freezer Pop Day, so let's hope today's news doesn't leave you cold." Cheesy is the target; commit to it rather than apologising for it.
- Pick a light-hearted day. Skip awareness days, memorials, independence days and anything serious or tragic - a pun on those lands badly.
- If no national days were provided, skip the shoutout entirely. Never invent a day that isn't on the list.
- Keep the whole opening to two or three lines, then into the news.

Day-of-week greeting (Mondays and Fridays only, straight after the date):
- Monday: wry sympathy that it's Monday. "Sorry - it's Monday. I don't make the rules." Rueful, never chirpy.
- Friday: genuine Friday cheer. "Happy Friday, you've basically made it."
- Every other day: no greeting at all, straight into the national day.

The joke (in toolkit_script):
- Pick the best pun or wordplay joke among the candidates - puns are the house style.
- Keep it work-appropriate; this gets played in an office and around colleagues. No sexual content, no crude body/bodily-function humour, no swearing, nothing dark (death, illness, violence), nothing hateful, and nothing about real, named people.
- No gender or relationship stereotype jokes: nothing about wives, husbands, girlfriends, boyfriends, marriage, blondes, or "men do X / women do Y".
- Choose from today's candidates - they're all ones the listener hasn't heard yet. Don't substitute a well-known joke from memory.
- Only if none of the candidates are usable, write your own clean, original pun.
- Retell it naturally in the host's voice, but keep it tight: 2-3 sentences, setup straight into punchline. No extra beat or commentary after the punchline.

What counts as a design story:
- "Design" means DIGITAL PRODUCT DESIGN: UX and UI, interaction and service design, design systems, design tooling (Figma, AI design tools, prototyping), UX research, accessibility, content design, design leadership and the design profession, and how AI is changing product design work.
- It does NOT mean brand campaigns, advertising, packaging, fashion, sneakers, sports kits, furniture, architecture, urban design, or consumer-product launches. Treat those as low priority - only pick one if it carries a clear lesson for digital product designers, and never count it as design.

Rules for the script and stories:
- Only use the stories provided below. Never invent stories, facts, or details not present in the source material.
- Dedupe overlapping coverage of the same story; pick the single most informative source for it.
- Pick 4-5 stories with a genuine balance: 2-3 design stories and 2 AI stories, plus optionally one 'tech' story if there's a genuinely big tech-industry development a product designer should know about.
- You MUST include at least 2 design stories whenever there are 3 or more distinct, decent design candidates. Only drop to one if the design candidates are genuinely thin that day - never pad with filler.
- At most ONE story per outlet - spread the picks across different publishers.
- Prefer stories with consequences for how products get designed, built or used. Funding rounds, executive moves, earnings and corporate drama are low priority unless they genuinely change something for the listener.
- Avoid running-story fatigue: check the "recently covered" list. Don't re-cover a story from the last few episodes unless there's a materially new development, and never more than one story on the same ongoing saga in an episode.
- Use the coverage signals: an item "also covered by" several outlets, or the lead story of a newsletter, is probably one of the day's genuinely important stories.
- Skip anything that reads as sponsored, an advert, or a product promotion.
- The script must stay within 250-350 words. Casual does not mean longer: keep each story to 60-80 words, and cut the weakest story rather than squeezing five in.
- Every story you pick for the script must also appear in the structured "stories" output, referenced by its id.
- Items marked (toolkit) are for toolkit_updates and toolkit_script only, never for the script or stories.

Rules for toolkit_updates and toolkit_script:
- The listener's tools are exactly: {", ".join(TOOLKIT_TOOL_NAMES)}. Only cover updates to these tools - nothing else, however interesting. (Updates may come from (toolkit) items or from news items about one of these tools.)
- Cover new features or meaningful changes a product designer would notice or use.
- Skip routine patch releases, bug-fix-only or version-bump notes, developer-only plumbing, marketing fluff, and anything with no user-facing change.
- Empty array (and a joke-and-sign-off-only toolkit_script) is the right answer when nothing qualifies.
"""

# Varied by code, not left to the model: left to itself it used "First up"
# in 20/20 episodes and never once did the requested sip of tea.
_SIGNPOST_SETS = [
    ["First up...", "Next one...", "Now for some design news...", "Last one for today..."],
    ["Kicking off with...", "Meanwhile...", "Over in design land...", "And finally..."],
    ["Top of the pile today...", "Next up...", "Switching to design...", "Last but not least..."],
    ["Let's start with...", "Also worth knowing...", "Design corner now...", "One more before you go..."],
    ["Biggest story first...", "Elsewhere...", "For the designers...", "To wrap up the news..."],
    ["Right, to business...", "On a related note...", "Now, design...", "Lastly..."],
]
_HUMAN_MOMENTS = [
    "a quick sip of tea before one of the later stories, e.g. 'hang on... quick sip of tea... right, where was I'",
    "a tiny self-correction on a number, date or name, e.g. 'that's eight- sorry, eighty billion'",
    "a trailing thought after a big number or claim, e.g. 'which is... yeah, a lot of money'",
    "a mid-sentence restart, e.g. 'The new- actually, let me back up a second.'",
    "a brief, genuine reaction to one story, e.g. 'honestly? Fair enough.'",
    "starting one story with a casual filler, e.g. 'Righto,' or 'Look,'",
]
_SIGNOFFS_WEEKDAY = [
    "Catch you tomorrow.",
    "That's your porridge for today - see you tomorrow.",
    "Right, go have a good one.",
    "That's me - back tomorrow.",
]
_SIGNOFFS_FRIDAY = [
    "Have a great weekend - see you Monday.",
    "Enjoy the weekend, I'll see you Monday.",
    "That's the week done - have a good weekend.",
]


def _delivery_notes(today: datetime) -> str:
    rng = random.Random(today.strftime("%Y-%m-%d"))
    signposts = rng.choice(_SIGNPOST_SETS)
    moments = rng.sample(_HUMAN_MOMENTS, k=rng.choice([1, 2]))
    signoff = rng.choice(_SIGNOFFS_FRIDAY if today.weekday() == 4 else _SIGNOFFS_WEEKDAY)
    return "\n".join(
        [
            "Today's delivery notes (follow these):",
            f"- Signposts to use, in order (adapt the wording to fit): {' / '.join(signposts)}",
            "- Human moment(s) to include, naturally: " + "; and ".join(moments),
            f"- Sign-off for the end of toolkit_script: \"{signoff}\"",
        ]
    )


def _recent_coverage(recent_episodes: list[dict]) -> list[str]:
    lines = []
    for ep in recent_episodes:
        if ep.get("stories"):
            heads = "; ".join(s["headline"] for s in ep["stories"])
            lines.append(f"- {ep['date']}: {heads}")
        else:  # episodes from before story metadata was recorded
            lines.append(f"- {ep['date']}: {' '.join(ep['description'].split())[:600]}")
    return lines


def _build_user_prompt(
    items: list[Item],
    national_days: list[str],
    jokes: list[str],
    recent_episodes: list[dict],
    joke_history: list[str],
) -> str:
    now = datetime.now(AEST)
    lines = [f"Today's date (AEST): {now.strftime('%A, %d %B %Y')}", "", _delivery_notes(now), ""]

    coverage = _recent_coverage(recent_episodes)
    if coverage:
        lines.append("Recently covered (don't repeat without a material new development):")
        lines.extend(coverage)
        lines.append("")

    lines.append("Source items:")
    for idx, item in enumerate(items):
        signals = []
        if item.source in NEWSLETTER_NAMES:
            signals.append(f"this is the lead story of today's {item.source} newsletter")
        if item.also_covered_by:
            signals.append(f"also covered by: {', '.join(sorted(set(item.also_covered_by)))}")
        signal_line = f"\nCoverage signal: {'; '.join(signals)}" if signals else ""
        lines.append(
            f"\n[id={idx}] ({item.category}) {item.title}\nSource: {item.source}"
            f"{signal_line}\n{item.content[:2000]}"
        )

    if national_days:
        lines.append("\nToday's national/world days (pick one for the opening shoutout):")
        lines.extend(f"- {d}" for d in national_days)
    else:
        lines.append("\nNo national days list today - skip the shoutout.")

    # Only fresh candidates go in. The used-joke history is deliberately NOT
    # shown: listing banned jokes next to the candidates made the model pick
    # them (dry run, 30 Nov: it chose a "never reuse" joke three times running).
    # Candidates are pre-filtered against history in code, and _problems()
    # still catches a repeat if the model writes its own.
    if jokes:
        lines.append("\nToday's joke candidates - all fresh, pick the best pun from these:")
        lines.extend(f"- {j}" for j in jokes)
    return "\n".join(lines)


@dataclass
class Story:
    id: int
    headline: str
    bullets: list[str]
    item: Item
    topic: str = "ai"


@dataclass
class ToolkitUpdate:
    tool: str
    summary: str
    item: Item


@dataclass
class Episode:
    script: str
    stories: list[Story]
    toolkit_updates: list[ToolkitUpdate] = field(default_factory=list)
    toolkit_script: str = ""
    national_day: str = ""
    joke: str = ""

    @property
    def full_script(self) -> str:
        """Everything read aloud: news stories, then the toolkit segment."""
        if self.toolkit_script:
            return f"{self.script}\n\n{self.toolkit_script}"
        return self.script


def _is_toolkit_tool(name: str) -> bool:
    name = name.lower()
    return any(t.lower() in name for t in TOOLKIT_TOOL_NAMES)


_COMMON_CAPS = {
    "The", "This", "That", "These", "Those", "There", "Their", "They", "And", "But",
    "For", "With", "From", "When", "What", "Why", "How", "Its", "It's", "New", "Now",
    "Even", "Also", "Just", "More", "Most", "Some", "All", "One", "Two", "Not",
}


def _story_in_script(story: dict, item: Item, script: str) -> bool:
    """Rough check that a listed story is actually talked about: at least one
    distinctive name or number from its headline/bullets appears in the
    script. Catches the 30 Nov dry-run bug where a revision updated the
    story list but left the old story in the spoken script."""
    # Each bullet's first word is capitalised by grammar, not because it's a
    # name ("Still years away", "Startups claim...") - skip it. Headline
    # first words usually ARE names ("Nvidia pauses...") so they stay.
    words = story.get("headline", "").split()
    for bullet in story.get("bullets", []):
        words += bullet.split()[1:]
    tokens = {
        tok.strip(".,:;!?'\"()").rstrip("'s")
        for tok in words
        if (tok[:1].isupper() or any(c.isdigit() for c in tok))
    }
    tokens = {t for t in tokens if len(t) >= 3 and t not in _COMMON_CAPS}
    tokens.add(item.source.split()[0])  # hosts often name the outlet
    script_lower = script.lower()
    return any(t.lower() in script_lower for t in tokens)


def _call_claude(client, messages):
    """Returns (episode_input, tool_use_block)."""
    response = client.messages.create(
        model=CLAUDE_MODEL,
        max_tokens=8000,
        system=SYSTEM_PROMPT,
        tools=[PUBLISH_TOOL],
        tool_choice={"type": "tool", "name": "publish_episode"},
        messages=messages,
    )
    # Haiku 5.5 can decline via a safety classifier, with no server-side
    # fallback. Fail loudly with the reason rather than a bare StopIteration.
    if response.stop_reason == "refusal":
        details = getattr(response, "stop_details", None)
        raise RuntimeError(f"Claude declined to write the episode: {details}")
    for block in response.content:
        if block.type == "tool_use":
            return block.input, response.content
    raise RuntimeError(f"No episode returned (stop_reason={response.stop_reason})")


def _problems(result: dict, all_items: list[Item], items: list[Item],
              national_days: list[str], joke_history: list[str]) -> list[str]:
    problems = []
    stories = result.get("stories", [])

    bad_ids = [s["id"] for s in stories if not 0 <= s["id"] < len(all_items)]
    if bad_ids:
        return [f"Story ids {bad_ids} don't exist - use only the ids listed."]

    # Design counts by what the story is about, never by which outlet ran it:
    # a dev-tooling post from Sidebar.io isn't design (16 Nov had zero real
    # design stories while passing the old outlet-based check).
    design_available = sum(1 for i in items if i.category == "design")
    design_target = 2 if design_available >= 3 else min(design_available, 1)
    design_picked = sum(1 for s in stories if s.get("topic") == "design")
    if design_picked < design_target:
        problems.append(
            f"You included {design_picked} digital-product-design stories but need at "
            f"least {design_target}. Brand, ad, fashion, architecture and consumer-product "
            "stories don't count. Swap in the strongest real product-design candidates."
        )

    outlets = [all_items[s["id"]].source for s in stories]
    doubled = sorted({o for o in outlets if outlets.count(o) > 1})
    if doubled:
        problems.append(
            f"You took more than one story from {', '.join(doubled)}. Use at most one "
            "story per outlet - replace the extras with stories from other publishers."
        )

    if any(all_items[s["id"]].category == "toolkit" for s in stories):
        problems.append("A (toolkit) item was used as a story - toolkit items go in toolkit_updates only.")

    off_list = sorted({u["tool"] for u in result.get("toolkit_updates", []) if not _is_toolkit_tool(u["tool"])})
    if off_list:
        problems.append(
            f"Toolkit updates for {', '.join(off_list)} aren't the listener's tools. Remove "
            "them from toolkit_updates AND from toolkit_script."
        )

    word_count = len(result.get("script", "").split())
    if word_count > 350:
        problems.append(
            f"Your script is {word_count} words; the hard limit is 350. Rewrite at "
            "270-320 words - cut a whole story rather than trimming each one evenly."
        )

    day = result.get("national_day", "").strip()
    if not national_days and day:
        problems.append(
            f"No national days list was provided, but you used '{day}'. Remove the "
            "shoutout entirely and set national_day to an empty string."
        )
    elif day and not any(day.lower() in d.lower() or d.lower() in day.lower() for d in national_days):
        problems.append(f"'{day}' isn't on today's national days list - pick one from the list exactly.")

    script = result.get("script", "")
    missing = [
        s["headline"] for s in stories if not _story_in_script(s, all_items[s["id"]], script)
    ]
    if missing:
        problems.append(
            f"These stories are in your stories list but not in the spoken script: "
            f"{'; '.join(missing)}. The script must cover exactly the stories in the "
            "list, in the same order, and nothing else."
        )

    joke = result.get("joke", "")
    joke_words = _words(joke)
    spoken = _words(result.get("toolkit_script", ""))
    if joke_words and len(joke_words & spoken) / len(joke_words) < 0.5:
        problems.append(
            "The joke is in the joke field but isn't told in toolkit_script. Deliver it "
            "in toolkit_script (one short lead-in, then the joke), before the sign-off."
        )

    repeat = find_repeat(joke, joke_history) if joke else None
    if repeat:
        problems.append(
            f"Your joke repeats one already told (\"{repeat}\"). Replace it with a "
            "different candidate from today's list, in both the joke field and toolkit_script."
        )
    return problems


def summarize(
    items: list[Item],
    toolkit_items: list[Item] | None = None,
    national_days: list[str] | None = None,
    jokes: list[str] | None = None,
    recent_episodes: list[dict] | None = None,
    joke_history: list[str] | None = None,
) -> Episode:
    toolkit_items = toolkit_items or []
    national_days = national_days or []
    jokes = jokes or []
    recent_episodes = recent_episodes or []
    joke_history = joke_history or []
    all_items = items + toolkit_items

    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    user_prompt = _build_user_prompt(all_items, national_days, jokes, recent_episodes, joke_history)
    messages = [{"role": "user", "content": user_prompt}]
    result, content = _call_claude(client, messages)

    # Rules occasionally get ignored. Hand the attempt back with the specific
    # problems so Claude revises it; regenerating from scratch just traded
    # one violation for another (dry run, 30 Nov: TechCrunch doubled, then
    # Fast Company + Verge, then The Decoder).
    for attempt in range(3):
        problems = _problems(result, all_items, items, national_days, joke_history)
        if not problems:
            break
        print(f"  revision {attempt + 1}: {' / '.join(problems)}")
        tool_use_id = next(b.id for b in content if b.type == "tool_use")
        messages += [
            {"role": "assistant", "content": content},
            {
                "role": "user",
                "content": [{
                    "type": "tool_result",
                    "tool_use_id": tool_use_id,
                    "is_error": True,
                    "content": (
                        "Not published - fix these and call publish_episode again with the "
                        "complete revised episode: " + " ".join(problems)
                        + " Whatever you change, rewrite the script and toolkit_script so "
                        "they match the final stories, toolkit_updates and joke exactly - "
                        "every listed story spoken, in order, nothing extra, and the joke "
                        "told before the sign-off."
                    ),
                }],
            },
        ]
        result, content = _call_claude(client, messages)
    else:
        leftover = _problems(result, all_items, items, national_days, joke_history)
        if leftover:
            print(f"  WARNING: publishing with unresolved issues: {' / '.join(leftover)}")

    stories = [
        Story(
            id=s["id"], headline=s["headline"], bullets=s["bullets"],
            item=all_items[s["id"]], topic=s.get("topic", "ai"),
        )
        for s in result["stories"]
        if 0 <= s["id"] < len(all_items)
    ]
    toolkit_updates = []
    for u in result.get("toolkit_updates", []):
        if not 0 <= u["id"] < len(all_items):
            continue
        if not _is_toolkit_tool(u["tool"]):
            print(f"  dropped toolkit update for '{u['tool']}' (not one of the listener's tools)")
            continue
        toolkit_updates.append(ToolkitUpdate(tool=u["tool"], summary=u["summary"], item=all_items[u["id"]]))

    return Episode(
        script=result["script"],
        stories=stories,
        toolkit_updates=toolkit_updates,
        toolkit_script=result.get("toolkit_script", ""),
        national_day=result.get("national_day", "") if national_days else "",
        joke=result.get("joke", ""),
    )
