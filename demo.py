"""Offline reconstruction of one T3 Code + sidecar failure boundary. Python 3.10+."""
import argparse
import hashlib
import json
import sqlite3
import subprocess
import sys
import tempfile
from pathlib import Path

# Closed set of synthetic inputs. No OS, network or deployment tool is exposed.
BASE = {"replicas": 2, "zone": "lab"}
CANDIDATE = {**BASE, "replicas": 3}
KEY = "lab/repair-07/revision-1"
DIGEST = hashlib.sha256(json.dumps(CANDIDATE, sort_keys=True).encode()).hexdigest()
CASES = ("lost-reply", "normal", "stale", "cancelled", "self-review",
         "wrong-build", "failed-test", "approved", "unsafe-baseline")


def connect(path):
    db = sqlite3.connect(path, timeout=10, isolation_level=None)
    db.executescript("""
    CREATE TABLE IF NOT EXISTS intent(id TEXT PRIMARY KEY, digest TEXT, status TEXT);
    CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY, digest TEXT, result TEXT);
    CREATE TABLE IF NOT EXISTS wakes(id TEXT PRIMARY KEY, digest TEXT);
    CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY, actor TEXT, detail TEXT);
    """)
    return db


def record(db, actor, detail):
    db.execute("INSERT INTO events(actor,detail) VALUES (?,?)", (actor, detail))


def start_worker(db, key):
    # The receiver owns the deduplication key. A sender journal alone is insufficient.
    state = db.execute("SELECT digest,status FROM intent WHERE id=?", (KEY,)).fetchone()
    if state != (DIGEST, "pending"):
        raise ValueError("Inactive intent")
    result = json.dumps(CANDIDATE, sort_keys=True)
    inserted = db.execute("INSERT OR IGNORE INTO jobs VALUES (?,?,?)",
                          (key, DIGEST, result)).rowcount
    if db.execute("SELECT digest,result FROM jobs WHERE id=?", (key,)).fetchone() != (DIGEST, result):
        raise ValueError("Conflicting payload")
    record(db, "Worker", "Stored a proposed change from two replicas to three." if inserted
           else "Recognised the original dispatch ID. Returned the existing proposal.")


def first_process(path):
    # SQLite autocommit makes this boundary durable before the child exits.
    db = connect(path)
    start_worker(db, KEY)
    record(db, "Fault", "Worker committed. Process stopped before returning the reply.")
    db.close()
    sys.exit(73)


def complete(db, key, digest):
    # One atomic admission. An old callback cannot re-open a cancelled task.
    changed = db.execute("""
        INSERT OR IGNORE INTO wakes
        SELECT i.id,i.digest FROM intent i JOIN jobs j ON i.id=j.id AND i.digest=j.digest
        WHERE i.id=? AND i.digest=? AND i.status='pending'
    """, (key, digest)).rowcount
    record(db, "Lead", "Recorded one request to resume the lead." if changed
           else "Ignored duplicate, cancelled or mismatched completion.")
    return changed


def gate(db, reviewer, approval, tests_pass):
    # Caller identities are fixtures. No actual authentication or deployment.
    row = db.execute("""SELECT j.result FROM jobs j JOIN wakes w
        ON j.id=w.id AND j.digest=w.digest JOIN intent i ON i.id=j.id
        WHERE i.status='pending' AND i.id=? AND i.digest=? AND j.digest=?""",
                     (KEY, DIGEST, DIGEST)).fetchone()
    if not row:
        return "No current completion"
    if reviewer != "reviewer":
        return "Independent review required"
    try:
        proposal = json.loads(row[0])
    except (TypeError, ValueError):
        return "Invalid proposal"
    if hashlib.sha256(row[0].encode()).hexdigest() != DIGEST or proposal != CANDIDATE:
        return "Changed proposal"
    if not tests_pass:
        return "Regression check failed"
    record(db, "Reviewer", "Verified the exact proposal. Zone unchanged. Replica limit respected.")
    if approval is None:
        return "Human approval required"
    if approval != ("human", DIGEST):
        return "Approval does not match"
    return "Eligible in simulation"


def run(case):
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "journal.sqlite"
        db = connect(path)
        try:
            db.execute("INSERT INTO intent VALUES (?,?,'pending')", (KEY, DIGEST))
            record(db, "Lead", "Recorded a bounded repair request for a simulated service.")
            if case in ("lost-reply", "unsafe-baseline", "approved"):
                db.close()
                child = subprocess.run(
                    [sys.executable, "-c",
                     "import sys; from demo import first_process; first_process(sys.argv[1])",
                     str(path)],
                    cwd=Path(__file__).resolve().parent, timeout=10,
                )
                if child.returncode != 73:
                    raise RuntimeError("Expected a controlled exit after commit")
                db = connect(path)
                key = db.execute("SELECT id FROM intent").fetchone()[0]
                if case == "unsafe-baseline":
                    key += "-retry"
                    record(db, "Restart", "Control experiment. Retried with a fresh ID.")
                else:
                    record(db, "Restart", "Reopened the journal and reused the original dispatch ID.")
                start_worker(db, key)
            else:
                start_worker(db, KEY)
            if case == "cancelled":
                db.execute("UPDATE intent SET status='cancelled'")
                record(db, "Operator", "Cancelled the task before the callback arrived.")
            digest = "previous" if case == "stale" else DIGEST
            if case == "stale":
                record(db, "Fault", "Delivered an obsolete revision twice.")
            for _ in range(2):
                complete(db, KEY, digest)
            approval = None if case == "lost-reply" else ("human", DIGEST)
            if case == "wrong-build":
                approval = ("human", "previous")
            if approval:
                record(db, "Fixture", "Simulated approval for " +
                       ("another build." if case == "wrong-build" else "this build."))
            jobs = db.execute("SELECT count(*) FROM jobs").fetchone()[0]
            wakes = db.execute("SELECT count(*) FROM wakes").fetchone()[0]
            decision = "Duplicate work detected" if jobs != 1 else gate(
                db, "worker" if case == "self-review" else "reviewer", approval, case != "failed-test")
            record(db, "Decision", decision + ". No infrastructure changes executed.")
            return dict(case=case, jobs=jobs, wakes=wakes, decision=decision,
                        events=db.execute("SELECT actor,detail FROM events ORDER BY seq").fetchall())
        finally:
            db.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES + ("all",), nargs="?", default="lost-reply")
    args = parser.parse_args()
    print(json.dumps([run(c) for c in (CASES if args.case == "all" else [args.case])], indent=2))
