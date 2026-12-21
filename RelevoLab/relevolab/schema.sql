CREATE TABLE IF NOT EXISTS users (
    username TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    role TEXT NOT NULL CHECK (role IN ('reporter', 'coordinator')),
    password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rooms (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    capacity INTEGER NOT NULL CHECK (capacity > 0),
    backup INTEGER NOT NULL CHECK (backup IN (0, 1))
);
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    room_id TEXT NOT NULL REFERENCES rooms(id),
    starts INTEGER NOT NULL,
    ends INTEGER NOT NULL CHECK (ends > starts),
    attendees INTEGER NOT NULL CHECK (attendees > 0)
);
CREATE TABLE IF NOT EXISTS room_blocks (
    id INTEGER PRIMARY KEY,
    room_id TEXT NOT NULL REFERENCES rooms(id),
    starts INTEGER NOT NULL,
    ends INTEGER NOT NULL CHECK (ends > starts)
);
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    reporter TEXT NOT NULL REFERENCES users(username),
    category TEXT NOT NULL CHECK (category IN ('room', 'stations')),
    affected INTEGER NOT NULL CHECK (
        (category = 'room' AND affected = 0) OR (category = 'stations' AND affected > 0)
    ),
    description TEXT NOT NULL CHECK (length(description) BETWEEN 12 AND 500),
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new', 'review', 'resolved')),
    resolution TEXT CHECK (resolution IN ('restored', 'relocated', 'postponed')),
    created INTEGER NOT NULL,
    CHECK ((status = 'resolved') = (resolution IS NOT NULL))
);
CREATE UNIQUE INDEX IF NOT EXISTS one_active_incident ON incidents(session_id)
    WHERE status != 'resolved';
CREATE TABLE IF NOT EXISTS reservations (
    incident_id INTEGER PRIMARY KEY REFERENCES incidents(id),
    room_id TEXT NOT NULL REFERENCES rooms(id),
    starts INTEGER NOT NULL,
    ends INTEGER NOT NULL CHECK (ends > starts)
);
CREATE INDEX IF NOT EXISTS reservations_window ON reservations(room_id, starts, ends);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY,
    incident_id INTEGER NOT NULL REFERENCES incidents(id),
    actor TEXT NOT NULL REFERENCES users(username),
    kind TEXT NOT NULL CHECK (kind IN ('reported', 'reviewed', 'reserved', 'resolved')),
    detail TEXT NOT NULL,
    happened INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS events_incident ON events(incident_id, id);
