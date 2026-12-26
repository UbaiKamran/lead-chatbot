import pytest

from app import db, leads, pipeline
from conftest import wait_done


@pytest.mark.parametrize("text,expected", [
    ("my name is sara khan", "Sara Khan"), ("I'm Tom", "Tom"), ("mera naam Ali hai", "Ali"), ("Zoë O'Neil", "Zoë O'Neil"),
    ("سارہ خان", "سارہ خان"), ("Han Solo", "Han Solo"), ("12345", None), ("a", None), ("yes", None), ("<script>alert(1)</script>", None),
    ("http://evil.com", None), ("sara@example.com", None)])
def test_names(text, expected):
    assert leads.parse_name(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("sara@example.com", {"email": "sara@example.com"}), ("mail me at Sara.K@Example.co.uk.", {"email": "sara.k@example.co.uk"}),
    ("sara@@mail", {}), ("sara@mail", {}), ("a..b@example.com", {}), ("12345", {}), ("call me", {}), ("000 000 0000", {}),
    ("(206) 555-0142", {"phone": "+1 206-555-0142"}), ("0300 1234567", {"phone": "+92 300 1234567"}),
    ("+44 20 7946 0958", {"phone": "+44 20 7946 0958"}),
    ("+92 300 1234567 or a@b.com", {"email": "a@b.com", "phone": "+92 300 1234567"})])
def test_contacts(text, expected):
    assert leads.parse_contact(text) == expected


def test_one_question_at_a_time_and_invalid_answers_are_asked_again(visitor, model):
    assert "name" in visitor.say("Request a visit", "lead")["text"]
    assert visitor.say("12345")["field"] == "name"
    assert visitor.say("Sara Khan")["field"] == "contact"
    r = visitor.say("sara@@mail")
    assert r["field"] == "contact" and "complete" in r["text"]
    assert visitor.say("sara@example.com")["field"] == "service"
    assert visitor.say("Teeth whitening")["field"] == "time"
    r = visitor.say("Sunday")
    assert r["field"] == "time" and "closed on Sunday" in r["text"]
    r = visitor.say("Tuesday after 3 pm")
    assert r["field"] == "consent" and "Sara Khan" in r["text"]
    assert not db.rows("SELECT * FROM leads"), "nothing may be saved before consent"


@pytest.mark.parametrize("answer", ["No, don’t save", "no thanks", "nahi"])
def test_no_consent_saves_nothing(visitor, model, answer):
    visitor.say("x", "lead")
    for a in ("Sara Khan", "sara@example.com", "Teeth whitening", "Tuesday"):
        visitor.say(a)
    assert visitor.say(answer)["kind"] == "capture"
    assert visitor.say("Request a visit", "lead")["field"] == "name", "details must be forgotten"
    assert not db.rows("SELECT * FROM leads")
    assert not db.rows("SELECT * FROM messages")


@pytest.mark.parametrize("answer", ["maybe", "yes but do not save it", "why?", "ok what happens to my data?"])
def test_unclear_answers_are_not_consent(visitor, model, answer):
    visitor.say("x", "lead")
    for a in ("Sara Khan", "sara@example.com", "Teeth whitening", "Tuesday"):
        visitor.say(a)
    assert visitor.say(answer)["kind"] != "saved"
    assert not db.rows("SELECT * FROM leads")


def test_consent_action_cannot_skip_the_questions(visitor, model):
    visitor.say("x", "lead")
    assert visitor.say("Yes, save", "consent_yes")["kind"] != "saved"
    assert not db.rows("SELECT * FROM leads")


def test_question_during_capture_is_answered_then_resumed(visitor, model):
    visitor.say("x", "lead")
    visitor.say("Sara Khan")
    r = visitor.say("How much is teeth whitening?")
    assert "$340" in r["text"] and r["field"] == "contact" and r["sources"]


def test_saved_lead_runs_every_step(visitor, model, owner):
    visitor.say("How much is teeth whitening?")
    assert visitor.leave_details()["kind"] == "saved"
    lead = wait_done()[0]
    detail = owner().get(f"/api/owner/leads/{lead['id']}").json()
    assert [s["step"] for s in detail["steps"]] == pipeline.STEPS
    assert [s["state"] for s in detail["steps"]] == ["done"] * 7 + ["waiting"]
    assert detail["score"] == "hot" and detail["summary"] and detail["draft_status"] == "pending"
    assert detail["messages"][0]["text"] == "How much is teeth whitening?" and detail["consent_at"]
    assert {s["mode"] for s in detail["steps"] if s["step"] in ("alert", "sync")} == {"simulated"}


def test_contact_details_are_not_sent_to_the_model(visitor, model):
    visitor.leave_details(contact="+1 206 555 0142 sara@example.com")
    wait_done()
    sent = str(model.prompts)
    assert "sara@example.com" not in sent and "555-0142" not in sent and "555 0142" not in sent


def test_pipeline_works_when_the_model_is_down(visitor, model):
    model.down = True
    visitor.leave_details()
    lead = wait_done()[0]
    assert "Sara" in lead["draft_body"] and lead["summary"] and lead["score"]


def test_same_person_is_merged(new_visitor, model):
    new_visitor().leave_details()
    wait_done()
    new_visitor().leave_details(name="sara khan", contact="SARA@example.com", service="Dental implant")
    for _ in range(100):
        found = wait_done()
        if len(found) == 1 and found[0]["visits"] == 2:
            break
    assert len(found) == 1 and found[0]["visits"] == 2 and found[0]["service"] == "Dental implant"
    assert found[0]["score_reason"].count("came back again") == 1


def test_phone_formats_match_as_duplicates(new_visitor, model):
    new_visitor().leave_details(contact="0300 1234567")
    wait_done()
    new_visitor().leave_details(contact="+92-300-1234567")
    for _ in range(100):
        found = wait_done()
        if len(found) == 1:
            break
    assert len(found) == 1


def test_family_sharing_a_phone_stays_separate(new_visitor, model):
    new_visitor().leave_details(name="Sara Khan", contact="0300 1234567")
    wait_done()
    new_visitor().leave_details(name="Bilal Khan", contact="0300 1234567")
    found = wait_done()
    assert {f["name"] for f in found} == {"Sara Khan", "Bilal Khan"}
    assert "Shares contact details" in db.one("SELECT detail FROM steps WHERE lead_id = ? AND step = 'duplicates'", found[-1]["id"])["detail"]


@pytest.mark.parametrize("service,when,said,phone,expected", [
    ("Urgent visit", "Today", "I have a broken tooth", True, "hot"),
    ("Dental implant", "Tomorrow at 2 pm", "", True, "hot"),
    ("Clear aligners", "Next Tuesday morning", "", False, "warm"),
    ("Check-up and clean", "Not sure, maybe next month", "", False, "cold")])
def test_scoring(service, when, said, phone, expected):
    lead = {"service": service, "preferred_time": when, "phone": "+1" if phone else None, "email": None if phone else "a@b.co", "visits": 1}
    score, points, reason = pipeline.score_lead(lead, said)
    assert score == expected, (points, reason)
    assert "\n" not in reason and reason.endswith(".") and len(reason) < 110


@pytest.mark.parametrize("text,expected", [
    ("teeth whitning", "Teeth whitening"), ("I need an implant", "Dental implant"), ("invisalign", "Clear aligners"),
    ("my teeth hurt", None), ("something else", None), ("checkup please", "Check-up and clean")])
def test_service_matching(text, expected):
    assert leads.match_service(text) == expected


def test_no_pain_is_not_urgent():
    lead = {"service": "Check-up and clean", "preferred_time": "Friday", "phone": "+1", "email": None, "visits": 1}
    assert "urgent" not in pipeline.score_lead(lead, "I have no pain, just a check")[2]
    assert "urgent" in pipeline.score_lead(lead, "I am in pain")[2]
