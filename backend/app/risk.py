"""Versioned, deterministic assessment independent of HTTP and persistence."""
import csv
import hashlib
import io
import os
import re
from collections import Counter
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from functools import lru_cache
from itertools import groupby
from urllib.parse import parse_qsl, urlsplit

import numpy as np
from sklearn.ensemble import IsolationForest

VERSION = "2.0-experimental"
TEMPORAL = dict(fd_liquidation=10, new_beneficiary=15, limit_increase=20,
                safety_disabled=20, multiple_small_transfers=15, large_first_transfer=25)
SECURITY = {"limit_increase", "safety_disabled"}
ACTIONS = (("CRITICAL", "SIMULATED_BANK_REVIEW"), ("HIGH", "VERIFY_AND_REQUEST_REVIEW"),
           ("WARNING", "INDEPENDENT_VERIFICATION"), ("NORMAL", "SIMULATED_PROCESSING"))
PATTERNS = {
    "authority": r"\b(?:police|officer|court|customs|government|rbi|cyber cell)\b",
    "threat": r"\b(?:arrest(?:ed)?|warrant|freeze your account|legal action|jail)\b",
    "urgency": r"\b(?:immediately|right now|within \d+ minutes|urgent|last chance)\b",
    "isolation": r"\b(?:do not tell|don't tell|keep (?:this|it) secret|stay on (?:the )?call|tell no one)\b",
    "payment_demand": r"\b(?:(?:send|pay|transfer|deposit|remit)\s+(?:us |me |the |a |now |immediately )?(?:money|funds|fee|rs\.?\s*\d+|inr\s*\d+|\d|₹)|make (?:a |the )?payment)\b",
    "deceptive_intent": r"\b(?:enter (?:your )?(?:upi )?pin to receive|pay to receive|scan to receive|refundable verification fee)\b",
}


def utc(value):
    when = datetime.fromisoformat(value)
    if when.utcoffset() is None:
        raise ValueError("Timestamp must include a UTC offset")
    return when.astimezone(timezone.utc)


def minor(value):
    if not re.fullmatch(r"\d{1,10}(?:\.\d{1,2})?", str(value)):
        raise ValueError("Use a positive amount with up to two decimal places")
    result = int(Decimal(str(value)) * 100)
    if result <= 0:
        raise ValueError("Amount must be positive")
    return result


def token(value, salt):
    return hashlib.sha256(f"{salt}\0{value.strip().casefold()}".encode()).hexdigest()


def communication(value):
    return [{"type": kind, "start": match.start(), "end": match.end(), "text": match.group()}
            for kind, pattern in PATTERNS.items()
            for match in re.finditer(pattern, value, re.IGNORECASE)]


def qr(payload):
    if re.search(r"[\x00-\x20\x7f]", payload) or re.search(r"%(?![0-9a-fA-F]{2})", payload):
        raise ValueError("Malformed QR payload")
    url = urlsplit(payload)
    if url.scheme in ("http", "https"):
        if not url.hostname or not url.netloc:
            raise ValueError("Invalid web address")
        _ = url.port
        return {"kind": "web", "host": url.hostname, "reputation": "unknown",
                "misleading_structure": bool(url.username or url.password)}
    if url.scheme != "upi":
        return {"kind": "non_payment"}
    if (url.netloc.lower() != "pay" or url.path not in ("", "/") or url.fragment):
        raise ValueError("Expected a UPI payment URI")
    pairs = parse_qsl(url.query, strict_parsing=True, keep_blank_values=True, max_num_fields=30,
                      errors="strict")
    fields = dict(pairs)
    if len(pairs) != len({key.casefold() for key, _ in pairs}):
        raise ValueError("Duplicate QR parameters")
    if not re.fullmatch(r"[\w.+-]+@[\w.-]+", fields.get("pa", ""), re.ASCII):
        raise ValueError("Invalid UPI destination")
    if fields.get("cu", "INR") != "INR":
        raise ValueError("Only INR payments are supported")
    return {"kind": "payment", "fields": {k: fields[k] for k in ("pa", "pn", "am", "cu", "tn", "tr")
                                          if k in fields},
            "amount_minor": minor(fields["am"]) if "am" in fields else None,
            "name_verified": False, "reputation": "unknown"}


def import_csv(content, mapping, salt):
    required = ("timestamp", "amount", "direction", "recipient_id", "channel")
    reader = csv.DictReader(io.StringIO(content.lstrip("\ufeff")))
    if not reader.fieldnames or len(reader.fieldnames) != len(set(reader.fieldnames)):
        raise ValueError("CSV must have unique column headers")
    if any(mapping.get(key, key) not in reader.fieldnames for key in required):
        raise ValueError("CSV headers must match the template or column mapping")
    rows = []
    for index, row in enumerate(reader, 2):
        try:
            if index > 5001 or None in row or None in row.values():
                raise ValueError("Invalid width or row limit exceeded")
            fields = {key: row[mapping.get(key, key)].strip() for key in required}
            if fields["direction"].lower() not in {"debit", "credit"}:
                raise ValueError("Direction must be debit or credit")
            if not fields["recipient_id"] or not fields["channel"]:
                raise ValueError("Recipient and channel are required")
            balance = row.get(mapping.get("balance", "balance"), "").strip()
            rows.append({"occurred_at": utc(fields["timestamp"]).isoformat(),
                         "amount_minor": minor(fields["amount"]),
                         "direction": fields["direction"].lower(),
                         "recipient_token": token(fields["recipient_id"], salt),
                         "balance_minor": minor(balance) if balance else None})
        except (ValueError, TypeError) as error:
            raise ValueError(f"CSV row {index}: {error}") from error
    if not rows:
        raise ValueError("CSV contains no transactions")
    return rows


def prior_debits(rows, at):
    return [row for row in rows if row["direction"] == "debit" and utc(row["occurred_at"]) < at]


def features(amount, when, familiarity, velocity):
    return (np.log1p(amount), when.hour, np.log1p(familiarity), np.log1p(velocity))


@lru_cache(maxsize=16)
def fit_model(training):
    return IsolationForest(n_estimators=48, random_state=42, contamination="auto",
                           n_jobs=1).fit(training)


def behaviour(rows, at, payment=None):
    rows = sorted(prior_debits(rows, at), key=lambda row: row["occurred_at"])
    minimum = int(os.getenv("REKHA_MIN_HISTORY", "50"))
    if not rows:
        return {"count": 0, "model_ready": False, "confidence": "unavailable"}
    amounts = np.array([row["amount_minor"] for row in rows])
    dates = [utc(row["occurred_at"]) for row in rows]
    median = float(np.median(amounts))
    mad = float(np.median(np.abs(amounts - median)))
    daily = Counter(when.date() for when in dates)
    recipients = Counter(row["recipient_token"] for row in rows)
    recent = sum(at - timedelta(days=1) <= date for date in dates)
    ready = len(rows) >= minimum
    profile = {"count": len(rows), "median_minor": median, "mad_minor": mad,
               "p95_minor": float(np.percentile(amounts, 95)),
               "daily_frequency": round(len(rows) / max(1, (at.date() - dates[0].date()).days), 2),
               "hours": [sum(when.hour == hour for when in dates) for hour in range(24)],
               "recipient_count": len(recipients), "recent_velocity": recent, "model_ready": ready,
               "confidence": "model_assisted" if ready else "low", "version": "dna-1",
               "feature_schema": ["log_amount", "utc_hour", "log_recipient_count", "log_velocity"]}
    if payment:
        recipient = payment.get("recipient_token")
        amount = payment.get("amount_minor")
        familiar = recipients[recipient] if recipient else None
        profile.update(familiarity=familiar, unusual_amount=(amount is not None and amount >
                       max(profile["p95_minor"], median + 6 * max(mad, median * .10))),
                       unusual_frequency=recent > max(2, float(np.percentile(list(daily.values()), 95))),
                       balance_share=(amount / rows[-1]["balance_minor"]
                                      if amount and rows[-1]["balance_minor"] else None))
        if ready and amount:
            training = []
            seen = Counter()
            left = 0
            previous_count = 0
            for when, group in groupby(zip(dates, rows), key=lambda pair: pair[0]):
                while dates[left] < when - timedelta(days=1):
                    left += 1
                batch = [row for _, row in group]
                training.extend(features(row["amount_minor"], when, seen[row["recipient_token"]],
                                         previous_count - left) for row in batch)
                seen.update(row["recipient_token"] for row in batch)
                previous_count += len(batch)
            model = fit_model(tuple(training))
            profile["anomaly_score"] = float(-model.decision_function(
                [features(amount, at, familiar or 0, recent)])[0])
            if profile["anomaly_score"] > 0:
                profile["unusual_amount"] |= amount > max(
                    profile["p95_minor"], median + 4 * max(mad, median * .10))
    return profile


def assess(events, at, rows=()):
    active = sorted((event for event in events if at - timedelta(hours=72) <=
                     utc(event["occurred_at"]) <= at), key=lambda event: event["occurred_at"])
    unique = {event["event_type"]: event for event in active if event["event_type"] in TEMPORAL}
    factors = [{"type": key, "points": TEMPORAL[key], "evidence_id": event["event_id"], "layer": 2}
               for key, event in unique.items()]
    cumulative_bonus = 20 if len(unique) >= 4 else 10 if len(unique) == 3 else 0
    raw = sum(factor["points"] for factor in factors) + cumulative_bonus
    planned = any(event["event_type"] == "planned_payment" for event in active)
    floor = 60 if SECURITY <= unique.keys() else 0
    layer2 = min(100, max(floor, int(raw * .4) if planned else raw))
    payment = next((event for event in reversed(active) if event["event_type"] == "payment_intent"), None)
    dna = behaviour(rows, utc(payment["occurred_at"]) if payment else at, payment)
    payment_points = {}
    if payment:
        metadata = payment.get("metadata", {})
        if metadata.get("deceptive_collect"):
            payment_points["deceptive_collect"] = 25
        if metadata.get("confirmed_beneficiary"):
            payment_points["confirmed_beneficiary"] = 25
        elif payment.get("recipient_token") and not dna.get("familiarity"):
            payment_points["unknown_beneficiary"] = 5
        if metadata.get("confirmed_qr"):
            payment_points["confirmed_qr"] = 20
        if dna.get("unusual_amount"):
            payment_points["unusual_amount"] = 15
        if dna.get("unusual_frequency"):
            payment_points["suspicious_frequency"] = 15
    group = sum(payment_points.get(key, 0) for key in
                ("confirmed_beneficiary", "unknown_beneficiary", "confirmed_qr"))
    cap_reduction = max(0, group - 35)
    layer1 = min(100, sum(payment_points.values()) - cap_reduction)
    if payment:
        factors.extend({"type": key, "points": points, "evidence_id": payment["event_id"], "layer": 1}
                       for key, points in payment_points.items())
    fusion_bonus = 10 if min(layer1, layer2) >= 30 else 0
    base = min(100, max(layer1, layer2) + fusion_bonus)
    comms = [event for event in active if event["event_type"] == "communication"]
    context = []
    for event in comms:
        kinds = set(event["metadata"]["indicators"])
        if (len(kinds - {"payment_demand"}) >= 2 and "payment_demand" in kinds and
                kinds & {"threat", "isolation", "deceptive_intent"}):
            context.append(event["event_id"])
    boost = 10 if base >= 30 and context else 0
    if boost:
        factors.append({"type": "communication_context", "points": boost,
                        "evidence_id": context[-1], "layer": "context"})
    score = min(100, base + boost)
    band, action = next(pair for threshold, pair in zip((80, 60, 30, 0), ACTIONS) if score >= threshold)
    advisory = bool(comms and not (payment or unique))
    reasons = []
    if layer2:
        reasons.append("Several recent banking events may warrant independent verification."
                       if len(unique) > 1 else "A recent banking event was included in this assessment.")
    if layer1:
        reasons.append("Review the destination and whether this amount or activity fits your usual payments.")
    if boost or advisory:
        reasons.append("Check the message independently before acting on payment instructions.")
    return {"engine_version": VERSION, "evaluated_at": at.isoformat(), "layer1": layer1,
            "layer2": layer2, "baseline": base, "context_boost": boost, "score": score,
            "band": band, "reasons": reasons,
            "recommended_action": "COMMUNICATION_ADVISORY" if advisory else action,
            "factors": factors, "temporal_bonus": cumulative_bonus, "fusion_bonus": fusion_bonus,
            "security_floor": floor, "planned_discount": planned, "beneficiary_cap_reduction": cap_reduction,
            "behaviour": dna, "missing_signals": ["live_bank_integration"] +
            ([] if dna["count"] else ["prior_history"]) +
            ([] if payment else ["payment_intent"]) + ([] if comms else ["communication"])}

