from importlib.util import find_spec
import shutil

from fastapi.testclient import TestClient
import pytest

from app.main import create_app
from app.ledger.store import connection, transaction
from app.settlement import store
from app.settlement.contractors import sound_key, spoken_name
from test_settlement import Desk, ok, phrases


def new_job(desk, spoken, quantity, rate, *, real=False):
    assert desk.action("new_work")["dialog"]["ask"] == "contractor_name"
    draft = desk.say(spoken, real=real)
    assert draft["dialog"]["confirming_contractor"], draft
    assert desk.say(phrases[desk.lang]["yes"])["dialog"]["ask"] == "quantity"
    unit = "पीस" if desk.lang == "hi" else "పీసులు"
    cash = "रुपये" if desk.lang == "hi" else "రూపాయలు"
    desk.say(f"{quantity} {unit} {rate} {cash}")
    desk.say("छोड़ें" if desk.lang == "hi" else "వదిలేయండి")
    draft = desk.say("छोड़ें" if desk.lang == "hi" else "వదిలేయండి")
    assert draft["dialog"]["proposal_id"], draft
    return desk.say(phrases[desk.lang]["yes"])["batch"]


def completed(desk, quantity):
    desk.say(f"{quantity} पीस दिए" if desk.lang == "hi" else f"{quantity} పీసులు ఇచ్చాను")
    desk.say(phrases[desk.lang]["yes"])


@pytest.mark.parametrize("lang,ravi,ramesh,query,payment,all_command", [
    ("te", "రవి గారు ఇచ్చారు", "రమేష్ దగ్గర పని తీసుకున్నాను", "రమేష్ దగ్గర ఇంకా ఎంత డబ్బు రావాలి?",
     "రవి నాకు వంద రూపాయలు ఇచ్చారు", "నా కాంట్రాక్టర్లందరి లెక్క చూపించు"),
    ("hi", "रवि ने काम दिया है", "रमेश", "रमेश से कितने पैसे बाकी हैं?",
     "रवि ने मुझे सौ रुपये दिए", "मेरे सभी ठेकेदारों का हिसाब दिखाओ"),
])
def test_contractor_ledgers_and_scoped_payments(monkeypatch, tmp_path, lang, ravi, ramesh, query, payment, all_command):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    ravi_card = new_job(desk, ravi, 25, 12)
    completed(desk, 25)
    ramesh_card = new_job(desk, ramesh, 50, 5)
    completed(desk, 50)

    assert ravi_card["contractor_id"] != ramesh_card["contractor_id"]
    assert desk.say(query)["reply"]["contractor_scope"] == ramesh_card["contractor_id"]
    payment_draft = desk.say(payment)
    assert payment_draft["batch"]["id"] == ravi_card["id"]
    assert "100" in payment_draft["reply"]["en"] and "job card 1" in payment_draft["reply"]["en"]
    body = {"revision": payment_draft["revision"], "proposal_id": payment_draft["dialog"]["proposal_id"], "answer": "yes"}
    for _ in range(2):
        assert desk.post("confirm", json=body)["summary"]["received_paise"] == 10000

    desk.say("రమేష్ నాకు యాభై రూపాయలు ఇచ్చారు" if lang == "te" else "रमेश ने मुझे पचास रुपये दिए")
    desk.say(phrases[lang]["yes"])
    assert desk.say(all_command)["reply"]["contractor_scope"] == "all"
    by_id = {c["id"]: c for c in desk.state["contractors"]}
    assert (by_id[ravi_card["contractor_id"]]["received"], by_id[ramesh_card["contractor_id"]]["received"]) == (10000, 5000)
    assert [c["outstanding"] for c in by_id.values()] == [20000, 20000]

    second_ravi = new_job(desk, "Ravee", 10, 12)
    assert second_ravi["contractor_id"] == ravi_card["contractor_id"]
    assert next(c for c in desk.state["contractors"] if c["id"] == ravi_card["contractor_id"])["job_count"] == 2
    selection = desk.say(payment)
    assert selection["dialog"]["ask"] == "payment_card" and selection["dialog"]["proposal_id"] is None
    assert {c["id"] for c in selection["dialog"]["payment_cards"]} == {ravi_card["id"], second_ravi["id"]}
    assert desk.say(str(ramesh_card["number"]))["dialog"]["ask"] == "payment_card"
    proposed = desk.say(str(second_ravi["number"]))
    assert proposed["batch"]["id"] == second_ravi["id"] and "job card 3" in proposed["reply"]["en"]
    assert desk.say(phrases[lang]["yes"])["summary"]["received_paise"] == 10000
    desk.client = TestClient(create_app())
    stored = ok(desk.client.get("/api/settlement/state", headers=desk.auth))
    assert next(c for c in stored["contractors"] if c["id"] == ravi_card["contractor_id"])["received"] == 20000
    slip = ok(desk.client.get("/api/settlement/slip", headers=desk.auth, params={"batch": ramesh_card["id"]}))
    assert slip["summary"]["received_paise"] == 5000 and slip["batch"]["contractor_id"] == ramesh_card["contractor_id"]


def test_name_correction_and_ambiguous_voice_lookup(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), "te")
    desk.action("new_work")
    assert desk.say("రవి")["contractors"] == []
    assert desk.say("కాంట్రాక్టర్ పేరు మార్చాలి")["dialog"]["ask"] == "contractor_name"
    desk.say("రమేష్ దగ్గర పని తీసుకున్నాను")
    state = desk.say("అవును")
    assert [c["name"] for c in state["contractors"]] == ["రమేష్"] and state["batches"] == []
    desk.action("cancel")
    first = new_job(desk, "రవి", 25, 12)

    desk.action("new_work")
    assert desk.say("Ravi")["dialog"]["existing_contractor_choice"]
    assert desk.say("కొత్త కాంట్రాక్టర్")["dialog"]["ask"] == "contractor_identifier"
    desk.say("వరంగల్")
    approved = desk.say("అవును")
    second = next(c for c in approved["contractors"] if c["identifier"] == "వరంగల్")
    assert second["id"] != first["contractor_id"]
    desk.action("cancel")
    selection = desk.say("రవి దగ్గర చేసిన పని చూపించు")
    assert len(selection["dialog"]["contractor_options"]) == 2
    assert desk.say("వరంగల్")["reply"]["contractor_scope"] == second["id"]

    desk.action("new_work")
    assert len(desk.say("Ravi")["dialog"]["contractor_options"]) == 2
    desk.say("కొత్త కాంట్రాక్టర్")
    desk.say("వరంగల్")
    assert len(desk.say("అవును")["contractors"]) == 3


def test_migration_links_exact_legacy_names_without_changing_cards(monkeypatch, tmp_path):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    with connection() as db, transaction(db):
        for sql in store.SCHEMA[:-1]:
            db.execute(sql)
        db.execute("INSERT INTO settlement_sessions (id,token_hash,lang,created_at) VALUES ('owner','token','te','today')")
        db.execute("ALTER TABLE settlement_batches ADD COLUMN contractor_name TEXT")
        for number, name in enumerate(("Ravi", "Ravi", "రవి", None), 1):
            db.execute("INSERT INTO settlement_batches VALUES (?,?,?,?,?)", (str(number), "owner", number, "today", name))
        store.initialize(db)
        store.initialize(db)
        cards = db.execute("SELECT id,contractor_id,contractor_name FROM settlement_batches ORDER BY number").fetchall()
        assert [card["id"] for card in cards] == ["1", "2", "3", "4"]
        assert cards[0]["contractor_id"] == cards[1]["contractor_id"] != cards[2]["contractor_id"]
        assert cards[3]["contractor_id"] is None


@pytest.mark.parametrize("lang,name,query", [
    ("hi", "सीमा", "सीमा का हिसाब दिखाओ"),
    ("te", "రవి", "రవి దగ్గర చేసిన పని చూపించు"),
])
@pytest.mark.skipif(find_spec("vosk") is None or not shutil.which("ffmpeg"), reason="requires bundled speech engines")
def test_contractor_registration_and_retrieval_with_audio(monkeypatch, tmp_path, lang, name, query):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    batch = new_job(desk, name, 25, 12, real=True)
    assert batch["contractor_name"] == name
    assert desk.say(query, real=True)["reply"]["contractor_scope"] == batch["contractor_id"]


def test_name_extraction_and_transliteration():
    assert spoken_name("రమేష్ దగ్గర పని తీసుకున్నాను", "te") == "రమేష్"
    assert spoken_name("रवि ने काम दिया है", "hi") == "रवि"
    assert {sound_key(name) for name in ("Ravee", "रवि", "రవి")} == {"ravi"}

@pytest.mark.parametrize("name", [
    "Abhi", "Bhavya", "Abhilash", "Suresh", "Ramesh", "Rajesh", "Srinivas", "Lakshmi",
    "Mohammed", "Praneeth", "Ishvani Rao", "Navroze Dastur",
])
def test_new_names_can_be_spelled_without_a_fixed_list(monkeypatch, tmp_path, name):
    from app.voice import stt

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), "en")
    desk.action("workflow_new")
    desk.action("spell_contractor")
    spelled = " ".join(letter.lower() if letter != " " else "space" for letter in name)
    monkeypatch.setattr(stt, "recognize_name", lambda *args, **kwargs: stt.NameRecognition(spelled, certain=True))
    result = spoken_recording(desk)
    assert result["dialog"]["spelled_name"] == name.upper()
    assert result["dialog"]["proposal_id"] is None and result["contractors"] == []
    proposal = desk.say("done")
    assert proposal["dialog"]["recognized_name"] == name
    assert proposal["contractors"] == []
    saved = desk.say("yes")
    assert saved["dialog"]["ask"] == "quantity"
    assert [p["name"] for p in saved["contractors"]] == [name]


def spoken_recording(desk, wav=b"microphone-placeholder"):
    return desk.post("turn", files={"revision": (None, str(desk.state["revision"])),
                                    "audio": ("voice.wav", wav, "audio/wav")})


@pytest.mark.parametrize("lang,original,replacement", [
    ("en", "Ravi", "Rabi"), ("hi", "रवि", "नवरोज दस्तूर"), ("te", "రవి", "ఈశ్వాని రావు"),
])
def test_uncertain_audio_cannot_choose_a_saved_name(monkeypatch, tmp_path, lang, original, replacement):
    from app.voice import stt

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), lang)
    desk.action("workflow_new")
    desk.say(original)
    yes = {"en": "yes", "hi": "हाँ", "te": "అవును"}[lang]
    desk.say(yes)
    desk.action("cancel")
    desk.action("workflow_new")

    def uncertain(audio, *, lang, saved_names, spelling):
        assert saved_names == [original.casefold()]
        assert not spelling
        return stt.NameRecognition("been", suggestion=original.casefold())

    monkeypatch.setattr(stt, "recognize_name", uncertain)
    result = spoken_recording(desk)
    assert result["heard"] == "been"
    assert result["dialog"]["ask"] == "contractor_name" and result["dialog"]["proposal_id"] is None
    assert desk.say(yes)["dialog"]["proposal_id"] is None
    monkeypatch.setattr(stt, "recognize_name", lambda *args, **kwargs: stt.NameRecognition(replacement, certain=True))
    result = spoken_recording(desk)
    assert result["dialog"]["recognized_name"] == replacement
    assert not result["dialog"]["existing_contractor_choice"]
    assert [p["name"] for p in result["contractors"]] == [original]


@pytest.mark.skipif(find_spec("vosk") is None or not shutil.which("ffmpeg"), reason="requires offline speech engines")
def test_offline_audio_spelling_of_out_of_vocabulary_abhi(monkeypatch, tmp_path):
    from app.voice import tts

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    desk = Desk(TestClient(create_app()), "en")
    desk.action("workflow_new")
    result = spoken_recording(desk, tts.render_private("Abhi", lang="en", example=True))
    assert result["contractors"] == []
    desk.action("spell_contractor")
    clip = tts.render_private("alpha. bravo. hotel. india.", lang="en", example=True)
    result = spoken_recording(desk, clip)
    assert result["dialog"]["spelled_name"] == "ABHI", result
    assert desk.say("back")["dialog"]["spelled_name"] == "ABH"
    assert desk.say("india")["dialog"]["spelled_name"] == "ABHI"
    proposal = desk.say("done")
    assert proposal["dialog"]["recognized_name"] == "Abhi"
    assert proposal["contractors"] == []
    assert [p["name"] for p in desk.say("yes")["contractors"]] == ["Abhi"]
