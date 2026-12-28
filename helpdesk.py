"""The helpdesk itself: plain Python and SQLite, with no MCP code in it."""
import re
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone

PRIORITIES = ("low", "normal", "high", "urgent")
STATUSES = ("open", "in_progress", "escalated", "resolved")

ONBOARDING_STEPS = [
    "Create user account and email",
    "Add to the right groups and apps",
    "Turn on multi-factor authentication",
    "Hand over laptop and test sign-in",
    "Run the IT orientation",
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS tickets (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, requester TEXT NOT NULL,
    priority TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'open', created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY, ticket_id INTEGER NOT NULL REFERENCES tickets(id),
    text TEXT NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS laptops (
    tag TEXT PRIMARY KEY, model TEXT NOT NULL, assigned_to TEXT);
CREATE TABLE IF NOT EXISTS articles (
    id INTEGER PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL);
"""

SAMPLE_LAPTOPS = [
    ("LT-001", "MacBook Air 13"), ("LT-002", "MacBook Pro 14"), ("LT-003", "ThinkPad T14"),
]
SAMPLE_ARTICLES = [
    ("Wi-Fi drops on a Mac", "Forget the network, renew the DHCP lease, then rejoin. "
     "If it still drops, test another network to rule out the laptop."),
    ("Reset multi-factor authentication", "Confirm who the person is first. Remove the old "
     "device in the admin console, then ask them to enrol the new one."),
    ("No sound in a meeting room", "Check the room device is selected as speaker and "
     "microphone in the call, then restart the room system."),
]

# Different ways to say the same thing, each turned into one word before searching.
SYNONYMS = {
    r"\bwi[\s-]?fi\b": "wifi",
    r"\b(multi|two|2)[\s-]?factor\b|\b2fa\b": "mfa",
}
FILLER_WORDS = set(
    "a an and are as at be but by can cant do does doesnt dont for from has have how i if in is it "
    "its me my no not of on or our please so that the their them then there they this to was we "
    "what when who why will with wont you your".split())


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def required(value, name):
    """Return the text without stray spaces, or refuse it if nothing is left."""
    value = value.strip()
    if not value:
        raise ValueError(f"{name} cannot be blank")
    return value


def search_words(text):
    """Return the words worth searching for, ignoring punctuation, filler and plurals."""
    text = re.sub(r"['\u2019]", "", text.lower())
    for pattern, word in SYNONYMS.items():
        text = re.sub(pattern, word, text)
    words = set(re.findall(r"\w+", text)) - FILLER_WORDS
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in words}


class Helpdesk:
    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        # The MCP server runs tools in several threads, which all share this connection.
        self.lock = threading.RLock()
        self.db.executescript(SCHEMA)
        with self._transaction():
            if not self._rows("SELECT 1 FROM laptops LIMIT 1"):
                self.db.executemany("INSERT INTO laptops (tag, model) VALUES (?, ?)", SAMPLE_LAPTOPS)
                self.db.executemany("INSERT INTO articles (title, body) VALUES (?, ?)", SAMPLE_ARTICLES)

    @contextmanager
    def _transaction(self):
        """Save everything in the block, or nothing. Inside another transaction, join it."""
        with self.lock:
            if self.db.in_transaction:
                yield
            else:
                with self.db:
                    self.db.execute("BEGIN IMMEDIATE")
                    yield

    def _rows(self, sql, args=()):
        with self.lock:
            return [dict(r) for r in self.db.execute(sql, args)]

    def create_ticket(self, title, requester, priority="normal"):
        if priority not in PRIORITIES:
            raise ValueError(f"priority must be one of {', '.join(PRIORITIES)}")
        title, requester = required(title, "title"), required(requester, "requester")
        with self._transaction():
            cur = self.db.execute(
                "INSERT INTO tickets (title, requester, priority, created) VALUES (?, ?, ?, ?)",
                (title, requester, priority, now()))
            return self.get_ticket(cur.lastrowid)

    def get_ticket(self, ticket_id):
        found = self._rows("SELECT * FROM tickets WHERE id = ?", (ticket_id,))
        if not found:
            raise ValueError(f"There is no ticket {ticket_id}")
        notes = self._rows("SELECT text, created FROM notes WHERE ticket_id = ? ORDER BY id",
                           (ticket_id,))
        return {**found[0], "notes": notes}

    def list_tickets(self, status=None):
        if status and status not in STATUSES:
            raise ValueError(f"status must be one of {', '.join(STATUSES)}")
        where, args = ("status = ?", (status,)) if status else ("status != 'resolved'", ())
        return self._rows(
            f"""SELECT * FROM tickets WHERE {where} ORDER BY CASE priority
                WHEN 'urgent' THEN 0 WHEN 'high' THEN 1 WHEN 'normal' THEN 2 ELSE 3 END, id""", args)

    def update_ticket(self, ticket_id, status, note):
        if status not in STATUSES:
            raise ValueError(f"status must be one of {', '.join(STATUSES)}")
        if not note.strip():
            raise ValueError("Every status change needs a note saying what was done")
        with self._transaction():
            self.get_ticket(ticket_id)
            self.db.execute("UPDATE tickets SET status = ? WHERE id = ?", (status, ticket_id))
            self.db.execute("INSERT INTO notes (ticket_id, text, created) VALUES (?, ?, ?)",
                            (ticket_id, note.strip(), now()))
            return self.get_ticket(ticket_id)

    def search_articles(self, query):
        """Return articles matching any word of the query, best match first."""
        words = search_words(required(query, "query"))
        scored = []
        for a in self._rows("SELECT * FROM articles"):
            score = len(words & search_words(f"{a['title']} {a['body']}"))
            if score:
                scored.append((score, a))
        return [a for _, a in sorted(scored, key=lambda pair: -pair[0])]

    def list_laptops(self, only_free=False):
        extra = " WHERE assigned_to IS NULL" if only_free else ""
        return self._rows(f"SELECT * FROM laptops{extra} ORDER BY tag")

    def assign_laptop(self, tag, person):
        tag, person = required(tag, "laptop_tag"), required(person, "person")
        with self._transaction():
            found = self._rows("SELECT * FROM laptops WHERE tag = ? COLLATE NOCASE", (tag,))
            if not found:
                raise ValueError(f"There is no laptop {tag}")
            laptop = found[0]
            if laptop["assigned_to"] is not None:
                raise ValueError(
                    f"Laptop {laptop['tag']} is already assigned to {laptop['assigned_to']}")
            self.db.execute("UPDATE laptops SET assigned_to = ? WHERE tag = ?",
                            (person, laptop["tag"]))
            return {**laptop, "assigned_to": person}

    def onboard(self, person, laptop_tag):
        """Assign the laptop and open the tickets together: if any part fails, nothing is saved."""
        person = required(person, "person")
        with self._transaction():
            laptop = self.assign_laptop(laptop_tag, person)
            tickets = [self.create_ticket(f"{step} ({person})", person) for step in ONBOARDING_STEPS]
            return {"laptop": laptop, "tickets": tickets}
