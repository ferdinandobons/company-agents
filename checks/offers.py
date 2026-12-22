"""Compare fixed offers with private filtering, offline.

Each customer needs four lights on Saturday. All four offers and all 96
customer profiles are fictional. No model or market data is involved.
"""
import json
from itertools import combinations, product
from typing import NamedTuple


class Offer(NamedTuple):
    euros: int
    ready_by_hour: int
    pickup_required: bool
    equivalent_model: bool
    split_delivery: bool


offers = {
    "A": Offer(180, 18, False, False, False),
    "B": Offer(125, 14, True,  False, False),
    "C": Offer(155, 14, False, True,  False),
    "D": Offer(135, 16, False, False, True),
}
all_offers = tuple(offers)
profiles = list(product((125, 135, 155, 180), (14, 16, 18), *([(False, True)] * 3)))


def matches(offer, profile):
    budget, deadline, can_pick_up, accepts_equivalent, accepts_split = profile
    return (offer.euros <= budget and offer.ready_by_hour <= deadline
            and (not offer.pickup_required or can_pick_up)
            and (not offer.equivalent_model or accepts_equivalent)
            and (not offer.split_delivery or accepts_split))


def filter_offers(menu, profile):
    return [key for key in menu if matches(offers[key], profile)]


def coverage(menu):
    return sum(bool(filter_offers(menu, profile)) for profile in profiles)


# The seller sees the entire grid when choosing a fixed menu of each size,
# but does not know which profile will arrive next.
best_menus = {}
for size in range(1, len(all_offers) + 1):
    scores = {"".join(menu): coverage(menu) for menu in combinations(all_offers, size)}
    maximum = max(scores.values())
    best_menus[size] = {
        "profiles_covered": maximum,
        "best_menus": [menu for menu, score in scores.items() if score == maximum],
        "all_menus": scores,
    }

# At least one profile depends on each offer alone.
unique = {key: sum(filter_offers(all_offers, p) == [key] for p in profiles) for key in all_offers}
assert len(profiles) == 96 and all(unique.values())

# With all constraints available, the seller may return the first match.
# The same profiles have a feasible offer when customers filter privately.
shared = 0
for profile in profiles:
    match = next((key for key in all_offers if matches(offers[key], profile)), None)
    shared += int(match is not None)
    assert bool(match) == bool(filter_offers(all_offers, profile))
assert shared == coverage(all_offers)

print(json.dumps({
    "offers": {key: offer._asdict() for key, offer in offers.items()},
    "synthetic_profiles": len(profiles),
    "feasible_with_shared_constraints": shared,
    "fixed_menus_with_private_filtering": best_menus,
    "only_feasible_offer": unique,
    "no_feasible_offer": len(profiles) - shared,
}, ensure_ascii=False, indent=2))
