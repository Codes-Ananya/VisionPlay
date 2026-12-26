import json
import sqlite3


class Store:
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version > 2:
            self.db.close()
            raise sqlite3.DatabaseError("Database version is newer than VisionPlay")
        if version == 0:
            self.db.executescript("""
                BEGIN;
                CREATE TABLE IF NOT EXISTS profiles(name TEXT PRIMARY KEY);
                INSERT OR IGNORE INTO profiles VALUES ('Guest');
                CREATE TABLE IF NOT EXISTS preferences(
                    profile TEXT, key TEXT, value TEXT, PRIMARY KEY(profile, key));
                CREATE TABLE IF NOT EXISTS scores(
                    session TEXT, player INTEGER, profile TEXT, game TEXT, score INTEGER,
                    mode INTEGER, PRIMARY KEY(session, player));
                PRAGMA user_version=1;
                COMMIT;
            """)
        if version < 2:
            self.db.executescript("""
                BEGIN;
                CREATE TABLE IF NOT EXISTS fitness_sessions(
                    session TEXT PRIMARY KEY, profile TEXT NOT NULL,
                    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, summary TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS fitness_profile_date
                    ON fitness_sessions(profile, created);
                PRAGMA user_version=2;
                COMMIT;
            """)

    def save_fitness(self, session, profile, summary, scores):
        with self.db:
            self.db.execute(
                "INSERT OR IGNORE INTO fitness_sessions(session, profile, summary) VALUES (?, ?, ?)",
                (session, profile, json.dumps(summary)))
            self.save_round(session, profile, "pulse", scores)

    def fitness_history(self, profile, limit=12, offset=0):
        return [(created, json.loads(summary)) for created, summary in self.db.execute(
            "SELECT created, summary FROM fitness_sessions WHERE profile=? "
            "ORDER BY created DESC, rowid DESC LIMIT ? OFFSET ?", (profile, limit, offset))]

    def clear_fitness(self, profile):
        with self.db:
            self.db.execute("DELETE FROM fitness_sessions WHERE profile=?", (profile,))
            self.db.execute("DELETE FROM scores WHERE profile=? AND game='pulse'", (profile,))

    def profiles(self):
        return [r[0] for r in self.db.execute("SELECT name FROM profiles ORDER BY name")]

    def add_profile(self, name):
        with self.db:
            self.db.execute("INSERT OR IGNORE INTO profiles VALUES (?)", (name,))

    def get(self, profile, key, default):
        row = self.db.execute("SELECT value FROM preferences WHERE profile=? AND key=?",
                              (profile, key)).fetchone()
        if row:
            try:
                return json.loads(row[0])
            except ValueError:
                pass
        return default

    def put(self, profile, key, value):
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO preferences VALUES (?, ?, ?)",
                            (profile, key, json.dumps(value)))

    def save_round(self, session, profile, game, scores):
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO scores VALUES (?, ?, ?, ?, ?, ?)", [
                (session, player, profile if i == 0 else "Guest", game, score, len(scores))
                for i, (player, score) in enumerate(scores.items())
            ])

    def best(self, game):
        return self.db.execute(
            "SELECT profile, MAX(score) AS best FROM scores WHERE game=? "
            "GROUP BY profile ORDER BY best DESC, profile LIMIT 8", (game,)).fetchall()
