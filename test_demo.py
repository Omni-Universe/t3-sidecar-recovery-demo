import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path

import demo


class RecoveryTests(unittest.TestCase):
    def test_scenario_matrix(self):
        expected = {
            "normal": (1, 1, "Eligible in simulation"),
            "lost-reply": (1, 1, "Human approval required"),
            "stale": (1, 0, "No current completion"),
            "cancelled": (1, 0, "No current completion"),
            "self-review": (1, 1, "Independent review required"),
            "wrong-build": (1, 1, "Approval does not match"),
            "failed-test": (1, 1, "Regression check failed"),
            "approved": (1, 1, "Eligible in simulation"),
            "unsafe-baseline": (2, 1, "Duplicate work detected")
        }
        self.assertEqual(set(demo.CASES), set(expected))
        for case, want in expected.items():
            with self.subTest(case=case):
                result = demo.run(case)
                self.assertEqual((result["jobs"], result["wakes"], result["decision"]), want)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "test.db"
        self.db = demo.connect(self.path)
        self.addCleanup(self.db.close)
        self.db.execute("INSERT INTO intent VALUES (?,?,'pending')", (demo.KEY, demo.DIGEST))
        demo.start_worker(self.db, demo.KEY)

    def test_concurrent_duplicate_delivery(self):
        def callback(_):
            with closing(demo.connect(self.path)) as db:
                return demo.complete(db, demo.KEY, demo.DIGEST)
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(callback, range(32))), 1)

    def test_no_reuse_with_different_payload(self):
        self.db.execute("UPDATE jobs SET result='{}'")
        with self.assertRaises(ValueError):
            demo.start_worker(self.db, demo.KEY)

    def test_changed_candidate(self):
        demo.complete(self.db, demo.KEY, demo.DIGEST)
        self.db.execute("UPDATE jobs SET result='{}'")
        self.assertEqual(self.review(), "Changed proposal")

    def review(self):
        return demo.gate(self.db, "reviewer", ("human", demo.DIGEST), True)

    def test_cancel_after_completion(self):
        demo.complete(self.db, demo.KEY, demo.DIGEST)
        self.db.execute("UPDATE intent SET status='cancelled'")
        self.assertEqual(self.review(), "No current completion")

    def test_malformed_proposal_is_held(self):
        demo.complete(self.db, demo.KEY, demo.DIGEST)
        self.db.execute("UPDATE jobs SET result='broken'")
        self.assertEqual(self.review(), "Invalid proposal")

    def test_parallel_dispatch_retries(self):
        def retry(_):
            with closing(demo.connect(self.path)) as db:
                demo.start_worker(db, demo.KEY)
        with ThreadPoolExecutor(max_workers=8) as pool:
            list(pool.map(retry, range(32)))
        self.assertEqual(self.db.execute("SELECT count(*) FROM jobs").fetchone()[0], 1)

    def test_wrong_task(self):
        self.assertEqual(demo.complete(self.db, "other", demo.DIGEST), 0)

    def test_wrong_approver(self):
        demo.complete(self.db, demo.KEY, demo.DIGEST)
        self.assertEqual(demo.gate(self.db, "reviewer", ("worker", demo.DIGEST), True),
                         "Approval does not match")


if __name__ == "__main__":
    unittest.main()
