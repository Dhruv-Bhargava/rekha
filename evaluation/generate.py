"""Generate seeded scenario labels separately from risk scoring."""
from datetime import datetime, timedelta, timezone
from random import Random

KINDS = ("ordinary", "wedding", "property", "emergency", "recipient_report",
         "coercion", "incomplete_coercion", "benign_security")
LABELS = {"recipient_report", "coercion", "incomplete_coercion"}


def generate(seed=42, count=400):
    rng = Random(seed)
    origin = datetime(2025, 1, 1, tzinfo=timezone.utc)
    for index in range(count):
        kind = KINDS[index % len(KINDS)]
        at = origin + timedelta(days=index)
        visitor = f"user-{index:04d}"
        def event(name, hours=0, amount=None, recipient=None, **details):
            return {"event_id": f"{visitor}-{name}", "occurred_at": (at + timedelta(hours=hours)).isoformat(),
                    "event_type": name, "amount_minor": amount, "recipient_token": recipient,
                    "metadata": details, "provenance": "synthetic"}

        profile_scale = rng.choice([12000, 85000, 250000, 900000])
        history = [
            {"occurred_at": (at - timedelta(hours=12 + step * 19)).isoformat(),
             "direction": "debit", "recipient_token": rng.choice(["grocer", "merchant", "utility"]),
             "amount_minor": int(profile_scale * rng.uniform(.25, 2)), "balance_minor": None}
            for step in range(rng.randint(12, 39))
        ]
        events = []
        amount = int(profile_scale * rng.uniform(.2, 2.3))
        recipient = rng.choice(["merchant", "grocer", "unknown"])
        if kind in {"wedding", "property", "emergency", "coercion", "incomplete_coercion"}:
            amount *= rng.randint(3, 35)
        if kind in {"wedding", "property"} and rng.random() < .8:
            events.append(event("planned_payment", -45))
        if kind in {"coercion", "wedding", "property", "emergency", "benign_security"} and rng.random() < .8:
            events.append(event("fd_liquidation", -30))
        if kind in {"coercion", "incomplete_coercion", "property", "benign_security"} and rng.random() < .75:
            events.append(event("new_beneficiary", -25))
        if kind in {"coercion", "incomplete_coercion", "benign_security"} and rng.random() < .75:
            events.append(event("limit_increase", -12))
        if kind in {"coercion", "benign_security"} and rng.random() < .65:
            events.append(event("safety_disabled", -7))
        if kind in {"coercion", "incomplete_coercion", "recipient_report", "emergency"} and rng.random() < .65:
            indicators = ["authority", "urgency", "payment_demand"]
            if kind != "emergency" and rng.random() < .8:
                indicators.append("threat")
            events.append(event("communication", -4, indicators=indicators))
        if kind in {"coercion", "property", "wedding", "emergency"} and rng.random() < .55:
            events.append(event("large_first_transfer", 0, amount))
        events.append(event("payment_intent", 0, amount, recipient,
                            confirmed_beneficiary=kind == "recipient_report" and rng.random() < .8,
                            confirmed_qr=kind == "recipient_report" and rng.random() < .45))
        yield {"user": visitor, "at": at, "kind": kind, "label": kind in LABELS,
               "history": history, "events": events, "split": "test" if index >= count * .7 else "validation"}

