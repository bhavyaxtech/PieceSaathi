from dataclasses import dataclass
from decimal import Decimal
from typing import Literal

Role = Literal["worker", "contractor", "register"]
MAX_RUPEES = 99_999


@dataclass(frozen=True)
class Change:
    kind: str
    role: Role
    data: dict
    replaces: str | None = None


def current_events(events: list[dict]) -> dict[str, dict]:
    replaced = {event["replaces"] for event in events if event["replaces"]}
    return {event["id"]: event for event in events if event["id"] not in replaced}


def count_check(assigned, handover, assessment):
    if assessment.get("accepted") is None:
        return None
    recorded = handover if handover is not None else assigned
    reported = sum(assessment.get(key) or 0 for key in ("accepted", "pending", "disputed"))
    if recorded is None or reported <= recorded:
        return None
    return {"basis": "handover" if handover is not None else "assignment", "recorded": recorded, "reported": reported}


def reconcile(events: list[dict]) -> dict:
    active = current_events(events)
    by_kind = {event["kind"]: event for event in active.values()}

    def data(kind):
        return by_kind.get(kind, {}).get("data", {})

    terms = data("job")
    rate = terms.get("rate_paise")
    handover = data("handover").get("delivered")
    completed_count = data("handover").get("completed", handover)
    accepted = data("assessment").get("accepted")
    pending = data("assessment").get("pending")
    disputed = data("assessment").get("disputed")
    deduction = data("deduction").get("deduction_paise")
    review = data("review")
    deduction_id = by_kind.get("deduction", {}).get("id")
    received = sum(event["data"]["payment_paise"] for event in active.values() if event["kind"] == "payment")
    has_payment = "payment" in by_kind
    missing = [key for key, value in (("handover", handover), ("accepted", accepted)) if value is None]
    remainder = None
    check = count_check(terms.get("quantity"), handover, data("assessment"))
    if handover is not None and accepted is not None:
        remainder = handover - accepted - (pending or 0) - (disputed or 0)
        if remainder > 0:
            missing.append("unclassified")

    def value(quantity):
        return int(Decimal(quantity) * Decimal(rate)) if rate is not None and quantity is not None else None

    gross = value(accepted)
    net = gross - deduction if gross is not None and deduction is not None else None
    status = review.get("status", "open") if deduction_id and review.get("deduction_id") == deduction_id else "open"
    if status == "open" and deduction_id:
        status = data("deduction").get("deduction_decision", "open")
    agreed = deduction if status == "agreed" and deduction is not None else 0
    payable = Decimal(gross) - Decimal(agreed) if gross is not None else None
    difference = payable - Decimal(received) if payable is not None else None
    completed = value(completed_count)
    completed_remaining = Decimal(completed) - Decimal(agreed) - Decimal(received) if completed is not None else None
    worker_balance = max(Decimal(0), completed_remaining) if completed_remaining is not None else None
    contractor_balance = max(Decimal(0), difference) if difference is not None else None
    return {
        "payment_summary": {
            "completed": completed, "accepted": gross, "received": received,
            "piece_difference": handover - accepted if handover is not None and accepted is not None else None,
            "work_difference": int(Decimal(completed) - Decimal(gross)) if completed is not None and gross is not None else None,
            "completed_balance": int(worker_balance) if worker_balance is not None else None,
            "balance_difference": int(worker_balance - contractor_balance) if worker_balance is not None and contractor_balance is not None else None,
            "unclassified_value": value(remainder) if remainder is not None and remainder > 0 else None,
            "deductions": agreed, "net": int(payable) if payable is not None else None,
            "balance": int(contractor_balance) if contractor_balance is not None else None,
            "excess": int(max(0, -difference)) if difference is not None else None,
            "worker_excess": int(max(0, -completed_remaining)) if completed_remaining is not None else None,
            "pending": value(pending), "disputed_work": value(disputed),
            "disputed_deduction": deduction if status == "disputed" else None,
        },
        "terms": terms, "completed": completed_count, "handover": handover, "accepted": accepted, "pending": pending,
        "disputed": disputed, "deduction_paise": deduction, "deduction_reason": data("deduction").get("reason"),
        "deduction_status": status,
        "assessment_role": by_kind.get("assessment", {}).get("role"),
        "deduction_role": by_kind.get("deduction", {}).get("role"),
        "expected_paise": value(terms.get("quantity")), "accepted_paise": gross,
        "pending_paise": value(pending), "disputed_paise": value(disputed),
        "contractor_net_paise": net, "received_paise": received if has_payment else None,
        "unclassified": max(0, remainder) if remainder is not None else None,
        "count_conflict": check is not None and check["basis"] == "handover", "count_check": check, "missing": missing,
        "events": events,
    }
