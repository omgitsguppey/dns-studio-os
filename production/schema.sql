PRAGMA journal_mode=WAL;
CREATE TABLE IF NOT EXISTS settings(singleton INTEGER PRIMARY KEY CHECK(singleton=1), halted INTEGER DEFAULT 0);
INSERT OR IGNORE INTO settings(singleton) VALUES(1);
CREATE TABLE IF NOT EXISTS spaces(
 id TEXT PRIMARY KEY, name TEXT COLLATE NOCASE UNIQUE, studio TEXT CHECK(studio in ('cinematic','influencer')),
 cap INTEGER NOT NULL DEFAULT 0 CHECK(cap = 0));
INSERT OR IGNORE INTO spaces(id,name,studio) VALUES
 ('dns','DNS','cinematic'),('profile1','Profile 1','influencer'),('profile2','Profile 2','influencer'),('profile3','Profile 3','influencer');
CREATE TABLE IF NOT EXISTS rights(
 id INTEGER PRIMARY KEY, space TEXT REFERENCES spaces, kind TEXT, evidence TEXT, created INTEGER);
CREATE TABLE IF NOT EXISTS assets(
 id TEXT PRIMARY KEY, space TEXT REFERENCES spaces, name TEXT, hash TEXT, kind TEXT, bytes INTEGER, created INTEGER, review TEXT DEFAULT 'pending',
 UNIQUE(space,hash,kind));
CREATE TABLE IF NOT EXISTS approvals(
 space TEXT REFERENCES spaces, workflow TEXT, revision TEXT, approved INTEGER, PRIMARY KEY(space,workflow));
CREATE TABLE IF NOT EXISTS jobs(
 id TEXT PRIMARY KEY, space TEXT REFERENCES spaces, workflow TEXT, revision TEXT, payload TEXT, fingerprint TEXT,
 due INTEGER, repeat_days INTEGER, wall TEXT, runtime INTEGER, provider TEXT CHECK(provider='local'),
 status TEXT, created INTEGER, started INTEGER, finished INTEGER, result TEXT, error TEXT, parent TEXT,
 request_key TEXT, UNIQUE(space,request_key), UNIQUE(parent));
CREATE UNIQUE INDEX IF NOT EXISTS single_active ON jobs(space,fingerprint) WHERE status IN ('queued','running');
CREATE INDEX IF NOT EXISTS queue ON jobs(status,due);
CREATE TABLE IF NOT EXISTS ledger(
 job TEXT PRIMARY KEY REFERENCES jobs, reserved INTEGER NOT NULL CHECK(reserved>=0), actual INTEGER CHECK(actual>=0), receipt TEXT UNIQUE);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, space TEXT, message TEXT, created INTEGER);
