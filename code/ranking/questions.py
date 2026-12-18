"""Everything about *what we ask Jev* and *how the answers become a rank* lives here.

Jev makes small judgments; the decision (the rank) is made in code below, where it is visible and
testable. Wording, score levels, thresholds and weights are all in this one file on purpose.
"""
import re

from typesafe_sdk import Noul, Score

MODEL = "jev-1.14.0"  # pinned so every stored score comes from the same model version
OPENING_WORDS = 150   # how much of the article Jev reads

# Noul reading (skill's starting points): above YES = yes, below NO = no, between = unsettled.
YES, NO = 0.7, 0.3

# One judgment per question, concrete and observable. `article` is the state field they refer to.
NOULS = {
    "funny": "Is the story in `article` humorous, absurd or quirky?",
    "surprising": "Would most readers find the event in `article` surprising or unusual?",
    "human_interest": "Is `article` a heartwarming human-interest story?",
    "famous_figure": "Is `article` mainly about a world-famous person or place?",
    "major_event": "Is `article` about an event that made international headlines?",
    "routine": "Is `article` a routine report such as a match score, a statistic, a schedule or an "
               "official announcement?",
}

# Asked separately (only for articles that already rank well) and NOT part of the rank: it is a
# filter for a "light mode". P(grim) < NO means safe to show as light; > YES means serious/tragic.
EXTRA_NOULS = {
    "grim": "Is `article` a grim story about death, violence or abuse?",
}

# Asked for the light articles to decide which ones are worth indexing. A reader writes a comment about their
# own life or opinions, so an article only works as a reply if a person can relate to it or take a side.
REPLY_NOULS = {
    "everyday": "Is `article` about something ordinary people deal with in daily life, such as housing, work, "
                "money, transport, food, schools, pets, neighbours or technology at home?",
    "relatable": "Could an ordinary reader agree or disagree with a point made in `article`, or recognise their own "
                 "life in it?",
    "one_off": "Is `article` only a report of a single one-off event, such as an accident, a ceremony, a match "
               "result, a court ruling or an official announcement?",
}

# Weights for the reply-worthiness rank (code decides; the raw answers are stored). Tunable without new API calls.
REPLY_WEIGHTS = {"everyday": 0.35, "relatable": 0.35, "human": 0.15, "quirk": 0.15, "one_off": -0.30}

# Each level is a situation that reads sensibly on its own.
ENGAGING = {
    "instructions": "How engaging would `article` be to a general reader?",
    "criteria": [
        "A routine item that matters mainly to specialists or people directly involved",
        "A mildly informative item that a general reader would skim",
        "An interesting story that many readers would finish and mention to someone",
        "A gripping or memorable story that readers would remember for years",
    ],
}

# Placeholder weights for the "famous or fun" rank. They are meant to be tuned from the pilot;
# the raw answers are kept so changing them never needs a new API call.
WEIGHTS = {"engaging": 0.35, "quirk": 0.25, "known": 0.20, "human": 0.10, "routine": -0.20}


def build_questions() -> dict:
    qs = {name: Noul(instructions=text) for name, text in NOULS.items()}
    qs["engaging"] = Score(instructions=ENGAGING["instructions"], criteria=ENGAGING["criteria"])
    return qs


def build_extra_questions() -> dict:
    return {name: Noul(instructions=text) for name, text in EXTRA_NOULS.items()}


def build_reply_questions() -> dict:
    return {name: Noul(instructions=text) for name, text in REPLY_NOULS.items()}


def reply_rank(answers: dict) -> float:
    """How well an article can stand as a reply to an ordinary comment (roughly -0.3 to 1). Needs REPLY_NOULS answers."""
    parts = {
        "everyday": answers["everyday"],
        "relatable": answers["relatable"],
        "human": answers["human_interest"],
        "quirk": max(answers["funny"], answers["surprising"]),
        "one_off": answers["one_off"],
    }
    return sum(REPLY_WEIGHTS[k] * v for k, v in parts.items())


def opening(text: str, words: int = OPENING_WORDS) -> str:
    return " ".join(re.sub(r"\s+", " ", text).split()[:words])


PUBLICATIONS = {"wikinews": "Wikinews", "globalvoices": "Global Voices"}


def build_state(article: dict) -> dict:
    """What a person would look at: where it's from, the headline, its topics, and the opening."""
    return {
        "article": {
            "publication": PUBLICATIONS.get(article["source"], article["source"]),
            "title": article["title"],
            "topics": article["categories"][:8],
            "opening": opening(article["body_text"]),
        }
    }


def verdict(p: float) -> str:
    return "yes" if p > YES else "no" if p < NO else "unsettled"


def composite(answers: dict) -> dict:
    """answers: {'funny': 0.9, ..., 'engaging': 2.3}  ->  parts and the final rank (roughly 0 to 1)."""
    known = max(answers["famous_figure"], answers["major_event"])
    parts = {
        "engaging": answers["engaging"] / (len(ENGAGING["criteria"]) - 1),
        "quirk": max(answers["funny"], answers["surprising"]),
        "known": known,
        "human": answers["human_interest"],
        # Decided with the user: a routine report is only penalised when it is NOT famous, so a
        # famous result (e.g. a Champions League final) keeps its rank.
        "routine": answers["routine"] * (1 - known),
    }
    rank = sum(WEIGHTS[k] * v for k, v in parts.items())
    return {**parts, "rank": rank}
