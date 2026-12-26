"""Lead capture as fixed steps in code.

The AI model never decides which question comes next, whether a detail is
valid, or whether consent was given.
"""
from __future__ import annotations

import json
import logging
import re
from difflib import SequenceMatcher

import phonenumbers

from . import llm
from .config import business

log = logging.getLogger("leads")
FIELDS = ("name", "contact", "service", "time", "consent")

TEXT = {
    "en": {
        "start": "Happy to help with that. What is your name?",
        "contact": "Thanks, {name}. What is the best phone number or email to reach you?",
        "service": "Which service do you need?",
        "time": "What day and time would suit you?",
        "consent": "Please check these details:\nName: {name}\nContact: {contact}\nService: {service}\nPreferred time: {time}\n\nCan we save these details and this chat so {business} can contact you?",
        "yes": "Yes, save", "no": "No, don’t save",
        "saved": "Thank you, {name}. Your request is with {business}. This is not a confirmed time yet, the team will contact you to confirm it.",
        "discarded": "No problem. Your details were not saved. You can keep asking questions here.",
        "cancelled": "Okay, I’ve stopped the request and saved nothing. What else can I help with?",
        "bad_name": "I need a name to pass on. Letters only, for example Sara Khan.",
        "bad_contact": "That doesn’t look like a complete phone number or email. Try something like name@example.com, or a number with its country code.",
        "bad_service": "Tell me the service in a few words, or pick one below.",
        "bad_time": "Give me a day or a time, for example Tuesday after 3 pm, or say any time.",
        "closed_day": "We’re closed on {day}. Which other day would suit you?",
        "bad_consent": "Please choose Yes or No, so I know whether to save your details.",
        "back": "Back to your request.",
        "unknown": "I don’t have that information, and I’d rather not guess. Would you like someone from the team to get back to you?",
        "hello": "Hello! What would you like to know?",
        "ack": "Great. Is there anything else you’d like to know?",
        "welcome": "You’re welcome! Ask me anything else whenever you like.",
        "bye": "Goodbye, and thanks for stopping by.",
        "able": "I answer questions about {business}, such as services, prices and opening hours. I can also pass your details to the team so they contact you.",
        "fine": "No problem. Ask me anything else whenever you like.",
        "down": "I can’t look that up right now. Leave your details and someone from the team will reply to you.",
        "book": "Request a visit", "human": "Ask the team to contact me", "any_time": "Any time",
    },
    "ur-Latn": {
        "start": "Ji zaroor. Aap ka naam kya hai?",
        "contact": "Shukriya, {name}. Aap se rabta karne ke liye phone number ya email bata dein.",
        "service": "Aap ko kaunsi service chahiye?",
        "time": "Aap ke liye kaunsa din aur waqt munasib hai?",
        "consent": "Yeh tafseel check kar lein:\nNaam: {name}\nRabta: {contact}\nService: {service}\nWaqt: {time}\n\nKya hum yeh tafseel aur yeh chat save kar lein taake {business} aap se rabta kar sake?",
        "yes": "Haan, save karein", "no": "Nahi, save na karein",
        "saved": "Shukriya, {name}. Aap ki request {business} ko mil gayi hai. Yeh waqt abhi confirm nahi hai, team aap se rabta kar ke confirm karegi.",
        "discarded": "Koi baat nahi. Aap ki tafseel save nahi ki gayi. Aap yahan mazeed sawal pooch sakte hain.",
        "cancelled": "Theek hai, request rok di hai aur kuch save nahi kiya. Aur kya madad karun?",
        "bad_name": "Baraye meharbani apna naam likhein, sirf huroof mein, jaise Sara Khan.",
        "bad_contact": "Yeh phone number ya email mukammal nahi lagta. Jaise name@example.com, ya country code ke saath number likhein.",
        "bad_service": "Service chand alfaaz mein batayein, ya neeche se chunein.",
        "bad_time": "Koi din ya waqt batayein, jaise mangal 3 baje ke baad, ya kisi bhi waqt.",
        "closed_day": "{day} ko hum band hote hain. Koi aur din batayein?",
        "bad_consent": "Haan ya Nahi chunein, taake mujhe pata ho ke tafseel save karni hai ya nahi.",
        "back": "Ab aap ki request par wapas aate hain.",
        "unknown": "Yeh maloomat mere paas nahi hai, aur main andaza nahi lagana chahta. Kya team ka koi fard aap se rabta kare?",
        "hello": "Salam! Aap kya jaanna chahte hain?",
        "ack": "Theek hai. Kya aap kuch aur jaanna chahte hain?",
        "welcome": "Khushi hui! Jab chahein kuch aur bhi pooch lein.",
        "bye": "Khuda hafiz, aane ka shukriya.",
        "able": "Main {business} ke baare mein sawalon ke jawab deta hoon, jaise services, prices aur timings. Main aap ki tafseel team tak bhi pohancha sakta hoon.",
        "fine": "Koi baat nahi. Jab chahein kuch aur pooch lein.",
        "down": "Main abhi yeh maloomat nahi dekh sakta. Apni tafseel chhor dein, team aap ko jawab degi.",
        "book": "Visit ki request karein", "human": "Team mujh se rabta kare", "any_time": "Kisi bhi waqt",
    },
    "ur": {
        "start": "جی ضرور۔ آپ کا نام کیا ہے؟",
        "contact": "شکریہ، {name}۔ رابطے کے لیے فون نمبر یا ای میل بتا دیں۔",
        "service": "آپ کو کون سی سروس چاہیے؟",
        "time": "آپ کے لیے کون سا دن اور وقت مناسب ہے؟",
        "consent": "یہ تفصیل دیکھ لیں:\nنام: {name}\nرابطہ: {contact}\nسروس: {service}\nوقت: {time}\n\nکیا ہم یہ تفصیل اور یہ چیٹ محفوظ کر لیں تاکہ {business} آپ سے رابطہ کر سکے؟",
        "yes": "ہاں، محفوظ کریں", "no": "نہیں، محفوظ نہ کریں",
        "saved": "شکریہ، {name}۔ آپ کی درخواست {business} کو مل گئی ہے۔ یہ وقت ابھی طے نہیں ہوا، ٹیم رابطہ کر کے تصدیق کرے گی۔",
        "discarded": "کوئی بات نہیں۔ آپ کی تفصیل محفوظ نہیں کی گئی۔ آپ مزید سوال پوچھ سکتے ہیں۔",
        "cancelled": "ٹھیک ہے، درخواست روک دی ہے اور کچھ محفوظ نہیں کیا۔ اور کیا مدد کروں؟",
        "bad_name": "براہ کرم اپنا نام لکھیں، صرف حروف میں۔",
        "bad_contact": "یہ فون نمبر یا ای میل مکمل نہیں لگتا۔ ملک کے کوڈ کے ساتھ نمبر یا ای میل لکھیں۔",
        "bad_service": "سروس چند الفاظ میں بتائیں، یا نیچے سے چنیں۔",
        "bad_time": "کوئی دن یا وقت بتائیں، یا کسی بھی وقت لکھیں۔",
        "closed_day": "{day} کو ہم بند ہوتے ہیں۔ کوئی اور دن بتائیں؟",
        "bad_consent": "ہاں یا نہیں چنیں، تاکہ معلوم ہو کہ تفصیل محفوظ کرنی ہے یا نہیں۔",
        "back": "اب آپ کی درخواست پر واپس آتے ہیں۔",
        "unknown": "یہ معلومات میرے پاس نہیں ہیں، اور میں اندازہ نہیں لگانا چاہتا۔ کیا ٹیم کا کوئی فرد آپ سے رابطہ کرے؟",
        "hello": "سلام! آپ کیا جاننا چاہتے ہیں؟",
        "ack": "ٹھیک ہے۔ کیا آپ کچھ اور جاننا چاہتے ہیں؟",
        "welcome": "خوشی ہوئی! جب چاہیں کچھ اور بھی پوچھ لیں۔",
        "bye": "خدا حافظ، آنے کا شکریہ۔",
        "able": "میں {business} کے بارے میں سوالوں کے جواب دیتا ہوں، جیسے سروسز، قیمتیں اور اوقات۔ میں آپ کی تفصیل ٹیم تک بھی پہنچا سکتا ہوں۔",
        "fine": "کوئی بات نہیں۔ جب چاہیں کچھ اور پوچھ لیں۔",
        "down": "میں ابھی یہ معلومات نہیں دیکھ سکتا۔ اپنی تفصیل چھوڑ دیں، ٹیم آپ کو جواب دے گی۔",
        "book": "وزٹ کی درخواست", "human": "ٹیم مجھ سے رابطہ کرے", "any_time": "کسی بھی وقت",
    },
}

ROMAN_URDU = set("hai hain kya kitna kitne kitni kaise kaisay kahan kab kyun kyu mein mera meri mujhe aap apka apki "
                 "karna karwana karwani karwane chahiye chahta chahti nahi nahin haan ji ka ki ke ko aur ya kal "
                 "parso dard daant dant hota hoti hoga kr krna kar rahe raha rahi tha thi batao bataein kholte khule shukriya acha accha achha theek thik sahi bohat bahut salam".split())
ENGLISH = set("the is are what how do does can you your my i a an of for to in on and much open price cost book "
              "visit when where have need want would like please hi hello hey thanks yes no any it".split())
QUESTION = re.compile(r"\?|؟|^(what|how|when|where|who|which|why|do you|does|can you|are you|is there|is it|kya|kitn|kab|kahan|kaise)\b", re.I)
CANCEL = re.compile(r"^\W*(cancel|stop|never ?mind|forget it|quit|exit|rehne do|rehne dein|band karo|cancelar|annuler)\W*$", re.I)
YES = re.compile(r"^\W*(yes|yep|yeah|yup|sure|ok|okay|i agree|agreed|please do|go ahead|haan|han|ji|jee|theek|bilkul|si|sí|oui|ja|sim|ہاں|جی|نعم|हाँ)(?!\w)", re.I)
NO = re.compile(r"^\W*(no|nope|nah|don.?t|do not|nahi|nahin|na|non|nein|não|نہیں|لا|नहीं)(?!\w)", re.I)
NEGATED = re.compile(r"\b(no|not|don.?t|nahi|nahin|never)\b|نہیں", re.I)
EMAIL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+-]{0,63}@(?:[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?\.)+[A-Za-z]{2,24}")
TIME = re.compile(
    r"\d|\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|today|tomorrow|tonight|morning|afternoon|evening|noon|week|month|"
    r"any ?time|any ?day|asap|soon|now|flexible|whenever|not sure|"
    r"\b(aaj|kal|parso|subah|dopahar|shaam|sham|raat|baje|hafte|jald|foran|abhi|kisi bhi|peer|pir|mangal|budh|jumerat|juma|jummah|hafta|itwar)\b", re.I)
DAYS = {"sunday": ("sunday", "itwar", "اتوار"), "monday": ("monday", "peer", "پیر"),
        "tuesday": ("tuesday", "mangal", "منگل"), "wednesday": ("wednesday", "budh", "بدھ"),
        "thursday": ("thursday", "jumerat", "جمعرات"), "friday": ("friday", "juma", "جمعہ"),
        "saturday": ("saturday", "hafta", "ہفتہ")}


# Everyday words that are not questions. A message made only of these skips the document search.
SMALL_TALK = {
    "welcome": "thanks thank thankyou thx ty cheers shukriya شکریہ مہربانی",
    "bye": "bye goodbye cya khuda hafiz allah خدا حافظ",
    "hello": "hi hello hey hiya morning afternoon evening salam assalam assalamualaikum alaikum walaikum aoa سلام السلام علیکم",
    "ack": "ok okay okey oki k kk yes yep yeah yup ya sure alright right fine great good nice cool perfect awesome lovely super wow hmm hm "
           "mhm oh ah understood noted agreed haan han ji jee acha accha achha theek thik sahi bilkul zabardast ٹھیک اچھا ہاں جی",
    "": "you u so much very a lot there got it i see that is thats all then well please dear sir madam to o hai he bohat bahut bht us ہے بہت",
}
_SMALL = {word: kind for kind, words in SMALL_TALK.items() for word in words.split()}
ABLE = re.compile(r"^\W*(help( me)?|(what|how) (can|do) (you|u) (do|help|offer me)( with| me)*|how (can|do) (you|u) help( me)?|who are (you|u)|what are (you|u)|"
                  r"are (you|u) (a |an )?(bot|robot|human|ai|real)( person)?|aap kaun (hain|ho)|aap kya kar sakte (hain|ho))\W*$", re.I)


def small_talk(message: str) -> str | None:
    """Return ack, hello, welcome, bye or able when the message is not a real question."""
    if ABLE.match(message):
        return "able"
    words = re.findall(r"[^\W\d_]+", re.sub(r"['’]", "", message.lower()))
    if not words:
        return None if re.search(r"\d", message) else "ack"     # a thumbs up, for example
    words = [re.sub(r"(.)\1{2,}", r"\1", w) for w in words]        # okkkk, hmmmm
    kinds = {_SMALL.get(w) for w in words}
    if len(words) > 7 or None in kinds or words[0] in ("is", "it"):
        return None
    return next((kind for kind in ("welcome", "bye", "hello", "ack") if kind in kinds), None)


def detect_language(text: str) -> str | None:
    """A quick guess. None means the model should decide."""
    if re.search(r"[ٹڈڑںھہے]", text):
        return "ur"
    if re.search(r"[^\x00-\u024f\u2000-\u20ff]", text):
        return None
    words = re.findall(r"[a-zA-Z']+", text.lower())
    urdu, english = sum(w in ROMAN_URDU for w in words), sum(w in ENGLISH for w in words)
    if urdu >= 2 or (urdu and urdu > english):
        return "ur-Latn"
    return "en" if english else None


_translated: dict[str, dict] = {}


async def strings(lang: str) -> dict:
    """Fixed chat texts in the visitor's language. Other languages are translated once."""
    if lang in TEXT:
        return TEXT[lang]
    if lang.split("-")[0] == "en" or not re.fullmatch(r"[a-z]{2,3}(-[A-Za-z]{2,4})?", lang):
        return TEXT["en"]
    if lang not in _translated:
        try:
            raw = await llm.complete([
                {"role": "system", "content": f"Translate the values of this JSON into the language with code {lang}. "
                 "Keep the keys and every {placeholder} unchanged. Return only JSON."},
                {"role": "user", "content": json.dumps(TEXT["en"], ensure_ascii=False)}], max_tokens=2000)
            got = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
            for key, english in TEXT["en"].items():
                same = sorted(re.findall(r"{\w+}", english)) == sorted(re.findall(r"{\w+}", str(got.get(key, ""))))
                if not got.get(key) or not same:
                    got[key] = english
            _translated[lang] = {k: str(got[k]) for k in TEXT["en"]}
            if len(_translated) > 40:
                _translated.pop(next(iter(_translated)))
        except (llm.LLMDown, ValueError) as error:
            log.warning("Could not translate chat texts to %s: %s", lang, error)
            return TEXT["en"]
    return _translated[lang]


# ---------- validation ----------

def clean(text: str, limit: int = 80) -> str:
    text = re.sub(r"[\x00-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", text)
    return re.sub(r"\s+", " ", text).strip()[:limit]


def parse_name(text: str) -> str | None:
    text = clean(text, 120)
    text = re.sub(r"^(hi|hello|hey|salam|assalam o alaikum)[,!. ]+", "", text, flags=re.I)
    text = re.sub(r"^(my name is|my name's|i am|i'm|i’m|this is|it's|it’s|name is|mera naam|mera name|me llamo|je m'appelle|ich bin|میرا نام)\s+", "", text, flags=re.I)
    text = re.sub(r"\s+(hai|he|here|ہے)[.! ]*$", "", text, flags=re.I).strip(" .,!")
    letters = [c for c in text if c.isalpha()]
    if not 2 <= len(letters) or len(text) > 60 or len(text.split()) > 5:
        return None
    agreed = YES.match(text)
    if (agreed and agreed.end() == len(text)) or re.search(r"[^\w\s.'’\-]|\d|_", re.sub(r"[\u0300-\u036f\u0900-\u0dff\u0600-\u06ff]", "", text)):
        return None
    return text.title() if text.isascii() and text in (text.lower(), text.upper()) else text


PERSONAL = (phonenumbers.PhoneNumberType.MOBILE, phonenumbers.PhoneNumberType.FIXED_LINE,
            phonenumbers.PhoneNumberType.FIXED_LINE_OR_MOBILE, phonenumbers.PhoneNumberType.VOIP)


def parse_contact(text: str) -> dict:
    """Return any valid email and phone found in the text."""
    found = {}
    email = EMAIL.search(text)
    if email and ".." not in email.group():
        # An address cut out of a longer, broken one is not a match.
        before, after = text[:email.start()][-1:], text[email.end():][:1]
        if not re.match(r"[\w.@+-]", before) and not re.match(r"[\w@-]", after):
            found["email"] = email.group().lower()
    rest = text.replace(email.group(), " ") if email else text
    digits = re.search(r"\+?[\d(][\d\s().-]{5,22}\d", rest)
    if digits:
        for region in business.get("phone_regions") or ["US"]:
            try:
                number = phonenumbers.parse(digits.group(), region)
            except phonenumbers.NumberParseException:
                continue
            # Skip service numbers: 0300 1234567 is a UK helpline format but a Pakistani mobile.
            if phonenumbers.is_valid_number(number) and phonenumbers.number_type(number) in PERSONAL:
                found["phone"] = phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.INTERNATIONAL)
                break
    return found


def match_service(text: str) -> str | None:
    """Find a service from business.yaml by its name or its "also" words, allowing small typos."""
    text = clean(text, 300).lower()
    for service in business["services"]:
        if service["name"].lower() in text:
            return service["name"]
    words = re.findall(r"[^\W\d_]{4,}", text)
    best, best_score = None, 0.84
    for service in business["services"]:
        for key in map(str.lower, service.get("also", [])):
            if re.search(rf"\b{re.escape(key)}", text):
                return service["name"]
            for word in words:
                score = SequenceMatcher(None, key, word).ratio()
                if score > best_score:
                    best, best_score = service["name"], score
    return best


def closed_day(text: str) -> str | None:
    """A day the business is closed, when it is the only day mentioned."""
    text = text.lower()
    named = [day for day, words in DAYS.items() if any(w in text for w in words)]
    shut = [h["day"] for h in business["hours"] if str(h["time"]).lower() == "closed"]
    return named[0].capitalize() if len(named) == 1 and named[0].capitalize() in shut else None


# ---------- the steps ----------

class Reply:
    def __init__(self, text: str, quick: list[dict] | None = None, field: str = "", save: bool = False):
        self.text, self.quick, self.field, self.save = text, quick or [], field, save


def chips(*labels: str) -> list[dict]:
    return [{"label": label, "send": label} for label in labels]


def lead_chip(label: str) -> dict:
    return {"label": label, "action": "lead"}


def next_field(data: dict) -> str:
    if not data.get("name"):
        return "name"
    if not (data.get("email") or data.get("phone")):
        return "contact"
    return "service" if not data.get("service") else "time" if not data.get("time") else "consent"


async def ask(session, prefix: str = "") -> Reply:
    """Ask for the first missing detail."""
    t, data = await strings(session.lang), session.capture
    field = next_field(data)
    quick = []
    if field == "name":
        text = t["start"]
    elif field == "service":
        text = t["service"]
        if session.workspace == "default":
            names = [s["name"] for s in business["services"]]
            if session.topic in names:
                names.remove(session.topic)
                names.insert(0, session.topic)
            quick = chips(*names)
    elif field == "consent":
        contact = ", ".join(filter(None, (data.get("phone"), data.get("email"))))
        text = t["consent"].format(name=data["name"], contact=contact, service=data["service"],
                                   time=data["time"], business=session.business)
        quick = [{"label": t["yes"], "send": t["yes"], "action": "consent_yes"},
                 {"label": t["no"], "send": t["no"], "action": "consent_no"}]
    else:
        text = t[field].format(name=(data.get("name") or " ").split(" ")[0])
        if field == "time":
            quick = chips(t["any_time"])
    return Reply(f"{prefix}\n\n{text}" if prefix else text, quick, field)


async def begin(session, message: str = "") -> Reply:
    session.capture = {}
    if session.workspace == "default":
        service = match_service(message)
        if service:
            session.capture["service"] = service
    return await ask(session)


async def handle(session, message: str, action: str = "") -> Reply | None:
    """Process one answer. None means the visitor asked a question instead."""
    t, data = await strings(session.lang), session.capture
    field = next_field(data)

    async def again(key: str, **values) -> Reply:
        quick = (await ask(session)).quick
        return Reply(t[key].format(**values), quick, field)

    if CANCEL.match(message):
        session.capture = None
        return Reply(t["cancelled"])
    asks = bool(QUESTION.search(message.strip()))

    if field == "consent":
        # A button sends an action; typed answers are matched strictly.
        yes = action == "consent_yes" or (YES.match(message) and not NEGATED.search(message) and not asks)
        no = action == "consent_no" or (NO.match(message) and not asks)
        if yes and not no:
            return Reply(t["saved"].format(name=data["name"].split()[0], business=session.business), save=True)
        if no:
            session.capture = None
            return Reply(t["discarded"])
        change = parse_contact(message)
        if change:
            data.update(change)
            return await ask(session)
        return None if asks else await again("bad_consent")

    if field == "name":
        name = None if asks else parse_name(message)
        if name:
            data["name"] = name
            return await ask(session)
        return None if asks else await again("bad_name")

    if field == "contact":
        found = parse_contact(message)
        if found:
            data.update(found)
            return await ask(session)
        return None if asks else await again("bad_contact")

    if field == "service":
        known = match_service(message) if session.workspace == "default" else None
        if known and not (asks and len(message.split()) > 4):
            data["service"] = known
            return await ask(session)
        if asks:
            return None
        text = clean(message)
        if sum(c.isalpha() for c in text) < 3:
            return await again("bad_service")
        data["service"] = text
        return await ask(session)

    text = clean(message)
    if asks and not TIME.search(message):
        return None
    if session.workspace == "default" and closed_day(text):
        return await again("closed_day", day=closed_day(text))
    supported = session.lang in TEXT and session.lang != "ur"
    if len(text) < 2 or (supported and not TIME.search(text) and not data.get("time_retry")):
        data["time_retry"] = True
        return await again("bad_time")
    data["time"] = text
    return await ask(session)
