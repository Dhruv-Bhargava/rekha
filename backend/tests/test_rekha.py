import os
from tempfile import TemporaryDirectory

from fastapi.testclient import TestClient

scratch = TemporaryDirectory()
os.environ["REKHA_DATABASE"] = "sqlite:///" + scratch.name.replace("\\", "/") + "/test.sqlite"

from backend.app.main import app
from backend.app.store import engine, invitations
from backend.app.risk import assess, behaviour, communication, qr
from backend.app.scenarios import START
from datetime import timedelta
import pytest
from sqlalchemy import update

client = TestClient(app)


@pytest.fixture(scope="session", autouse=True)
def release_database():
    yield
    engine.dispose()
    scratch.cleanup()


def credentials():
    result = client.post("/api/v1/sessions").json()
    return tuple({"Authorization": "Bearer " + result[role + "_token"]} for role in ("customer", "analyst"))


def post(path, headers, data=None):
    return client.post("/api/v1" + path, json=data if data is not None else {}, headers=headers)


def test_timeline_and_counterfactual():
    customer, analyst = credentials()
    for expected in (10, 25, 55, 85):
        case = post("/demo/scenarios/coercion/step", customer).json()
        assert case["score"] == expected
    result = client.get("/api/v1/cases/demo-coercion", headers=analyst).json()
    ids = {item["event_type"]: item["event_id"] for item in result["timeline"]}
    hypothetical = post("/cases/demo-coercion/counterfactual", analyst,
                        {"remove_event_ids": [ids["safety_disabled"]]}).json()
    assert hypothetical["original_score"] == 85
    assert hypothetical["hypothetical"]["score"] == 55
    assert post("/cases/demo-coercion/counterfactual", analyst,
                {"remove_event_ids": [ids["fd_liquidation"]]}).json()["hypothetical"]["score"] == 65
    assert post("/cases/demo-coercion/counterfactual", customer,
                {"remove_event_ids": [ids["fd_liquidation"]]}).status_code == 403
    assert client.get("/api/v1/cases/demo-coercion", headers=credentials()[1]).status_code == 404
    timeline = result["timeline"]
    at = START + timedelta(hours=25)
    assert assess(list(reversed(timeline)) + timeline, at)["score"] == 85
    assert assess(timeline, START + timedelta(hours=72))["score"] == 85
    assert assess(timeline, START + timedelta(hours=72, microseconds=1))["score"] == 65
    assert assess(timeline, at + timedelta(hours=73))["score"] == 0
    assert assess(timeline + [{**timeline[0], "event_type": "planned_payment"}], at)["score"] == 60


def test_qr_communication_and_no_future_leakage():
    assert qr("upi://pay?pa=test@bank")["amount_minor"] is None
    assert qr("https://example.test/path")["host"] == "example.test"
    with pytest.raises(ValueError):
        qr("upi://pay?pa=test@bank&am=25&am=100")
    with pytest.raises(ValueError):
        qr("upi://pay?pa=test@bank&am=0")
    message = "Police officer says stay on the call and transfer ₹8000 immediately to avoid arrest."
    assert all(message[row["start"]:row["end"]] == row["text"] for row in communication(message))
    customer, _ = credentials()
    first = post("/communications/analyse", customer, {"text": message}).json()
    assert first["case"]["recommended_action"] == "COMMUNICATION_ADVISORY"
    assert first["case"]["score"] == 0
    assert post("/communications/analyse", customer, {"text": "  "}).status_code == 422

    def profile(amount):
        content = "timestamp,amount,direction,recipient_id,channel\n"
        for index in range(52):
            date = (START - timedelta(hours=index+1)).isoformat()
            content += f"{date},{amount},debit,payee@bank,upi\n"
        content += "2099-01-01T00:00:00Z,99999,debit,payee@bank,upi\n"
        result = post("/profiles/import", customer, {"csv": content, "consent": True}).json()
        assert result["model_ready"] and result["count"] == 52
        case = post("/qr/analyse", customer, {"payload": "upi://pay?pa=payee@bank&am=7500"}).json()["case"]
        assert case["behaviour"]["count"] == 52
        assert "anomaly_score" in case["behaviour"]
        return case

    low, high = profile(250), profile(10000)
    assert low["behaviour"]["unusual_amount"]
    assert not high["behaviour"]["unusual_amount"]
    assert low["score"] > high["score"]


def test_guardian_socket_ack_recommendation_and_roles():
    customer, analyst = credentials()
    invitation = post("/guardians/invite", customer).json()
    accepted = post("/guardians/accept", {}, {"token": invitation["token"], "consent": True}).json()
    guardian = {"Authorization": "Bearer " + accepted["guardian_token"]}
    assert post("/guardians/accept", {}, {"token": invitation["token"], "consent": True}).status_code == 410
    with client.websocket_connect("/api/v1/ws") as socket:
        socket.send_json({"token": accepted["guardian_token"], "sequence": 0})
        assert socket.receive_json()["type"] == "guardian.paired"
        for _ in range(4):
            case = post("/demo/scenarios/coercion/step", customer).json()
        assert case["guardian_status"] == "pending"
        alert = socket.receive_json()
        assert alert["type"] == "guardian.alert"
        assert "score" not in alert["payload"] and "timeline" not in alert["payload"]
        path = "/cases/demo-coercion"
        assert post(path+"/acknowledge", guardian, {"status": "delivered"}).json()["guardian_status"] == "delivered"
        assert post(path+"/acknowledge", guardian, {"status": "read"}).json()["guardian_status"] == "read"
        assert post(path+"/recommendations", guardian, {"recommendation": "proceed"}).json()["state"] == "GUARDIAN_RESPONDED"
        assert post(path+"/decision", guardian, {"decision": "simulated_clear"}).status_code == 403
        assert post(path+"/confirm", customer).status_code == 409
        assert post(path+"/decision", analyst, {"decision": "simulated_decline"}).json()["state"] == "ANALYST_DECIDED"
    assert post("/guardians/revoke", customer).status_code == 200
    assert client.get("/api/v1/snapshot", headers=guardian).status_code == 401
    assert post("/demo/reset", customer).status_code == 200
    assert client.get("/api/v1/snapshot", headers=customer).json()["cases"] == []


def test_deduplication_and_idempotency():
    customer, _ = credentials()
    body = {"event_id": "duplicate", "event_type": "new_beneficiary",
            "occurred_at": "2025-01-01T00:00:00+00:00"}
    one = post("/events", customer, body).json()
    two = post("/events", customer, body).json()
    assert one["case_id"] == two["case_id"] and len(two["timeline"]) == 1
    assert post("/events", customer, body | {"amount_minor": 100}).status_code == 409
    assert post("/events", customer, body | {"amount_minor": 1.25}).status_code == 422
    keyed = customer | {"Idempotency-Key": "step-one"}
    first = post("/demo/scenarios/planned/step", keyed).json()
    assert post("/demo/scenarios/planned/step", keyed).json() == first


def test_expired_invitation_and_planned_scenario():
    customer, analyst = credentials()
    invite = post("/guardians/invite", customer).json()
    with engine.begin() as conn:
        conn.execute(update(invitations).values(expires="2020-01-01T00:00:00+00:00"))
    assert post("/guardians/accept", {}, {"token": invite["token"], "consent": True}).status_code == 410
    for _ in range(4):
        planned = post("/demo/scenarios/planned/step", customer).json()
    for _ in range(3):
        unplanned = post("/demo/scenarios/unplanned/step", customer).json()
    assert planned["score"] == 24 and unplanned["score"] == 60
    elapsed = post("/demo/scenarios/planned/advance-clock", analyst).json()
    assert elapsed["score"] == 0

