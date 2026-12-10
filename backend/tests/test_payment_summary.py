import pytest

from app.settlement.dialog import summary_reply, turn
from app.settlement.domain import reconcile
from datetime import date


def event(kind, data, *, id=None, replaces=None):
    return {"kind": kind, "data": data, "role": "worker", "id": id or kind, "replaces": replaces}


@pytest.mark.parametrize("payments,balance,excess", [
    ([], 24000, 0), ([10000], 14000, 0), ([24000], 0, 0),
    ([5000, 5000], 14000, 0), ([26000], 0, 2000), ([32000], 0, 8000),
])
def test_payment_balance(payments, balance, excess):
    records = [
        event("job", {"quantity": 30, "rate_paise": 1200}),
        event("handover", {"delivered": 25}),
        event("assessment", {"accepted": 20, "pending": 5}),
        *[event("payment", {"payment_paise": amount}, id=f"payment-{i}") for i, amount in enumerate(payments)],
    ]
    summary = reconcile(records)["payment_summary"]
    assert (summary["completed"], summary["accepted"], summary["pending"]) == (30000, 24000, 6000)
    assert (summary["received"], summary["balance"], summary["excess"]) == (sum(payments), balance, excess)


def test_fractional_rate_review_and_corrected_payment():
    records = [
        event("job", {"quantity": 25, "rate_paise": 1225}),
        event("handover", {"delivered": 25}),
        event("assessment", {"accepted": 19, "pending": 5, "disputed": 1}),
        event("deduction", {"deduction_paise": 500}),
        event("payment", {"payment_paise": 10000}),
        event("payment", {"payment_paise": 9000}, id="correction", replaces="payment"),
    ]
    for status, balance in [("agreed", 13775), ("disputed", 14275)]:
        summary = reconcile(records + [event("review", {"deduction_id": "deduction", "status": status})])
        p = summary["payment_summary"]
        assert (p["accepted"], p["disputed_work"], p["received"], p["balance"]) == (23275, 1225, 9000, balance)
        assert p["disputed_deduction"] == (500 if status == "disputed" else None)
        assert ".75" in summary_reply(summary)["en"]
    assert reconcile(records[:2])["payment_summary"]["balance"] is None

@pytest.mark.parametrize("lang,query", [
    ("hi", "मुझे अब तक कितने पैसे मिले हैं"),
    ("hi", "मुझे अभी कितने पैसे मिलने बाकी हैं"),
    ("hi", "मेरा हिसाब समझाइए"),
    ("hi", "कितने पैसे का हिसाब अभी बाकी है"),
    ("te", "నాకు ఇప్పటివరకు ఎంత డబ్బు వచ్చింది"),
    ("te", "నాకు ఇంకా ఎంత డబ్బు రావాలి"),
    ("te", "నా లెక్క వివరించండి"),
    ("te", "ఇంకా తేలాల్సిన డబ్బు ఎంత"),
])
def test_balance_questions_do_not_create_payment(lang, query):
    summary = reconcile([
        event("job", {"quantity": 25, "rate_paise": 1200}),
        event("assessment", {"accepted": 20, "pending": 5}),
        event("payment", {"payment_paise": 10000}),
    ])
    draft, reply, changes = turn(query, lang, {"role": "worker"}, summary, date(2026, 12, 10), "voice")
    assert not changes and not draft.get("mode")
    assert "140" in reply["en"] and "100" in reply["en"] and reply[lang]


@pytest.mark.parametrize("disputed,unclassified", [(2, None), (None, 2400)])
def test_work_difference_keeps_pending_and_other_statuses_separate(disputed, unclassified):
    summary = reconcile([
        event("job", {"quantity": 25, "rate_paise": 1200}),
        event("handover", {"delivered": 25}),
        event("assessment", {"accepted": 20, "pending": 3, "disputed": disputed}),
        event("payment", {"payment_paise": 5000}),
    ])
    payment = summary["payment_summary"]
    assert (payment["work_difference"], payment["pending"], payment["unclassified_value"]) == (6000, 3600, unclassified)
    assert payment["disputed_work"] == (2400 if disputed else None)
    assert (payment["completed_balance"], payment["balance"]) == (25000, 19000)
    assert (payment["piece_difference"], payment["balance_difference"]) == (5, 6000)
    reply = summary_reply(summary)
    assert all(reply[lang] for lang in ("hi", "te"))
    assert all(value in reply["en"] for value in ("60", "36", "24", "250", "190"))
