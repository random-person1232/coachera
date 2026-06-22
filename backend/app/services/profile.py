"""The learner profile: a per-user markdown file of "coach notes" — who they
are, what they're chasing, what they've done, how they like to be coached. It
is rewritten by DeepSeek after every coach conversation and fed into every
prompt (chat, intake questions, plan generation), so each new plan and
conversation starts already knowing the learner.

One file per user (backend/data/profile-{user_id}.md, git-ignored with the
rest of data/) so notes never bleed across accounts.
"""
import threading

from ..database import DATA_DIR
from . import deepseek

_write_lock = threading.Lock()


def _profile_path(user_id: int):
    return DATA_DIR / f"profile-{user_id}.md"

PROFILE_SYSTEM = """You maintain "coach notes": a concise profile of one \
learner, read by their AI coach before every conversation. Rewrite the FULL \
notes each time, merging the existing notes with whatever the new excerpt \
reveals. Rules:
- Markdown, under 220 words, exactly these sections: \
**Who they are** / **Learning goals** / **Wins so far** / \
**Struggles & blockers** / **Coaching preferences**. \
Use "—" for an empty section.
- Only facts evidenced by the notes or the excerpt. No speculation, no filler.
- Keep the essence: equipment they own, skill levels, proof they've shown, \
recurring obstacles, tone they respond to. Drop stale or superseded details.
- Write in third person ("They…"). Output ONLY the markdown notes."""


def read_profile(user_id: int) -> str:
    try:
        return _profile_path(user_id).read_text(encoding="utf-8").strip()
    except FileNotFoundError:
        return ""


def _rewrite(user_id: int, excerpt: str, context: str) -> None:
    current = read_profile(user_id)
    resp = deepseek.client().chat.completions.create(
        model=deepseek.MODEL,
        messages=[
            {"role": "system", "content": PROFILE_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"CURRENT NOTES:\n{current or '(none yet)'}\n\n"
                    f"NEW EXCERPT ({context}):\n{excerpt}\n\n"
                    "Rewrite the full coach notes now."
                ),
            },
        ],
        temperature=0.3,
        max_tokens=600,
    )
    text = (resp.choices[0].message.content or "").strip()
    if text:
        path = _profile_path(user_id)
        with _write_lock:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")


def update_profile_async(user_id: int, excerpt: str, context: str) -> None:
    """Fire-and-forget profile rewrite; never blocks or raises."""

    def job():
        try:
            _rewrite(user_id, excerpt, context)
        except Exception:
            pass  # profile updates are best-effort

    threading.Thread(target=job, daemon=True).start()
