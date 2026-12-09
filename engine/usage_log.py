"""Anonymous usage records in SQLite: what students asked, what the check found, what they learned.

Every problem started is recorded (the first page says so). No name, student number or IP is
stored; the group code is "<school> <department>", both picked from data/schools.yaml and required
before a problem starts (older records may have a free-typed class code or none). student_token is
a random id made when the app is opened, so one visit's problems can be counted as one person.

Tables (one row per …):
  sessions        problem a student worked on (bank problem or pasted text)
  session_nodes   node the problem needs (its skills plus all prerequisites)
  answers         probe question answered, in the check or the learning phase
  gaps            gap the check found: role 'root' (the cause) or 'affected' (explained by a root)
  outcomes        node taught: 'learned', 'skipped' (known after learning its root) or 'needs_practice'
  mastery         practice round of a taught node: decision A / B / C, tier-3 score, why question

The database path comes from $CALCULUS_USAGE_DB, else records/usage.sqlite3.
"""
import hashlib
import os
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

import yaml

DEFAULT_DB = Path(__file__).resolve().parent.parent / "records" / "usage.sqlite3"
SCHOOLS_FILE = Path(__file__).resolve().parent.parent / "data" / "schools.yaml"
STAGES = ["map", "check", "plan", "learn", "solve"]  # in flow order; stage_reached is the furthest

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id            TEXT PRIMARY KEY,
    started_at    TEXT NOT NULL,
    finished_at   TEXT,
    group_code    TEXT NOT NULL DEFAULT '',
    student_token TEXT NOT NULL DEFAULT '',   -- random per app visit, not linked to any identity
    source        TEXT NOT NULL CHECK (source IN ('bank', 'pasted')),
    target_id     TEXT,             -- bank problem id; NULL for pasted text
    section       TEXT,
    problem_text  TEXT,             -- pasted text only (a math problem, as typed)
    problem_hash  TEXT NOT NULL,    -- groups repeats of the same problem
    stage_reached TEXT NOT NULL DEFAULT 'map'
);
CREATE TABLE IF NOT EXISTS session_nodes (
    session_id TEXT NOT NULL REFERENCES sessions(id),
    node       TEXT NOT NULL,
    direct     INTEGER NOT NULL,    -- 1 = used by a solution step, 0 = prerequisite only
    PRIMARY KEY (session_id, node)
);
CREATE TABLE IF NOT EXISTS answers (
    session_id  TEXT NOT NULL REFERENCES sessions(id),
    seq         INTEGER NOT NULL,
    phase       TEXT NOT NULL CHECK (phase IN ('check', 'learn')),
    item_id     TEXT NOT NULL,
    node        TEXT NOT NULL,
    kind        TEXT NOT NULL,
    choice      TEXT NOT NULL,   -- letter in the data file (options are shown shuffled)
    correct     INTEGER NOT NULL,
    answered_at TEXT NOT NULL,
    PRIMARY KEY (session_id, seq)
);
CREATE TABLE IF NOT EXISTS gaps (
    session_id TEXT NOT NULL REFERENCES sessions(id),
    node       TEXT NOT NULL,
    role       TEXT NOT NULL CHECK (role IN ('root', 'affected')),
    gap_type   TEXT NOT NULL DEFAULT '?',   -- B / C / ? (root gaps only)
    PRIMARY KEY (session_id, node)
);
CREATE TABLE IF NOT EXISTS mastery (
    session_id  TEXT NOT NULL REFERENCES sessions(id),
    node        TEXT NOT NULL,
    round       INTEGER NOT NULL,
    decision    TEXT NOT NULL CHECK (decision IN ('A', 'B', 'C')),
    tier3_right INTEGER NOT NULL,   -- right answers among this round's tier-3 items
    tier3_total INTEGER NOT NULL,
    why_right   INTEGER NOT NULL,   -- the 「為什麼這樣做」 question
    PRIMARY KEY (session_id, node, round)
);
CREATE TABLE IF NOT EXISTS outcomes (
    session_id TEXT NOT NULL REFERENCES sessions(id),
    node       TEXT NOT NULL,
    outcome    TEXT NOT NULL CHECK (outcome IN ('learned', 'skipped', 'needs_practice')),
    PRIMARY KEY (session_id, node)
);
"""


def db_path():
    return Path(os.environ.get("CALCULUS_USAGE_DB") or DEFAULT_DB)


def connect(path=None):
    path = Path(path or db_path())
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    return con


def now():
    return datetime.now().isoformat(timespec="seconds")


def load_schools(path=SCHOOLS_FILE):
    """(schools, departments) for the first page's dropdowns; every school shares one department list."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return data["schools"], data["departments"]


def group_code(school, department):
    """The group a record is counted in: '國立臺北科技大學 資訊工程系', or '' until both are picked."""
    return f"{school} {department}" if school and department else ""


def normalize_group(code):
    """'nycu 微甲 a ' -> 'NYCU 微甲 A': the same class typed twice should land in one group."""
    return " ".join((code or "").split()).upper()


def problem_hash(target_id=None, text=None):
    key = f"bank:{target_id}" if target_id else "pasted:" + "".join((text or "").split()).lower()
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


class UsageLog:
    """Writes one student's session. Every method is a no-op after a database error, so a
    broken log never breaks the app (the error is kept in .error)."""

    def __init__(self, path=None, clock=now):
        self.path = path
        self.clock = clock
        self.session_id = None
        self.seq = 0
        self.error = None

    def _run(self, fn):
        if self.error is not None:
            return
        try:
            with connect(self.path) as con:
                fn(con)
        except sqlite3.Error as e:
            self.error = e

    def start(self, bank, target, group_code="", source="bank", text=None, required=None,
              student_token=""):
        """Open a session for a target problem. `required` is (nodes, skills) from required_nodes."""
        self.session_id = uuid.uuid4().hex
        target_id = target["id"] if source == "bank" else None
        nodes, skills = required

        def write(con):
            con.execute(
                "INSERT INTO sessions (id, started_at, group_code, student_token, source, target_id,"
                " section, problem_text, problem_hash) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (self.session_id, self.clock(), normalize_group(group_code), student_token, source,
                 target_id,
                 target.get("section"), text if source == "pasted" else None,
                 problem_hash(target_id, text)))
            con.executemany("INSERT INTO session_nodes VALUES (?, ?, ?)",
                            [(self.session_id, n, int(n in skills)) for n in sorted(nodes)])
        self._run(write)
        return self.session_id

    def stage(self, stage):
        """Record that the student reached a stage (only moves forward)."""
        if self.session_id is None or stage not in STAGES:
            return

        def write(con):
            (current,) = con.execute("SELECT stage_reached FROM sessions WHERE id = ?",
                                     (self.session_id,)).fetchone()
            if STAGES.index(stage) > STAGES.index(current):
                con.execute("UPDATE sessions SET stage_reached = ? WHERE id = ?",
                            (stage, self.session_id))
        self._run(write)

    def answer(self, phase, item, choice):
        if self.session_id is None:
            return
        self.seq += 1
        seq = self.seq
        self._run(lambda con: con.execute(
            "INSERT INTO answers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (self.session_id, seq, phase, item["id"], item["node"], item["kind"],
             item.get("original", {}).get(choice, choice),   # the letter in the data file
             int(choice == item["answer"]), self.clock())))

    def diagnosis(self, session):
        """Store the gaps a finished DiagnosisSession found."""
        if self.session_id is None:
            return
        result = session.result()
        roots = {g.node: g.kind for g in result.gaps}
        rows = [(self.session_id, n, "root" if n in roots else "affected", roots.get(n, "?"))
                for n, s in session.status.items() if s == "gap"]
        self._run(lambda con: con.executemany(
            "INSERT OR REPLACE INTO gaps VALUES (?, ?, ?, ?)", rows))

    def finish(self, learning=None):
        """Store what a LearningSession achieved (if any) and close the session."""
        if self.session_id is None:
            return
        rows, rounds = [], []
        if learning is not None:
            rows = ([(self.session_id, n, "learned") for n in learning.learned]
                    + [(self.session_id, n, "skipped") for n in learning.skipped]
                    + [(self.session_id, n, "needs_practice") for n in learning.needs_practice])
            rounds = [(self.session_id, r["node"], r["round"], r["decision"], r["tier3_right"],
                       r["tier3_total"], int(r["why_right"])) for r in getattr(learning, "rounds", [])]

        def write(con):
            con.executemany("INSERT OR REPLACE INTO outcomes VALUES (?, ?, ?)", rows)
            con.executemany("INSERT OR REPLACE INTO mastery VALUES (?, ?, ?, ?, ?, ?, ?)", rounds)
            con.execute("UPDATE sessions SET finished_at = ?, stage_reached = 'solve' WHERE id = ?",
                        (self.clock(), self.session_id))
        self._run(write)
