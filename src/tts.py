import asyncio
import os
from datetime import date

import edge_tts

from src.config import EPISODES_DIR, TTS_RATE, TTS_VOICE, VOICE_POOL


def voice_for_date(episode_date: str) -> str:
    """Steps through VOICE_POOL one voice per weekday, so every voice gets a
    turn before any repeats and neighbouring days always differ in accent and
    gender. (The old hash pick gave Ava three of 20 episodes, two in a row,
    and an Australian voice only once.) Deterministic, so reruns match."""
    if TTS_VOICE:
        return TTS_VOICE
    day = date.fromisoformat(episode_date[:10])
    # Ordinal 1 (1 Jan, year 1) is a Monday, so (ordinal - 1) // 7 counts
    # Monday-start weeks; five slots per week makes Fri -> Mon consecutive.
    weekday_index = ((day.toordinal() - 1) // 7) * 5 + min(day.weekday(), 4)
    return VOICE_POOL[weekday_index % len(VOICE_POOL)]


async def _synthesize(text: str, out_path: str, voice: str) -> None:
    communicate = edge_tts.Communicate(text, voice, rate=TTS_RATE)
    await communicate.save(out_path)


def synthesize_episode(script: str, episode_date: str, out_dir: str | None = None) -> str:
    out_dir = out_dir or EPISODES_DIR
    os.makedirs(out_dir, exist_ok=True)
    out_path = os.path.join(out_dir, f"{episode_date}.mp3")
    voice = voice_for_date(episode_date)
    print(f"  Voice: {voice}")
    asyncio.run(_synthesize(script, out_path, voice))
    return out_path


if __name__ == "__main__":
    from datetime import datetime

    sample = (
        "Wednesday, 2nd of July. Three quick AI stories today. "
        "First, this is a test of the text to speech pipeline. "
        "Second, it should sound like a real Australian voice. "
        "Third, and that's a wrap for today. See you tomorrow."
    )
    path = synthesize_episode(sample, datetime.now().strftime("%Y-%m-%d-test"))
    print(f"Wrote {path}")
