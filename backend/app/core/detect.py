"""Turning groups of related claims into baskets that cannot lose.

Two facts about claims are enough for every kind of gap:

- A **chain** is a list of claims in which each one contains the next: if
  "over 226.5" is true, so is "over 224.5"; if it happened by January, it
  happened by March. YES on the wider claim plus NO on the narrower one always
  pays at least one dollar. When the two are the same claim on two exchanges,
  it pays exactly one.
- A **set** is a list of claims of which at most one can be true. NO on any k
  of them pays at least k - 1. If one of them must be true, YES on all of them
  pays exactly one.

Legs that mean the same thing sit in the same slot, whatever exchange they are
on, and the cheapest one is bought.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence

from app.core.model import Basket, Event, Leg, Slot


@dataclass(slots=True)
class Claim:
    """Something that is true or false, and the legs that pay when it is true."""

    label: str
    legs: List[Leg]
    inverse: str = ""  # how to say that it is false

    @property
    def yes(self) -> Slot:
        return Slot(self.label, self.legs)

    @property
    def no(self) -> Slot:
        return Slot(self.inverse or f"Not {self.label}", [leg.flip() for leg in self.legs])

    @property
    def venues(self) -> set:
        return {leg.market.venue for leg in self.legs}


@dataclass(slots=True)
class Chain:
    """Claims from the widest (true most often) to the narrowest."""

    title: str
    claims: List[Claim]
    note: str = ""
    off: str = ""
    ends: Optional[float] = None
    in_play: bool = False
    category: str = ""


@dataclass(slots=True)
class Exclusive:
    """Claims of which at most one can be true; `complete` if one must be."""

    id: str
    title: str
    claims: List[Claim]
    complete: bool
    note: str = ""
    off: str = ""
    ends: Optional[float] = None
    in_play: bool = False
    frees_cash: bool = False
    category: str = ""


# A wider/narrower pair further than this from a gap is not worth a line of its
# own; the best pair of every chain is kept regardless.
KEEP_WITHIN = 0.03


def _key(claim: Claim) -> str:
    return "+".join(sorted({leg.market.key + ("" if leg.side == "yes" else "!") for leg in claim.legs}))


def notes_of(claims: Sequence[Claim]) -> str:
    """How the rules differ wherever a leg stands in for one on the other exchange."""
    return " ".join(dict.fromkeys(leg.note for claim in claims for leg in claim.legs if leg.note))


def chain_baskets(chain: Chain) -> List[Basket]:
    out: List[Basket] = []
    common = dict(ends=chain.ends, off=chain.off, in_play=chain.in_play, category=chain.category)
    for claim in chain.claims:
        if len(claim.venues) > 1:
            out.append(Basket(id=f"pair:{_key(claim)}", kind="pair", title=chain.title, slots=[claim.yes, claim.no], note=chain.note, **common))
    best: Optional[Basket] = None
    for i, wide in enumerate(chain.claims):
        for narrow in chain.claims[i + 1 :]:
            basket = Basket(id=f"order:{_key(wide)}>{_key(narrow)}", kind="order", title=chain.title, slots=[wide.yes, narrow.no], note=chain.note, **common)
            estimate = basket.estimate
            if estimate is None:
                continue
            if estimate > -KEEP_WITHIN:
                out.append(basket)
            elif best is None or estimate > (best.estimate or -9):
                best = basket
    if best is not None and not any(b.kind == "order" for b in out):
        out.append(best)
    return out


def _set_id(kind: str, slots: List[Slot]) -> str:
    """The same set seen from both exchanges is one basket, not two."""
    keys = sorted("+".join(sorted(leg.market.key for leg in slot.legs)) for slot in slots)
    return f"{kind}:{hashlib.sha256('|'.join(keys).encode()).hexdigest()[:16]}"


def set_baskets(group: Exclusive) -> List[Basket]:
    if len(group.claims) < 2:
        return []
    common = dict(title=group.title, note=group.note, off=group.off, ends=group.ends, in_play=group.in_play, category=group.category)
    out = []
    if group.complete and all(c.yes.top_with_fee is not None for c in group.claims):
        slots = [c.yes for c in group.claims]
        out.append(Basket(id=_set_id("every", slots), kind="every", slots=slots, **common))
    sellable = [c.no for c in group.claims if c.no.top_with_fee is not None]
    if len(sellable) >= 2:
        out.append(Basket(id=_set_id("against", sellable), kind="against", slots=sellable, frees_cash=group.frees_cash, **common))
    return out


def event_set(event: Event, twins: Dict[str, List[Leg]]) -> Optional[Exclusive]:
    """The set an exchange itself vouches for, with twins from the other one.

    `twins` maps a market to legs elsewhere that mean exactly the same.
    """
    if not event.at_most_one:
        return None
    claims = []
    for market in event.markets:
        if market.other and not event.exactly_one:
            continue  # what "Other" covers changes whenever an outcome is added
        claims.append(Claim(market.label, [Leg(market, "yes", event), *twins.get(market.key, [])]))
    return Exclusive(
        id=event.key,
        title=event.title,
        claims=claims,
        complete=event.exactly_one,
        note=notes_of(claims),
        ends=max((m.ends for m in event.markets if m.ends), default=None),
        frees_cash=event.frees_cash,
        in_play=False,
        category=event.category,
    )


def dedupe(baskets: Sequence[Basket]) -> List[Basket]:
    seen: Dict[str, Basket] = {}
    for basket in baskets:
        seen.setdefault(basket.id, basket)
    return list(seen.values())
