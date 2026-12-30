-- A private fixture, never a Django migration. One copy per empty lab database.
CREATE TABLE binding (
  tenant uuid PRIMARY KEY, generation int NOT NULL, revision int NOT NULL, host text NOT NULL, active boolean NOT NULL
);
CREATE TABLE intent (op text PRIMARY KEY, value text NOT NULL);
CREATE TABLE outbox (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  op text NOT NULL REFERENCES intent(op), lane text NOT NULL CHECK (lane IN ('mail','push','recovery','consent','timer')),
  tenant uuid NOT NULL, generation int NOT NULL, revision int NOT NULL,
  created timestamptz NOT NULL DEFAULT statement_timestamp(),
  due_at timestamptz NOT NULL DEFAULT statement_timestamp(), finished timestamptz,
  claim uuid, attempts int NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 3), worker text,
  checks int NOT NULL DEFAULT 0 CHECK (checks BETWEEN 0 AND 8),
  state text NOT NULL DEFAULT 'ready' CHECK (state IN ('ready','running','done','denied','dead','unknown')),
  UNIQUE(lane,op)
);
CREATE INDEX due ON outbox(lane,due_at,id) WHERE state IN ('ready','running');
CREATE TABLE receipt (
  lane text, op text, accepted timestamptz NOT NULL DEFAULT clock_timestamp(),
  PRIMARY KEY(lane,op), FOREIGN KEY(lane,op) REFERENCES outbox(lane,op)
);
ALTER TABLE outbox ENABLE ROW LEVEL SECURITY;
ALTER TABLE receipt ENABLE ROW LEVEL SECURITY;
CREATE TABLE heartbeat (
  lane text, worker text, checked timestamptz NOT NULL, PRIMARY KEY (lane,worker)
);
ALTER TABLE heartbeat ENABLE ROW LEVEL SECURITY;
