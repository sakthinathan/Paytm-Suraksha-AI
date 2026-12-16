import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
from test_database import create_test_engine, reset_postgres_data

from app.core import auth
from app.core.config import Settings
from app.core.database import get_db
from app.main import app
from app.models import AuditLog, EventRuleVersion, PaymentEvent

SECRET = "task-003-event-test-secret-key-long-enough-32chars"
ISSUER = "https://event-test.supabase.co/auth/v1"


@pytest.fixture
def events_api(tmp_path, monkeypatch):
    from app import main

    main.rate_limiter.reset()
    engine = create_test_engine(
        tmp_path, "events.db", connect_args={"check_same_thread": False, "timeout": 15}
    )
    test_session = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    seed_session = test_session()
    seed_session.add(
        EventRuleVersion(
            rule_version="demo-v1",
            configuration={
                "minimum_amount": "5000.00",
                "rolling_window_seconds": 86400,
                "daily_opportunity_limit": 2,
                "minimum_interval_seconds": 1800,
                "supported_event_types": ["supplier_payment"],
                "supported_categories": ["inventory_restock", "inventory_purchase"],
            },
            active=True,
        )
    )
    seed_session.commit()
    seed_session.close()

    def override_get_db():
        db = test_session()
        try:
            yield db
        finally:
            db.close()

    monkeypatch.setattr(
        auth,
        "get_settings",
        lambda: Settings(
            app_env="test",
            supabase_url=ISSUER.removesuffix("/auth/v1"),
            supabase_jwt_secret=SECRET,
        ),
    )
    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, test_session
    app.dependency_overrides.clear()
    main.rate_limiter.reset()
    reset_postgres_data(engine)
    engine.dispose()


def token_headers(user_id: uuid.UUID) -> dict[str, str]:
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(user_id),
            "aud": "authenticated",
            "iss": ISSUER,
            "iat": now - timedelta(minutes=1),
            "exp": now + timedelta(minutes=20),
        },
        SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def profile(client: TestClient, user_id: uuid.UUID, phone_suffix: str = "00") -> dict:
    response = client.post(
        "/api/v1/auth/profile",
        headers=token_headers(user_id),
        json={
            "owner_name": "Asha Rao",
            "business_name": "Asha Stores",
            "business_type": "retail",
            "phone": f"98765432{phone_suffix}",
            "email": "asha@example.com",
            "preferred_language": "en",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def give_consent(client: TestClient, user_id: uuid.UUID, consent_type: str) -> None:
    response = client.post(
        "/api/v1/consents",
        headers=token_headers(user_id),
        json={"consent_type": consent_type, "consent_text_version": "v1"},
    )
    assert response.status_code == 201, response.text


def grant_event_consents(client: TestClient, user_id: uuid.UUID) -> None:
    give_consent(client, user_id, "payment_event_processing")
    give_consent(client, user_id, "restocking_detection")


def event_payload(
    *,
    event_type: str = "supplier_payment",
    amount: str = "15000.00",
    category: str | None = "inventory_restock",
    reference: str | None = None,
    event_time: str | None = None,
) -> dict:
    return {
        "event_type": event_type,
        "amount": amount,
        "currency": "INR",
        "category": category,
        "merchant_reference": reference or f"INV-{uuid.uuid4().hex[:10]}",
        "event_time": event_time or datetime.now(UTC).isoformat(),
        "description": "Simulated supplier inventory payment",
    }


def simulate(
    client: TestClient,
    user_id: uuid.UUID,
    payload: dict | None = None,
    idempotency_key: str | None = None,
):
    return client.post(
        "/api/v1/events/simulate",
        headers={**token_headers(user_id), "Idempotency-Key": idempotency_key or str(uuid.uuid4())},
        json=payload or event_payload(),
    )


def evaluate(client: TestClient, user_id: uuid.UUID, event_id: str):
    return client.post(f"/api/v1/events/{event_id}/evaluate", headers=token_headers(user_id))


def test_authentication_ownership_and_cross_merchant_reads(events_api) -> None:
    client, _ = events_api
    user_id, other_id = uuid.uuid4(), uuid.uuid4()
    profile(client, user_id, "01")
    profile(client, other_id, "02")
    grant_event_consents(client, user_id)
    created = simulate(client, user_id)
    assert created.status_code == 201
    event_id = created.json()["event_id"]

    assert (
        client.post(
            "/api/v1/events/simulate",
            headers={"Idempotency-Key": str(uuid.uuid4())},
            json=event_payload(),
        ).status_code
        == 401
    )
    assert (
        client.get(f"/api/v1/events/{event_id}", headers=token_headers(other_id)).status_code == 404
    )
    assert evaluate(client, other_id, event_id).status_code == 404
    assert client.get("/api/v1/events", headers=token_headers(other_id)).json() == []


def test_consent_gate_and_reconsent_after_revocation(events_api) -> None:
    client, test_session = events_api
    user_id = uuid.uuid4()
    profile(client, user_id, "03")
    no_consents = simulate(client, user_id)
    assert no_consents.status_code == 403
    detail = no_consents.json()["detail"]
    assert detail["decision"] == "CONSENT_REQUIRED"
    assert len(detail["required_consents"]) == 2
    assert client.get("/api/v1/events", headers=token_headers(user_id)).json() == []

    give_consent(client, user_id, "payment_event_processing")
    payment_only = simulate(client, user_id)
    assert payment_only.status_code == 403
    assert payment_only.json()["detail"]["required_consents"] == ["restocking_detection"]

    give_consent(client, user_id, "restocking_detection")
    first_event = simulate(client, user_id)
    second_event = simulate(client, user_id)
    assert first_event.status_code == second_event.status_code == 201
    assert (
        evaluate(client, user_id, first_event.json()["event_id"]).json()["decision"]
        == "POTENTIAL_RESTOCKING"
    )

    restock_record = client.get("/api/v1/consents/me", headers=token_headers(user_id)).json()
    restock_record = next(
        x["current_record"] for x in restock_record if x["consent_type"] == "restocking_detection"
    )
    revoked = client.post(
        f"/api/v1/consents/{restock_record['id']}/revoke", headers=token_headers(user_id)
    )
    assert revoked.status_code == 200
    blocked = evaluate(client, user_id, second_event.json()["event_id"])
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["decision"] == "CONSENT_REQUIRED"
    assert client.get("/api/v1/risk-events", headers=token_headers(user_id)).json().__len__() == 1

    give_consent(client, user_id, "restocking_detection")
    reprocessed = evaluate(client, user_id, second_event.json()["event_id"])
    assert reprocessed.status_code == 200
    assert reprocessed.json()["decision"] in {"POTENTIAL_RESTOCKING", "SUPPRESSED"}

    db = test_session()
    actions = db.scalars(
        select(AuditLog.action).where(
            AuditLog.merchant_id == uuid.UUID(profile_id(client, user_id))
        )
    ).all()
    assert "event.processing_blocked" in actions
    assert "event.simulated" in actions
    assert "event.evaluated" in actions
    db.close()


def profile_id(client: TestClient, user_id: uuid.UUID) -> str:
    return client.get("/api/v1/merchants/me", headers=token_headers(user_id)).json()["id"]


def test_event_validation_and_deterministic_decisions(events_api) -> None:
    client, _ = events_api
    user_id = uuid.uuid4()
    profile(client, user_id, "04")
    grant_event_consents(client, user_id)
    headers = {**token_headers(user_id), "Idempotency-Key": str(uuid.uuid4())}
    for amount in ("0", "-1.00"):
        assert (
            client.post(
                "/api/v1/events/simulate", headers=headers, json=event_payload(amount=amount)
            ).status_code
            == 422
        )
    assert simulate(client, user_id, event_payload(event_type="wire_transfer")).status_code == 422
    assert simulate(client, user_id, event_payload(event_time="not-a-date")).status_code == 422
    assert (
        simulate(client, user_id, {**event_payload(), "merchant_id": str(uuid.uuid4())}).status_code
        == 422
    )

    cases = [
        (event_payload(amount="15000.00"), "POTENTIAL_RESTOCKING"),
        (event_payload(amount="2000.00"), "NOT_ELIGIBLE"),
        (event_payload(event_type="customer_payment", amount="15000.00"), "NOT_ELIGIBLE"),
        (event_payload(event_type="refund", amount="15000.00"), "NOT_ELIGIBLE"),
        (event_payload(category="other", amount="15000.00"), "NOT_ELIGIBLE"),
    ]
    for payload, expected in cases:
        created = simulate(client, user_id, payload)
        assert created.status_code == 201, created.text
        result = evaluate(client, user_id, created.json()["event_id"])
        assert result.status_code == 200, result.text
        assert result.json()["decision"] == expected
        assert result.json()["reason_codes"]


def test_idempotent_event_creation_and_evaluation(events_api) -> None:
    client, test_session = events_api
    user_id = uuid.uuid4()
    profile(client, user_id, "05")
    grant_event_consents(client, user_id)
    key = str(uuid.uuid4())
    payload = event_payload(reference="INVOICE-IDEMPOTENT-01")
    first = simulate(client, user_id, payload, key)
    retry = simulate(client, user_id, payload, key)
    assert first.status_code == 201
    assert retry.status_code == 200
    assert retry.json()["event_id"] == first.json()["event_id"]
    conflict = simulate(
        client, user_id, event_payload(amount="15001", reference="INVOICE-IDEMPOTENT-01"), key
    )
    assert conflict.status_code == 409

    first_eval = evaluate(client, user_id, first.json()["event_id"])
    second_eval = evaluate(client, user_id, first.json()["event_id"])
    assert first_eval.json()["risk_event_id"] == second_eval.json()["risk_event_id"]
    db = test_session()
    assert (
        db.scalar(
            select(func_count_events()).where(
                PaymentEvent.merchant_id == uuid.UUID(profile_id(client, user_id))
            )
        )
        == 1
    )
    db.close()


def test_concurrent_idempotency_key_creates_one_payment_event(events_api) -> None:
    client, _ = events_api
    user_id = uuid.uuid4()
    profile(client, user_id, "77")
    grant_event_consents(client, user_id)
    payload = event_payload(reference="PG-CONCURRENT-IDEMPOTENCY")

    def create_event():
        return simulate(client, user_id, payload, "concurrent-payment-key-007")

    with ThreadPoolExecutor(max_workers=4) as executor:
        responses = list(executor.map(lambda _: create_event(), range(4)))

    assert all(response.status_code in {200, 201} for response in responses)
    assert len({response.json()["event_id"] for response in responses}) == 1


def func_count_events():
    from sqlalchemy import func

    return func.count(PaymentEvent.id)


def test_duplicate_reference_is_suppressed(events_api) -> None:
    client, _ = events_api
    user_id = uuid.uuid4()
    profile(client, user_id, "06")
    grant_event_consents(client, user_id)
    first = simulate(client, user_id, event_payload(reference="SUPPLIER-INVOICE-DUP-01"))
    first_result = evaluate(client, user_id, first.json()["event_id"])
    assert first_result.json()["decision"] == "POTENTIAL_RESTOCKING"
    duplicate = simulate(
        client,
        user_id,
        event_payload(
            reference="supplier-invoice-dup-01",
            event_time=(datetime.now(UTC) + timedelta(minutes=1)).isoformat(),
        ),
    )
    result = evaluate(client, user_id, duplicate.json()["event_id"])
    assert result.json()["decision"] == "SUPPRESSED"
    assert result.json()["reason_codes"] == ["DUPLICATE_PAYMENT_EVENT"]


def set_rule_configuration(test_session, **updates) -> str:
    db = test_session()
    rule = db.scalar(select(EventRuleVersion).where(EventRuleVersion.active.is_(True)))
    configuration = dict(rule.configuration)
    configuration.update(updates)
    rule.configuration = configuration
    db.commit()
    version = rule.rule_version
    db.close()
    return version


def test_daily_limit_interval_and_independent_merchant_limits(events_api) -> None:
    client, test_session = events_api
    merchant_a, merchant_b = uuid.uuid4(), uuid.uuid4()
    profile(client, merchant_a, "07")
    profile(client, merchant_b, "08")
    grant_event_consents(client, merchant_a)
    grant_event_consents(client, merchant_b)

    first = simulate(client, merchant_a, event_payload(reference="LIMIT-A-1"))
    second = simulate(client, merchant_a, event_payload(reference="LIMIT-A-2"))
    assert (
        evaluate(client, merchant_a, first.json()["event_id"]).json()["decision"]
        == "POTENTIAL_RESTOCKING"
    )
    interval_limited = evaluate(client, merchant_a, second.json()["event_id"])
    assert interval_limited.json()["decision"] == "SUPPRESSED"
    assert interval_limited.json()["reason_codes"] == ["MINIMUM_OPPORTUNITY_INTERVAL"]

    set_rule_configuration(test_session, minimum_interval_seconds=0, daily_opportunity_limit=1)
    third = simulate(client, merchant_a, event_payload(reference="LIMIT-A-3"))
    limited = evaluate(client, merchant_a, third.json()["event_id"])
    assert limited.json()["decision"] == "SUPPRESSED"
    assert limited.json()["reason_codes"] == ["ROLLING_24H_OPPORTUNITY_LIMIT"]

    other_merchant_event = simulate(client, merchant_b, event_payload(reference="LIMIT-B-1"))
    other_result = evaluate(client, merchant_b, other_merchant_event.json()["event_id"])
    assert other_result.json()["decision"] == "POTENTIAL_RESTOCKING"


def test_rule_version_and_configuration_are_snapshotted(events_api) -> None:
    client, test_session = events_api
    user_id = uuid.uuid4()
    profile(client, user_id, "09")
    grant_event_consents(client, user_id)
    old_event = simulate(client, user_id, event_payload(reference="RULE-VERSION-OLD"))
    old_result = evaluate(client, user_id, old_event.json()["event_id"]).json()
    assert old_result["rule_version"] == "demo-v1"
    assert old_result["rule_configuration"]["minimum_amount"] == "5000.00"

    db = test_session()
    old_rule = db.scalar(select(EventRuleVersion).where(EventRuleVersion.active.is_(True)))
    new_config = {**old_rule.configuration, "minimum_amount": "20000.00"}
    old_rule.active = False
    new_rule = EventRuleVersion(rule_version="demo-v2", configuration=new_config, active=True)
    db.add(new_rule)
    db.commit()
    db.close()

    new_event = simulate(client, user_id, event_payload(reference="RULE-VERSION-NEW"))
    new_result = evaluate(client, user_id, new_event.json()["event_id"]).json()
    assert new_result["rule_version"] == "demo-v2"
    assert new_result["decision"] == "NOT_ELIGIBLE"
    historical = client.get(
        f"/api/v1/risk-events/{old_result['risk_event_id']}", headers=token_headers(user_id)
    ).json()
    assert historical["rule_version"] == "demo-v1"
    assert historical["rule_configuration"]["minimum_amount"] == "5000.00"


def test_concurrent_events_do_not_bypass_opportunity_limit(events_api) -> None:
    client, test_session = events_api
    user_id = uuid.uuid4()
    profile(client, user_id, "10")
    grant_event_consents(client, user_id)
    set_rule_configuration(test_session, minimum_interval_seconds=0, daily_opportunity_limit=1)
    first = simulate(client, user_id, event_payload(reference="CONCURRENT-1"))
    second = simulate(client, user_id, event_payload(reference="CONCURRENT-2"))
    event_ids = [first.json()["event_id"], second.json()["event_id"]]
    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(
            executor.map(lambda event_id: evaluate(client, user_id, event_id), event_ids)
        )
    decisions = sorted(result.json()["decision"] for result in results)
    assert decisions == ["POTENTIAL_RESTOCKING", "SUPPRESSED"]


def test_event_summary_and_audit_records(events_api) -> None:
    client, _ = events_api
    user_id = uuid.uuid4()
    profile(client, user_id, "11")
    grant_event_consents(client, user_id)
    created = simulate(client, user_id)
    evaluate(client, user_id, created.json()["event_id"])
    summary = client.get("/api/v1/events/summary", headers=token_headers(user_id))
    assert summary.status_code == 200
    assert summary.json()["total_events"] == 1
    assert summary.json()["potential_opportunities"] == 1
    risk_list = client.get("/api/v1/risk-events", headers=token_headers(user_id))
    assert risk_list.status_code == 200
    assert len(risk_list.json()) == 1
    detail = client.get(
        f"/api/v1/events/{created.json()['event_id']}", headers=token_headers(user_id)
    )
    assert detail.status_code == 200
    assert detail.json()["latest_evaluation"]["decision"] == "POTENTIAL_RESTOCKING"
