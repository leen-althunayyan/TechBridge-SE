-- TechBridge v1.0 schema (SDD Section 6). Applied automatically when PRAGMA user_version = 0.
-- 16 tables, 17 performance indexes, CHECK constraints and role-enforcement triggers.
-- Timestamps are TEXT 'YYYY-MM-DD HH:MM:SS' in Asia/Riyadh time (UTC+03:00).

PRAGMA foreign_keys = ON;

-- ------------------------------------------------------------------ users (M1)
CREATE TABLE IF NOT EXISTS users (
    user_id             INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name           TEXT    NOT NULL CHECK (length(full_name) BETWEEN 2 AND 100),
    email               TEXT    NOT NULL CHECK (email = lower(email)),
    username            TEXT    NOT NULL UNIQUE COLLATE NOCASE
                                CHECK (length(username) BETWEEN 3 AND 30),
    password_hash       TEXT    NOT NULL CHECK (length(password_hash) = 64),
    password_salt       TEXT    NOT NULL CHECK (length(password_salt) = 32),
    password_iterations INTEGER NOT NULL DEFAULT 210000 CHECK (password_iterations >= 100000),
    major               TEXT    NOT NULL,
    role                TEXT    NOT NULL CHECK (role IN ('producer', 'consumer')),
    bio                 TEXT    CHECK (bio IS NULL OR length(bio) <= 300),
    failed_login_count  INTEGER NOT NULL DEFAULT 0,
    locked_until        TEXT,
    created_at          TEXT    NOT NULL,
    last_login_at       TEXT,
    UNIQUE (email, role)
);

-- ------------------------------------------------------------------ courses (M2, M3)
CREATE TABLE IF NOT EXISTS courses (
    course_code TEXT PRIMARY KEY CHECK (course_code = upper(course_code)),
    course_name TEXT NOT NULL CHECK (length(course_name) BETWEEN 1 AND 150)
);

-- ------------------------------------------------------------------ resources (M2)
CREATE TABLE IF NOT EXISTS resources (
    resource_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    uploader_id     INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    course_code     TEXT    NOT NULL REFERENCES courses (course_code) ON DELETE RESTRICT,
    title           TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 150),
    instructor_name TEXT    NOT NULL CHECK (length(instructor_name) BETWEEN 1 AND 100),
    category        TEXT    NOT NULL CHECK (category IN ('Summary', 'Lecture Notes', 'Exam Revision',
                                                         'Lab Sheet', 'Reference Material', 'Other')),
    description     TEXT    CHECK (description IS NULL OR length(description) <= 1000),
    original_name   TEXT    NOT NULL,
    stored_name     TEXT    NOT NULL UNIQUE,
    file_type       TEXT    NOT NULL CHECK (file_type IN ('pdf', 'docx')),
    file_size_bytes INTEGER NOT NULL CHECK (file_size_bytes BETWEEN 1 AND 10485760),
    view_count      INTEGER NOT NULL DEFAULT 0,
    download_count  INTEGER NOT NULL DEFAULT 0,
    uploaded_at     TEXT    NOT NULL,
    updated_at      TEXT
);

-- ------------------------------------------------------------------ videos (M3)
CREATE TABLE IF NOT EXISTS videos (
    video_id     INTEGER PRIMARY KEY AUTOINCREMENT,
    producer_id  INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    title        TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 150),
    course_code  TEXT    NOT NULL REFERENCES courses (course_code) ON DELETE RESTRICT,
    topic        TEXT    NOT NULL CHECK (length(topic) BETWEEN 1 AND 100),
    description  TEXT    CHECK (description IS NULL OR length(description) <= 1000),
    original_url TEXT    NOT NULL CHECK (length(original_url) <= 500),
    platform     TEXT    NOT NULL CHECK (platform IN ('youtube', 'drive')),
    external_id  TEXT    NOT NULL,
    embed_url    TEXT    NOT NULL,
    view_count   INTEGER NOT NULL DEFAULT 0,
    added_at     TEXT    NOT NULL,
    updated_at   TEXT,
    UNIQUE (platform, external_id)
);

CREATE TABLE IF NOT EXISTS video_ratings (
    video_id    INTEGER NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    stars       INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    rated_at    TEXT    NOT NULL,
    PRIMARY KEY (video_id, consumer_id)
);

CREATE TABLE IF NOT EXISTS video_reactions (
    video_id      INTEGER NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    consumer_id   INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    reaction_type TEXT    NOT NULL CHECK (reaction_type IN ('like', 'dislike')),
    reacted_at    TEXT    NOT NULL,
    PRIMARY KEY (video_id, consumer_id)
);

CREATE TABLE IF NOT EXISTS video_comments (
    comment_id  INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id    INTEGER NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    body        TEXT    NOT NULL CHECK (length(body) BETWEEN 1 AND 500),
    created_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS video_reports (
    video_id    INTEGER NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    reason      TEXT    CHECK (reason IS NULL OR length(reason) <= 200),
    reported_at TEXT    NOT NULL,
    PRIMARY KEY (video_id, consumer_id)
);

CREATE TABLE IF NOT EXISTS follows (
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    producer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    followed_at TEXT    NOT NULL,
    PRIMARY KEY (consumer_id, producer_id)
);

-- ------------------------------------------------------------------ events (M4)
CREATE TABLE IF NOT EXISTS events (
    event_id         INTEGER PRIMARY KEY AUTOINCREMENT,
    creator_id       INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    title            TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 150),
    event_type       TEXT    NOT NULL CHECK (event_type IN ('Workshop', 'Hackathon', 'Deadline',
                                                            'Seminar', 'Other')),
    start_at         TEXT    NOT NULL,
    expires_at       TEXT    NOT NULL,
    venue            TEXT    CHECK (venue IS NULL OR length(venue) <= 200),
    online_url       TEXT    CHECK (online_url IS NULL OR online_url LIKE 'http://%'
                                    OR online_url LIKE 'https://%'),
    organiser        TEXT    NOT NULL CHECK (length(organiser) BETWEEN 1 AND 100),
    description      TEXT    NOT NULL CHECK (length(description) BETWEEN 1 AND 1000),
    registration_url TEXT    CHECK (registration_url IS NULL OR registration_url LIKE 'http://%'
                                    OR registration_url LIKE 'https://%'),
    view_count       INTEGER NOT NULL DEFAULT 0,
    created_at       TEXT    NOT NULL,
    updated_at       TEXT,
    CHECK (expires_at >= start_at),
    CHECK (event_type = 'Deadline' OR venue IS NOT NULL OR online_url IS NOT NULL)
);

-- ------------------------------------------------------------------ trainings (M5)
CREATE TABLE IF NOT EXISTS trainings (
    training_id          INTEGER PRIMARY KEY AUTOINCREMENT,
    creator_id           INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    company_name         TEXT    NOT NULL CHECK (length(company_name) BETWEEN 1 AND 100),
    title                TEXT    NOT NULL CHECK (length(title) BETWEEN 1 AND 150),
    specialisation       TEXT    NOT NULL CHECK (specialisation IN (
                             'Software Engineering', 'Cybersecurity',
                             'Artificial Intelligence & Data Science', 'Networks & Infrastructure',
                             'Information Systems', 'IT Support', 'Other')),
    training_type        TEXT    NOT NULL CHECK (training_type IN ('In-person', 'Remote')),
    city                 TEXT,
    duration             TEXT    NOT NULL CHECK (length(duration) BETWEEN 1 AND 50),
    application_deadline TEXT    NOT NULL,
    application_url      TEXT    NOT NULL CHECK (application_url LIKE 'http://%'
                                                 OR application_url LIKE 'https://%'),
    eligibility          TEXT    CHECK (eligibility IS NULL OR length(eligibility) <= 500),
    description          TEXT    NOT NULL CHECK (length(description) BETWEEN 1 AND 1000),
    view_count           INTEGER NOT NULL DEFAULT 0,
    created_at           TEXT    NOT NULL,
    updated_at           TEXT,
    CHECK (training_type = 'Remote' OR (city IS NOT NULL AND length(trim(city)) > 0))
);

-- ------------------------------------------------------------------ bookmarks (one table per type)
CREATE TABLE IF NOT EXISTS resource_bookmarks (
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    resource_id INTEGER NOT NULL REFERENCES resources (resource_id) ON DELETE CASCADE,
    created_at  TEXT    NOT NULL,
    PRIMARY KEY (consumer_id, resource_id)
);

CREATE TABLE IF NOT EXISTS video_bookmarks (
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    video_id    INTEGER NOT NULL REFERENCES videos (video_id) ON DELETE CASCADE,
    created_at  TEXT    NOT NULL,
    PRIMARY KEY (consumer_id, video_id)
);

CREATE TABLE IF NOT EXISTS event_bookmarks (
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    event_id    INTEGER NOT NULL REFERENCES events (event_id) ON DELETE CASCADE,
    created_at  TEXT    NOT NULL,
    PRIMARY KEY (consumer_id, event_id)
);

CREATE TABLE IF NOT EXISTS training_bookmarks (
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    training_id INTEGER NOT NULL REFERENCES trainings (training_id) ON DELETE CASCADE,
    created_at  TEXT    NOT NULL,
    PRIMARY KEY (consumer_id, training_id)
);

-- ------------------------------------------------------------------ activities (M6)
CREATE TABLE IF NOT EXISTS activities (
    activity_id INTEGER PRIMARY KEY AUTOINCREMENT,
    consumer_id INTEGER NOT NULL REFERENCES users (user_id) ON DELETE RESTRICT,
    action      TEXT    NOT NULL CHECK (action IN ('view', 'download', 'rate', 'react', 'comment',
                                                   'bookmark_add', 'bookmark_remove', 'follow',
                                                   'unfollow', 'report')),
    detail      TEXT    CHECK (detail IS NULL OR length(detail) <= 100),
    resource_id INTEGER REFERENCES resources (resource_id) ON DELETE CASCADE,
    video_id    INTEGER REFERENCES videos (video_id) ON DELETE CASCADE,
    event_id    INTEGER REFERENCES events (event_id) ON DELETE CASCADE,
    training_id INTEGER REFERENCES trainings (training_id) ON DELETE CASCADE,
    producer_id INTEGER REFERENCES users (user_id) ON DELETE CASCADE,
    occurred_at TEXT    NOT NULL,
    CHECK ((resource_id IS NOT NULL) + (video_id IS NOT NULL) + (event_id IS NOT NULL)
           + (training_id IS NOT NULL) + (producer_id IS NOT NULL) = 1)
);

-- ------------------------------------------------------------------ performance indexes (17)
CREATE INDEX IF NOT EXISTS ix_resources_course        ON resources (course_code);
CREATE INDEX IF NOT EXISTS ix_resources_instructor    ON resources (lower(instructor_name));
CREATE INDEX IF NOT EXISTS ix_resources_category      ON resources (category);
CREATE INDEX IF NOT EXISTS ix_resources_uploader      ON resources (uploader_id, uploaded_at);
CREATE INDEX IF NOT EXISTS ix_resources_uploaded      ON resources (uploaded_at);
CREATE INDEX IF NOT EXISTS ix_videos_course_topic     ON videos (course_code, topic);
CREATE INDEX IF NOT EXISTS ix_videos_producer         ON videos (producer_id);
CREATE INDEX IF NOT EXISTS ix_comments_video          ON video_comments (video_id, created_at);
CREATE INDEX IF NOT EXISTS ix_follows_producer        ON follows (producer_id);
CREATE INDEX IF NOT EXISTS ix_events_start            ON events (start_at);
CREATE INDEX IF NOT EXISTS ix_events_expires          ON events (expires_at);
CREATE INDEX IF NOT EXISTS ix_events_type_start       ON events (event_type, start_at);
CREATE INDEX IF NOT EXISTS ix_trainings_deadline      ON trainings (application_deadline);
CREATE INDEX IF NOT EXISTS ix_trainings_spec_type     ON trainings (specialisation, training_type);
CREATE INDEX IF NOT EXISTS ix_activities_consumer_time ON activities (consumer_id, occurred_at);
CREATE INDEX IF NOT EXISTS ix_events_creator          ON events (creator_id, start_at);
CREATE INDEX IF NOT EXISTS ix_trainings_creator       ON trainings (creator_id, application_deadline);

-- ------------------------------------------------------------------ role-enforcement triggers (BR-08)
-- Owners of content must be Producers.
CREATE TRIGGER IF NOT EXISTS trg_resources_owner_producer
BEFORE INSERT ON resources
WHEN (SELECT role FROM users WHERE user_id = NEW.uploader_id) IS NOT 'producer'
BEGIN SELECT RAISE(ABORT, 'Only Content Producers can upload resources'); END;

CREATE TRIGGER IF NOT EXISTS trg_videos_owner_producer
BEFORE INSERT ON videos
WHEN (SELECT role FROM users WHERE user_id = NEW.producer_id) IS NOT 'producer'
BEGIN SELECT RAISE(ABORT, 'Only Content Producers can add videos'); END;

CREATE TRIGGER IF NOT EXISTS trg_events_owner_producer
BEFORE INSERT ON events
WHEN (SELECT role FROM users WHERE user_id = NEW.creator_id) IS NOT 'producer'
BEGIN SELECT RAISE(ABORT, 'Only Content Producers can create events'); END;

CREATE TRIGGER IF NOT EXISTS trg_trainings_owner_producer
BEFORE INSERT ON trainings
WHEN (SELECT role FROM users WHERE user_id = NEW.creator_id) IS NOT 'producer'
BEGIN SELECT RAISE(ABORT, 'Only Content Producers can add training entries'); END;

-- Engagement actors must be Consumers.
CREATE TRIGGER IF NOT EXISTS trg_video_ratings_actor_consumer
BEFORE INSERT ON video_ratings
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can rate videos'); END;

CREATE TRIGGER IF NOT EXISTS trg_video_reactions_actor_consumer
BEFORE INSERT ON video_reactions
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can react to videos'); END;

CREATE TRIGGER IF NOT EXISTS trg_video_comments_actor_consumer
BEFORE INSERT ON video_comments
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can comment'); END;

CREATE TRIGGER IF NOT EXISTS trg_video_reports_actor_consumer
BEFORE INSERT ON video_reports
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can report videos'); END;

CREATE TRIGGER IF NOT EXISTS trg_follows_actor_consumer
BEFORE INSERT ON follows
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can follow'); END;

CREATE TRIGGER IF NOT EXISTS trg_follows_target_producer
BEFORE INSERT ON follows
WHEN (SELECT role FROM users WHERE user_id = NEW.producer_id) IS NOT 'producer'
BEGIN SELECT RAISE(ABORT, 'Only Content Producers can be followed'); END;

CREATE TRIGGER IF NOT EXISTS trg_resource_bookmarks_actor_consumer
BEFORE INSERT ON resource_bookmarks
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can bookmark'); END;

CREATE TRIGGER IF NOT EXISTS trg_video_bookmarks_actor_consumer
BEFORE INSERT ON video_bookmarks
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can bookmark'); END;

CREATE TRIGGER IF NOT EXISTS trg_event_bookmarks_actor_consumer
BEFORE INSERT ON event_bookmarks
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can bookmark'); END;

CREATE TRIGGER IF NOT EXISTS trg_training_bookmarks_actor_consumer
BEFORE INSERT ON training_bookmarks
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Only Content Consumers can bookmark'); END;

CREATE TRIGGER IF NOT EXISTS trg_activities_actor_consumer
BEFORE INSERT ON activities
WHEN (SELECT role FROM users WHERE user_id = NEW.consumer_id) IS NOT 'consumer'
BEGIN SELECT RAISE(ABORT, 'Activity history is recorded for Content Consumers only'); END;

-- Username, email and role can never change (BR-01, FR-M1-21).
CREATE TRIGGER IF NOT EXISTS trg_users_immutable
BEFORE UPDATE OF username, email, role ON users
WHEN NEW.username IS NOT OLD.username OR NEW.email IS NOT OLD.email OR NEW.role IS NOT OLD.role
BEGIN SELECT RAISE(ABORT, 'Username, email and role cannot be changed'); END;

PRAGMA user_version = 1;
