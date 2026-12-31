CREATE TABLE IF NOT EXISTS checks (
  scheduled INTEGER PRIMARY KEY,
  observed INTEGER NOT NULL,
  outcome TEXT NOT NULL CHECK(outcome IN ('disconnected','failed','clear','unexpected')),
  unexpected INTEGER
);
