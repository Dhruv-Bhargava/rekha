import asyncio
import hashlib
import json
import os
import secrets
import time
from collections import OrderedDict, deque
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, WebSocket
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, insert, select, update
from starlette.websockets import WebSocketDisconnect

from . import store as db
from .risk import TEMPORAL, assess, behaviour, communication, import_csv, qr, token, utc
from .scenarios import SCENARIOS, START

ROOT = Path(__file__).resolve().parents[2]
rate_buckets = OrderedDict()


def now():
    return datetime.now(timezone.utc)


def expire_sessions():
    with db.lock, db.engine.begin() as conn:
        conn.execute(delete(db.sessions).where(db.sessions.c.expires <= now().isoformat()))
        conn.execute(delete(db.invitations).where(db.invitations.c.expires <= now().isoformat()))


@asynccontextmanager
async def lifespan(_):
    async def maintenance():
        while True:
            await asyncio.to_thread(expire_sessions)
            await asyncio.sleep(300)

    task = asyncio.create_task(maintenance())
    yield
    task.cancel()


app = FastAPI(title="REKHA", version="2.0", lifespan=lifespan)


@app.middleware("http")
async def request_limits(request, call_next):
    request.state.request_id = uuid4().hex
    if request.url.path.startswith("/api/"):
        if request.method == "POST":
            identity = (request.client.host if request.client else "", request.url.path
                        if request.url.path.endswith(("/sessions", "/accept")) else
                        digest(request.headers.get("authorization", "")))
            clock = time.monotonic()
            bucket = rate_buckets.setdefault(identity, deque())
            rate_buckets.move_to_end(identity)
            if len(rate_buckets) > 4096:
                rate_buckets.popitem(last=False)
            while bucket and clock - bucket[0] >= 60:
                bucket.popleft()
            if len(bucket) >= 90:
                return error(request, 429, "Too many requests. Try again shortly.")
            bucket.append(clock)
        length = request.headers.get("content-length")
        if length is not None and (not length.isdecimal() or int(length) > 1_100_000):
            return error(request, 413, "Request exceeds the demo size limit")
        if request.headers.get("transfer-encoding"):
            return error(request, 411, "Supply a bounded request length")
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    return response


def error(request, status, message):
    return JSONResponse({"code": f"HTTP_{status}", "message": message,
                         "request_id": request.state.request_id}, status_code=status)


@app.exception_handler(HTTPException)
def http_error(request, exc):
    return error(request, exc.status_code, exc.detail)


@app.exception_handler(ValueError)
def value_error(request, exc):
    return error(request, 422, str(exc))


@app.exception_handler(RequestValidationError)
def validation_error(request, exc):
    fields = ", ".join(".".join(map(str, entry["loc"])) for entry in exc.errors())
    return error(request, 422, f"Invalid or missing fields: {fields}")


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def credential(conn, sid, role):
    secret = secrets.token_urlsafe(32)
    conn.execute(insert(db.members).values(digest=digest(secret), session_id=sid, role=role))
    return secret


def authenticate(conn, authorization, roles=()):
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "Session credential required")
    membership = conn.execute(select(db.members).where(
        db.members.c.digest == digest(authorization[7:]))).mappings().first()
    if not membership:
        raise HTTPException(401, "Session credential invalid or revoked")
    session = conn.execute(select(db.sessions).where(
        db.sessions.c.id == membership["session_id"])).mappings().first()
    if not session or utc(session["expires"]) <= now():
        raise HTTPException(401, "Session expired")
    if roles and membership["role"] not in roles:
        raise HTTPException(403, "Role cannot perform this action")
    return session["id"], membership["role"], session["data"]


def get(conn, table, sid, ident):
    return conn.scalar(select(table.c.data).where(table.c.session_id == sid, table.c.id == ident))


def records(conn, table, sid):
    return list(conn.scalars(select(table.c.data).where(table.c.session_id == sid)))


def put(conn, table, sid, ident, data):
    if get(conn, table, sid, ident) is None:
        conn.execute(insert(table).values(session_id=sid, id=ident, data=data))
    else:
        conn.execute(update(table).where(table.c.session_id == sid, table.c.id == ident).values(data=data))


def change(request, roles, payload, operation):
    with db.lock, db.engine.begin() as conn:
        sid, role, state = authenticate(conn, request.headers.get("authorization", ""), roles)
        key = request.headers.get("idempotency-key")
        if key and len(key) > 128:
            raise HTTPException(422, "Idempotency key too long")
        receipt = digest(f"{request.headers['authorization']}:{request.url.path}:{key}")
        fingerprint = digest(json.dumps(payload, sort_keys=True))
        previous = get(conn, db.receipts, sid, receipt) if key else None
        if previous:
            if previous["fingerprint"] != fingerprint:
                raise HTTPException(409, "Idempotency key already used with different input")
            return previous["result"]
        result = operation(conn, sid, role, state)
        conn.execute(update(db.sessions).where(db.sessions.c.id == sid).values(data=state))
        if key:
            put(conn, db.receipts, sid, receipt, {"fingerprint": fingerprint, "result": result})
        return result


def publish(conn, sid, state, kind, case_id, payload, audience=None):
    state["sequence"] += 1
    envelope = {"type": kind, "sequence": state["sequence"], "session_id": sid, "case_id": case_id,
                "timestamp": now().isoformat(), "payload": payload}
    conn.execute(insert(db.updates).values(session_id=sid, sequence=state["sequence"],
                                           audience=audience, data=envelope))


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class EventIn(Input):
    event_id: str = Field(min_length=1, max_length=80)
    occurred_at: str = Field(max_length=40)
    event_type: Literal["payment_intent", "fd_liquidation", "new_beneficiary", "limit_increase",
                        "safety_disabled", "multiple_small_transfers", "large_first_transfer",
                        "planned_payment"]
    amount_minor: Annotated[int, Field(strict=True, gt=0, le=999999999999)] | None = None
    currency: Literal["INR"] = "INR"
    recipient_id: str | None = Field(default=None, max_length=200)
    case_id: str | None = Field(default=None, max_length=40)


class CSVIn(Input):
    csv: str = Field(min_length=1, max_length=1_000_000)
    consent: Literal[True]
    preview: bool = False
    synthetic: bool = False
    mapping: dict[str, str] = Field(default_factory=dict, max_length=7)


class TextIn(Input):
    text: str = Field(min_length=1, max_length=8000)
    case_id: str | None = Field(default=None, max_length=40)


class QRIn(Input):
    payload: str = Field(min_length=1, max_length=4096)
    case_id: str | None = Field(default=None, max_length=40)


class InviteIn(Input):
    token: str = Field(min_length=20, max_length=100)
    consent: Literal[True]


class Removal(Input):
    remove_event_ids: list[str] = Field(min_length=1, max_length=30)


class Recommendation(Input):
    recommendation: Literal["proceed", "verify", "deny"]


class Decision(Input):
    decision: Literal["simulated_clear", "simulated_decline", "request_verification"]


class Acknowledgement(Input):
    status: Literal["delivered", "read"]


def initial(sequence=0):
    return {"sequence": sequence, "paired": False, "next": {}, "profile_version": None}


@app.post("/api/v1/sessions")
def create():
    sid = uuid4().hex
    with db.lock, db.engine.begin() as conn:
        conn.execute(insert(db.sessions).values(id=sid, data=initial(), expires=(
            now() + timedelta(hours=int(os.getenv("REKHA_TTL_HOURS", "24")))).isoformat()))
        return {"session_id": sid, "customer_token": credential(conn, sid, "customer"),
                "analyst_token": credential(conn, sid, "analyst")}


def case_for(conn, sid, ident):
    found = get(conn, db.cases, sid, ident)
    if not found:
        raise HTTPException(404, "Case not found")
    return found


def case_events(conn, sid, ident):
    return sorted((event for event in records(conn, db.events, sid) if event["case_id"] == ident),
                  key=lambda event: (event["occurred_at"], event["received_at"]))


def case_view(conn, sid, ident, role):
    case = case_for(conn, sid, ident)
    if role == "guardian":
        if case["guardian_status"] in {"unpaired", "not_needed", "revoked"}:
            raise HTTPException(404, "Case not shared with Guardian")
        return {key: case[key] for key in ("case_id", "band", "state", "guardian_status",
                                          "amount_minor", "recommendation", "provenance")} | {
            "reason": "A payment or recent banking activity needs independent verification."}
    timeline = case_events(conn, sid, ident)
    history = sorted((item for item in records(conn, db.snapshots, sid) if item["case_id"] == ident),
                     key=lambda item: item["recorded_at"])
    if role == "customer":
        details = {key: case[key] for key in ("case_id", "score", "band", "state", "guardian_status",
                    "amount_minor", "recommendation", "decision", "reasons", "recommended_action",
                    "provenance", "behaviour", "missing_signals", "scoring_ms")}
        details["timeline"] = [{key: event[key] for key in ("event_id", "event_type", "occurred_at",
                                "provenance", "amount_minor")} for event in timeline]
        details["progression"] = [{key: row[key] for key in ("score", "evaluated_at")} for row in history]
        return details
    return case | {"timeline": timeline, "progression": history}


def history(conn, sid, version):
    if not version:
        return []
    return list(conn.scalars(select(db.transactions.c.data).where(
        db.transactions.c.session_id == sid, db.transactions.c.id.startswith(version + ":"))))


def assessment_time(state, case_id):
    if case_id in state["next"]:
        return utc(state["next"][case_id]["clock"])
    return now()


def ingest(conn, sid, role, state, event, ident=None, at=None):
    previous = get(conn, db.events, sid, event["event_id"])
    if previous:
        immutable = ("event_type", "occurred_at", "amount_minor", "recipient_token", "metadata",
                     "provenance", "source")
        if any(previous.get(key) != event.get(key) for key in immutable) or (
            ident and ident != previous["case_id"]
        ):
            raise HTTPException(409, "Event ID already belongs to different input")
        return case_view(conn, sid, previous["case_id"], role)
    ident = ident or uuid4().hex
    current = get(conn, db.cases, sid, ident)
    if current and current["state"] in {"CUSTOMER_CANCELLED", "ANALYST_DECIDED", "CLOSED"}:
        raise HTTPException(409, "Case is closed to new evidence")
    if event["event_type"] == "planned_payment" and current:
        raise HTTPException(409, "Declare plans before submitting case evidence")
    at = at or assessment_time(state, ident)
    event |= {"session_id": sid, "user_id": sid, "case_id": ident, "received_at": now().isoformat()}
    put(conn, db.events, sid, event["event_id"], event)
    publish(conn, sid, state, "timeline.appended", ident, {"event_id": event["event_id"]}, "staff")
    return score_case(conn, sid, role, state, ident, at)


def score_case(conn, sid, role, state, ident, at):
    current = get(conn, db.cases, sid, ident) or {}
    timeline = case_events(conn, sid, ident)
    version = state.get("profile_version")
    prior = history(conn, sid, version)
    started = time.perf_counter()
    result = assess(timeline, at, prior)
    result["scoring_ms"] = round((time.perf_counter() - started) * 1000, 3)
    status = current.get("guardian_status", "not_needed")
    review = result["band"] in ("HIGH", "CRITICAL")
    send_alert = review and state["paired"] and status in ("not_needed", "unpaired", "revoked")
    if review and status in ("not_needed", "unpaired", "revoked"):
        status = "pending" if state["paired"] else "unpaired"
    payment_types = {"payment_intent", "large_first_transfer"}
    amount = next((item["amount_minor"] for item in reversed(timeline)
                   if item["event_type"] in payment_types and utc(item["occurred_at"]) <= at), None)
    phase = "REVIEW_PENDING" if review else "WARNING" if result["band"] == "WARNING" else "ASSESSED"
    if current.get("state") in {"REVIEW_PENDING", "GUARDIAN_RESPONDED"}:
        phase = current["state"]
    provenance = {item["provenance"] for item in timeline}
    case = result | {"case_id": ident, "state": phase, "guardian_status": status,
                     "amount_minor": amount, "recommendation": current.get("recommendation"),
                     "decision": None, "profile_version": version,
                     "provenance": next(iter(provenance)) if len(provenance) == 1 else "mixed"}
    put(conn, db.cases, sid, ident, case)
    put(conn, db.snapshots, sid, uuid4().hex, result | {"case_id": ident, "recorded_at": now().isoformat()})
    publish(conn, sid, state, "case.updated", ident, {}, "staff")
    if send_alert:
        publish(conn, sid, state, "guardian.alert", ident, case_view(conn, sid, ident, "guardian"), "guardian")
    return case_view(conn, sid, ident, role)


def make_event(kind, at, source, provenance, amount=None, recipient=None, metadata=None, ident=None):
    return {"event_id": ident or uuid4().hex, "event_type": kind, "occurred_at": at.isoformat(),
            "amount_minor": amount, "currency": "INR", "recipient_token": recipient,
            "metadata": metadata or {}, "source": source, "provenance": provenance}


@app.post("/api/v1/events")
def add_event(request: Request, body: EventIn):
    at = utc(body.occurred_at)
    if at > now():
        raise ValueError("Event cannot occur in the future")

    def op(conn, sid, role, state):
        if body.case_id:
            case_for(conn, sid, body.case_id)
        synthetic = body.event_type != "payment_intent"
        recipient = token(body.recipient_id, sid) if body.recipient_id else None
        event = make_event(body.event_type, at, "manual", "synthetic" if synthetic else "user_input",
                           body.amount_minor, recipient, ident=body.event_id)
        return ingest(conn, sid, role, state, event, body.case_id)

    return change(request, ("customer",), body.model_dump(), op)


@app.post("/api/v1/profiles/import")
def profile_import(request: Request, body: CSVIn):
    def op(conn, sid, _, state):
        rows = import_csv(body.csv, body.mapping, sid)
        info = behaviour(rows, now()) | {"provenance": "synthetic" if body.synthetic else "imported"}
        if not body.preview:
            version = uuid4().hex
            conn.execute(insert(db.transactions), [{"session_id": sid, "id": f"{version}:{index}",
                         "data": row} for index, row in enumerate(rows)])
            state["profile_version"] = version
            put(conn, db.profiles, sid, "current", info)
            publish(conn, sid, state, "profile.updated", None, {}, "staff")
        return info | {"preview": rows[:5], "total_rows": len(rows), "saved": not body.preview}
    return change(request, ("customer",), body.model_dump(), op)


@app.get("/api/v1/profiles/me")
def profile(request: Request):
    with db.engine.connect() as conn:
        sid, _, _ = authenticate(conn, request.headers.get("authorization", ""), ("customer", "analyst"))
        return get(conn, db.profiles, sid, "current") or {"count": 0, "model_ready": False}


@app.post("/api/v1/qr/analyse")
def analyse_qr(request: Request, body: QRIn):
    decoded = qr(body.payload.strip())
    if decoded["kind"] != "payment":
        with db.engine.connect() as conn:
            authenticate(conn, request.headers.get("authorization", ""), ("customer",))
        return decoded

    def op(conn, sid, role, state):
        if body.case_id:
            case_for(conn, sid, body.case_id)
        event = make_event("payment_intent", assessment_time(state, body.case_id), "lens", "user_input",
                           decoded["amount_minor"], token(decoded["fields"]["pa"], sid))
        case = ingest(conn, sid, role, state, event, body.case_id)
        return decoded | {"case": case}
    # Do not persist decoded strings in idempotency receipts.
    if request.headers.get("idempotency-key"):
        def safe_op(conn, sid, role, state):
            return op(conn, sid, role, state)["case"]
        case = change(request, ("customer",), body.model_dump(), safe_op)
        return decoded | {"case": case}
    return change(request, ("customer",), body.model_dump(), op)


@app.post("/api/v1/communications/analyse")
def analyse_text(request: Request, body: TextIn):
    if not body.text.strip():
        raise ValueError("Enter message text")
    evidence = communication(body.text)

    def op(conn, sid, role, state):
        if body.case_id:
            case_for(conn, sid, body.case_id)
        event = make_event("communication", assessment_time(state, body.case_id), "sense", "user_input",
                           metadata={"indicators": sorted({item["type"] for item in evidence}),
                                     "spans": [{k: item[k] for k in ("type", "start", "end")}
                                               for item in evidence]})
        return ingest(conn, sid, role, state, event, body.case_id)

    case = change(request, ("customer",), body.model_dump(), op)
    return {"case": case, "evidence": evidence, "method": "offline_rules", "confidence": "uncertain",
            "safe_actions": ["Contact the organisation using a number you already trust.",
                             "Pause the payment while you verify the request."]}


@app.get("/api/v1/snapshot")
def snapshot(request: Request):
    with db.engine.connect() as conn:
        sid, role, state = authenticate(conn, request.headers.get("authorization", ""))
        cases = records(conn, db.cases, sid)
        return {"role": role, "sequence": state["sequence"], "paired": state["paired"],
                "scenarios": state["next"] if role != "guardian" else {},
                "cases": [case_view(conn, sid, case["case_id"], role) for case in cases
                          if role != "guardian" or case["guardian_status"] not in
                          {"unpaired", "not_needed", "revoked"}]}


@app.get("/api/v1/cases/{ident}")
def case_read(request: Request, ident: str):
    with db.engine.connect() as conn:
        sid, role, _ = authenticate(conn, request.headers.get("authorization", ""))
        return case_view(conn, sid, ident, role)


@app.post("/api/v1/cases/{ident}/counterfactual")
def counterfactual(request: Request, ident: str, body: Removal):
    with db.engine.connect() as conn:
        sid, _, _ = authenticate(conn, request.headers.get("authorization", ""), ("analyst",))
        original = case_for(conn, sid, ident)
        timeline = case_events(conn, sid, ident)
        removed = set(body.remove_event_ids)
        if not removed <= {event["event_id"] for event in timeline}:
            raise HTTPException(422, "Select events from this case")
        hypothetical = assess([event for event in timeline if event["event_id"] not in removed],
                               utc(original["evaluated_at"]), history(conn, sid, original.get("profile_version")))
        return {"original_score": original["score"], "hypothetical": hypothetical,
                "label": "Model sensitivity", "removed": sorted(removed)}


@app.post("/api/v1/guardians/invite")
def invite(request: Request):
    # Invitation secrets are returned once and persisted only as digests.
    with db.lock, db.engine.begin() as conn:
        sid, _, state = authenticate(conn, request.headers.get("authorization", ""), ("customer",))
        if state["paired"]:
            raise HTTPException(409, "Revoke the current pairing first")
        conn.execute(delete(db.invitations).where(db.invitations.c.session_id == sid))
        secret = secrets.token_urlsafe(32)
        expiry = (now() + timedelta(minutes=5)).isoformat()
        conn.execute(insert(db.invitations).values(digest=digest(secret), session_id=sid, expires=expiry))
        return {"token": secret, "expires_at": expiry}


@app.post("/api/v1/guardians/accept")
def accept(body: InviteIn):
    with db.lock, db.engine.begin() as conn:
        key = digest(body.token)
        entry = conn.execute(select(db.invitations).where(db.invitations.c.digest == key)).mappings().first()
        if not entry or utc(entry["expires"]) <= now():
            raise HTTPException(410, "Invitation expired or was already used")
        sid = entry["session_id"]
        session = conn.execute(select(db.sessions).where(db.sessions.c.id == sid)).mappings().one()
        if utc(session["expires"]) <= now():
            raise HTTPException(410, "Session expired")
        state = session["data"]
        if state["paired"]:
            raise HTTPException(409, "Guardian already paired")
        conn.execute(delete(db.invitations).where(db.invitations.c.session_id == sid))
        state["paired"] = True
        guardian = credential(conn, sid, "guardian")
        publish(conn, sid, state, "guardian.paired", None, {})
        for case in records(conn, db.cases, sid):
            if case["state"] == "REVIEW_PENDING" and case["band"] in {"HIGH", "CRITICAL"}:
                ident = case["case_id"]
                case["guardian_status"] = "pending"
                put(conn, db.cases, sid, ident, case)
                publish(conn, sid, state, "guardian.alert", ident,
                        case_view(conn, sid, ident, "guardian"), "guardian")
        conn.execute(update(db.sessions).where(db.sessions.c.id == sid).values(data=state))
        return {"session_id": sid, "guardian_token": guardian}


@app.post("/api/v1/guardians/revoke")
def revoke(request: Request):
    def op(conn, sid, _, state):
        state["paired"] = False
        conn.execute(delete(db.members).where(db.members.c.session_id == sid, db.members.c.role == "guardian"))
        conn.execute(delete(db.invitations).where(db.invitations.c.session_id == sid))
        for case in records(conn, db.cases, sid):
            if case["guardian_status"] in {"pending", "delivered", "read", "responded"}:
                case["guardian_status"] = "revoked"
                put(conn, db.cases, sid, case["case_id"], case)
        publish(conn, sid, state, "guardian.revoked", None, {}, "staff")
        return {"paired": False}
    return change(request, ("customer", "guardian"), {}, op)


@app.post("/api/v1/cases/{ident}/acknowledge")
def acknowledge(request: Request, ident: str, body: Acknowledgement):
    def op(conn, sid, role, state):
        case_view(conn, sid, ident, role)
        case = case_for(conn, sid, ident)
        current = case["guardian_status"]
        ranking = {"pending": 0, "delivered": 1, "read": 2, "responded": 3}
        if ranking[body.status] > ranking[current]:
            case["guardian_status"] = body.status
            put(conn, db.cases, sid, ident, case)
            publish(conn, sid, state, "case.updated", ident, {}, "staff")
        return case_view(conn, sid, ident, role)
    return change(request, ("guardian",), body.model_dump(), op)


@app.post("/api/v1/cases/{ident}/recommendations")
def recommend(request: Request, ident: str, body: Recommendation):
    def op(conn, sid, role, state):
        case_view(conn, sid, ident, role)
        case = case_for(conn, sid, ident)
        previous = get(conn, db.recommendations, sid, ident)
        if previous:
            if previous["recommendation"] == body.recommendation:
                return case_view(conn, sid, ident, role)
            raise HTTPException(409, "A recommendation has already been recorded")
        if case["state"] != "REVIEW_PENDING":
            raise HTTPException(409, "No active review for this case")
        case.update(recommendation=body.recommendation, state="GUARDIAN_RESPONDED", guardian_status="responded")
        put(conn, db.cases, sid, ident, case)
        put(conn, db.recommendations, sid, ident, body.model_dump() | {"timestamp": now().isoformat()})
        publish(conn, sid, state, "guardian.response", ident, {"recommendation": body.recommendation})
        return case_view(conn, sid, ident, role)
    return change(request, ("guardian",), body.model_dump(), op)


def finish(request, ident, body, role):
    def op(conn, sid, _, state):
        case = case_for(conn, sid, ident)
        if case["state"] in ("CUSTOMER_CANCELLED", "ANALYST_DECIDED", "CLOSED"):
            raise HTTPException(409, "Case already resolved")
        if role == "analyst":
            if case["state"] not in ("REVIEW_PENDING", "GUARDIAN_RESPONDED"):
                raise HTTPException(409, "Case is not in review")
            put(conn, db.decisions, sid, ident, body | {"timestamp": now().isoformat()})
            case.update(decision=body["decision"], state="ANALYST_DECIDED")
        else:
            case["state"] = "CUSTOMER_CANCELLED"
        put(conn, db.cases, sid, ident, case)
        publish(conn, sid, state, "review.updated", ident, {}, "staff")
        if case["guardian_status"] in {"pending", "delivered", "read", "responded"}:
            publish(conn, sid, state, "review.updated", ident, {}, "guardian")
        return case_view(conn, sid, ident, role)
    return change(request, (role,), body, op)


@app.post("/api/v1/cases/{ident}/decision")
def decide(request: Request, ident: str, body: Decision):
    return finish(request, ident, body.model_dump(), "analyst")


@app.post("/api/v1/cases/{ident}/cancel")
def cancel(request: Request, ident: str):
    return finish(request, ident, {}, "customer")


@app.post("/api/v1/cases/{ident}/confirm")
def confirm(request: Request, ident: str):
    def op(conn, sid, role, state):
        case = case_for(conn, sid, ident)
        if case["state"] not in {"ASSESSED", "WARNING"} or case["recommended_action"] == "COMMUNICATION_ADVISORY":
            raise HTTPException(409, "This case cannot be confirmed while in review or after resolution")
        if not any(event["event_type"] in {"payment_intent", "large_first_transfer"}
                   for event in case_events(conn, sid, ident)):
            raise HTTPException(409, "No payment to confirm")
        case.update(state="CLOSED", decision="simulated_confirmation")
        put(conn, db.cases, sid, ident, case)
        publish(conn, sid, state, "review.updated", ident, {}, "staff")
        return case_view(conn, sid, ident, role)
    return change(request, ("customer",), {}, op)


@app.post("/api/v1/demo/scenarios/{scenario}/step")
def step(request: Request, scenario: str):
    if scenario not in SCENARIOS:
        raise HTTPException(404, "Unknown scenario")

    def op(conn, sid, role, state):
        ident = f"demo-{scenario}"
        track = state["next"].get(ident, {"index": 0})
        index = track["index"]
        if index >= len(SCENARIOS[scenario]):
            raise HTTPException(409, "Scenario complete")
        hour, kind, amount = SCENARIOS[scenario][index]
        at = START + timedelta(hours=hour)
        state["next"][ident] = {"index": index + 1, "total": len(SCENARIOS[scenario]),
                                "clock": at.isoformat()}
        event = make_event(kind, at, "jury_console", "synthetic", amount)
        return ingest(conn, sid, role, state, event, ident, at)
    return change(request, ("customer", "analyst"), {}, op)


@app.post("/api/v1/demo/scenarios/{scenario}/advance-clock")
def advance(request: Request, scenario: str):
    def op(conn, sid, role, state):
        ident = f"demo-{scenario}"
        case = case_for(conn, sid, ident)
        if case["state"] in {"ANALYST_DECIDED", "CUSTOMER_CANCELLED"}:
            raise HTTPException(409, "Case already resolved")
        track = state["next"][ident]
        if track["index"] < track["total"]:
            raise HTTPException(409, "Complete scenario before advancing past its events")
        at = utc(track["clock"]) + timedelta(hours=73)
        track["clock"] = at.isoformat()
        return score_case(conn, sid, role, state, ident, at)
    return change(request, ("analyst",), {}, op)


@app.post("/api/v1/demo/reset")
def reset(request: Request):
    def op(conn, sid, _, state):
        for table in (db.events, db.cases, db.snapshots, db.profiles, db.transactions,
                      db.recommendations, db.decisions, db.receipts, db.updates, db.invitations):
            conn.execute(delete(table).where(table.c.session_id == sid))
        conn.execute(delete(db.members).where(db.members.c.session_id == sid, db.members.c.role == "guardian"))
        sequence = state["sequence"]
        state.clear()
        state.update(initial(sequence))
        publish(conn, sid, state, "demo.reset", None, {}, "staff")
        return {"reset": True}
    return change(request, ("customer",), {}, op)


@app.get("/api/v1/evaluation/results")
def evaluation(request: Request):
    with db.engine.connect() as conn:
        authenticate(conn, request.headers.get("authorization", ""), ("customer", "analyst"))
    path = ROOT / "evaluation/results/results.json"
    if not path.exists():
        raise HTTPException(503, "Measured evaluation artifact is unavailable")
    return json.loads(path.read_text(encoding="utf-8"))


@app.websocket("/api/v1/ws")
async def live(socket: WebSocket):
    await socket.accept()
    try:
        handshake = await asyncio.wait_for(socket.receive_json(), 5)
        auth = "Bearer " + str(handshake["token"])
        sequence = max(0, int(handshake.get("sequence", 0)))
        # Poll the persisted stream so reconnect and delivery also work across server instances.
        while True:
            with db.engine.connect() as conn:
                sid, role, state = authenticate(conn, auth)
                sequence = min(sequence, state["sequence"])
                items = list(conn.execute(select(db.updates.c.sequence, db.updates.c.audience,
                    db.updates.c.data).where(db.updates.c.session_id == sid,
                    db.updates.c.sequence > sequence).order_by(db.updates.c.sequence).limit(100)))
            for item in items:
                sequence = item.sequence
                if item.audience in (None, role) or item.audience == "staff" and role != "guardian":
                    await socket.send_json(item.data)
            try:
                message = await asyncio.wait_for(socket.receive(), .2)
                if message["type"] == "websocket.disconnect":
                    return
            except TimeoutError:
                continue
    except WebSocketDisconnect:
        return
    except (HTTPException, TimeoutError, ValueError, KeyError, RuntimeError):
        await socket.close(code=1008)


if (ROOT / "frontend/dist").is_dir():
    app.mount("/", StaticFiles(directory=ROOT / "frontend/dist", html=True), name="frontend")

