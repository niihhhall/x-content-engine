"""Small fakes shared by tests: a database connection that records SQL."""


class FakeCursor:
    def __init__(self, row):
        self.row = row
        self.rowcount = 1

    def fetchone(self):
        return self.row


class FakeConn:
    """Records every execute; answers the few queries the code under test makes."""

    def __init__(self, existing_item=None, item_id=7, run_id=1):
        self.sql = []
        self.commits = 0
        self.rollbacks = 0
        self.existing_item = existing_item
        self.item_id = item_id
        self.run_id = run_id

    def execute(self, sql, params=()):
        self.sql.append((" ".join(sql.split()), params))
        s = " ".join(sql.split()).lower()
        if "insert into scrape_runs" in s:
            return FakeCursor((self.run_id,))
        if s.strip().startswith("select id from source_items"):
            return FakeCursor((self.existing_item,) if self.existing_item else None)
        if "insert into source_items" in s:
            return FakeCursor((self.item_id,) if self.item_id else None)
        return FakeCursor(None)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def statuses(self):
        """The status each scrape_runs UPDATE set, in order."""
        return [s.split("status='")[1].split("'")[0] for s, _ in self.sql
                if s.startswith("UPDATE scrape_runs") and "status='" in s]
