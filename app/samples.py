"""Demo reset: clear everything, then load six leads marked as samples."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from . import chat, crawler, db, pipeline, rag
from .config import business

SAMPLES = [
    ("Hannah Whitlock", "hannah.whitlock@example.com", "+1 206-555-0118", "Dental implant", "Tomorrow after 2 pm", "new", 2,
     "What does a single implant cost?", "A single implant with a crown starts at $2,900. The consultation is $80, taken off the price if you go ahead.", ("Prices", "Dental implants")),
    ("Omar Siddiqui", None, "+1 206-555-0164", "Urgent visit", "Today, as early as possible", "contacted", 5,
     "I have a broken tooth. Can someone see me today?", "Yes, we offer same-day visits for a broken tooth. Please call before noon. The urgent visit is $95 with the exam and one X-ray.", ("Services", "Urgent visits")),
    ("Priya Raman", "priya.raman@example.com", None, "Clear aligners", "Next Tuesday morning", "new", 21,
     "Is the aligner consultation free?", "Yes, the consultation and 3D scan for clear aligners are free.", ("Prices", "Clear aligners")),
    ("Lucas Ferreira", "lucas.ferreira@example.com", "+1 206-555-0127", "White filling", "Thursday evening", "booked", 28,
     "Are you open late on any day?", "Yes, we are open until 8:00 pm on Thursdays.", ("Timings", "Weekly hours")),
    ("Grace Adeyemi", "grace.adeyemi@example.com", None, "Check-up and clean", "Not sure yet, maybe next month", "new", 46,
     "Do you take new patients?", "Yes. New patients pay $95 for the first check-up, clean and X-rays.", ("Faqs", "Do you accept new patients?")),
    ("Tom Ashdown", None, "+1 206-555-0191", "Teeth whitening", "Saturday at 10 am", "lost", 70,
     "Can I get whitening on a Saturday?", "Yes, Saturday visits include whitening. In-clinic whitening is $340 for one visit.", ("Timings", "Saturday visits")),
]


def load() -> None:
    for name, email, phone, service, when, status, hours, question, answer, source in reversed(SAMPLES):
        at = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat(timespec="milliseconds")
        lead = {"name": name, "email": email, "phone": phone, "service": service, "preferred_time": when,
                "language": "en", "business": business["name"], "visits": 1}
        label, points, reason = pipeline.score_lead(lead, question)
        subject, body = pipeline.standard_draft(lead)
        handled = status != "new"
        with db.transaction():
            lead_id = db.insert(
                "leads", workspace="default", **lead, status=status, score=label, score_points=points, score_reason=reason,
                summary=f"Asked: {question} Wants {service.lower()}, {pipeline.when_text(when)}.",
                draft_subject=subject, draft_body=body, draft_status="simulated" if handled else "pending",
                is_sample=1, consent_at=at, created_at=at, updated_at=at)
            db.add_messages(lead_id, [
                {"role": "user", "text": question, "kind": "question", "created_at": at},
                {"role": "assistant", "text": answer, "kind": "answer", "created_at": at,
                 "sources": [{"title": source[0], "section": source[1], "url": "", "text": answer}]}])
            for step in pipeline.STEPS:
                waiting = step == "send" and not handled
                db.run("INSERT INTO steps VALUES (?,?,?,?,?,?)", lead_id, step, "waiting" if waiting else "done", "sample",
                       "Waiting for your approval" if waiting else "Sample data", at)


async def reset() -> None:
    for job_id in list(crawler.jobs):
        crawler.jobs.pop(job_id).state = "failed"
        await asyncio.to_thread(rag.drop_workspace, job_id)
    chat.sessions.clear()
    with db.transaction():
        db.run("DELETE FROM leads")
        db.run("DELETE FROM sqlite_sequence")
    for doc in db.rows("SELECT id FROM documents WHERE origin = 'upload'"):
        await asyncio.to_thread(rag.remove_document, doc["id"])
    await asyncio.to_thread(rag.sync_knowledge)
    load()
