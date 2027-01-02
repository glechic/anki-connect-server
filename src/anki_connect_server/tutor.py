"""Native single-card grading, with scheduler admission before Grade Now."""

from __future__ import annotations

import time
from typing import TYPE_CHECKING, Literal

from anki.consts import (
    QUEUE_TYPE_DAY_LEARN_RELEARN,
    QUEUE_TYPE_LRN,
    QUEUE_TYPE_NEW,
    QUEUE_TYPE_REV,
    QUEUE_TYPE_SUSPENDED,
)
from anki.scheduler_pb2 import CardAnswer

if TYPE_CHECKING:
    from anki.cards import Card
    from anki.collection import Collection


def check_eligible(col: Collection, card: Card) -> None:
    """Check the card and the remaining native quota along its whole deck path."""
    queue = card.queue
    if queue == QUEUE_TYPE_SUSPENDED:
        raise ValueError("Card suspended")
    if queue < 0:
        raise ValueError("Card buried")
    if card.odid or queue not in (
        QUEUE_TYPE_NEW,
        QUEUE_TYPE_LRN,
        QUEUE_TYPE_REV,
        QUEUE_TYPE_DAY_LEARN_RELEARN,
    ):
        raise ValueError("Filtered or unsupported card. Use native scheduled study")
    if queue == QUEUE_TYPE_LRN:
        # Intraday learning is independent of the daily review quota.
        if card.due > time.time():
            raise ValueError("Learning card not due")
        return
    if queue != QUEUE_TYPE_NEW and card.due > col.sched.today:
        raise ValueError("Card not due")

    # Grade Now itself ignores caps. Use Anki's capped counts, never uncapped
    # inventory. A tutor can choose which eligible card consumes an open slot.
    tree = col.sched.deck_due_tree()
    for did in [card.did, *(d["id"] for d in col.decks.parents(card.did))]:
        node = col.decks.find_deck_in_tree(tree, did)
        if node is None:
            raise ValueError("Cannot establish deck limits")
        if queue == QUEUE_TYPE_NEW:
            slots = node.new_count
        elif queue == QUEUE_TYPE_REV:
            slots = node.review_count
        else:
            slots = node.learn_count - node.intraday_learning
        if slots <= 0:
            raise ValueError("Native daily limit or no available slot")


def grade_selected(col: Collection, card: Card, ease: Literal[1, 2, 3, 4]) -> None:
    ratings = (CardAnswer.AGAIN, CardAnswer.HARD, CardAnswer.GOOD, CardAnswer.EASY)
    # Native Anki operation. No synthetic revlog rows or retry on failure.
    col._backend.grade_now(card_ids=[card.id], rating=ratings[ease - 1])  # pyright: ignore[reportPrivateUsage]
