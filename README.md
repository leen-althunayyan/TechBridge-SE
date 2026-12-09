# TechBridge v1.0 — Academic Hub for Technology Students

**CSC 305 – Software Engineering · CCSIT, Imam Abdulrahman Bin Faisal University · Semester 1, 2026/2027**

TechBridge is a free, community-driven web application for technology students. It brings together:

- study summaries and free resources;
- educational videos;
- academic events;
- field-training opportunities.

Students use it in one of two roles:

- **Content Producers** publish content and see analytics on it.
- **Content Consumers** browse, rate, comment, follow and bookmark.

The implementation follows the team's approved **SRS**, **SDD** and **STS**: it has 110 functional requirements, 21 screens and 16 database tables, and its automated tests are traced to the STS test-case IDs.

> **Tech stack:** Python 3.11+ · Streamlit · SQLite 3 (`sqlite3`) · Pandas · python-docx.
> No AI/ML libraries, no external datasets and no cloud database are used.

---

## Features (modules M1–M6)

| Module | Producer | Consumer |
|---|---|---|
| **M1 Authentication & Roles** | Register, log in, profile, change password | Same |
| **M2 Summaries & Resources** | Upload PDF/DOCX (≤ 10 MB) with metadata; edit, replace or delete own files | Search, filter, preview, download, bookmark |
| **M3 Video Hub** | Add, edit or delete own YouTube / Google Drive links | Watch, rate 1–5, like/dislike, comment, follow, bookmark, report broken link |
| **M4 Events Schedule** | Create, edit or delete own events | List and monthly calendar views, filters, bookmark |
| **M5 Training Directory** | Add, edit or delete own opportunities | Search, filter, Apply (opens the company site), bookmark |
| **M6 Dashboards** | Nine metrics, top-10 views chart, monthly chart, sortable content table (Active / Expired / Closed), broken-link reports | In this order: **1)** followed creators (Profile, Unfollow) · **2)** bookmarks by type + likes & dislikes · **3)** history of recent activity |

**Business rules enforced in code and in the database**

- **BR-01, BR-09: one role per account.** The same email may hold one Producer account and one Consumer account. To switch roles, log out and log in with the other account.
- **BR-02: Guests.** A visitor who is not logged in sees only the Landing, Login and Registration pages.
- **BR-03: ownership.** Users edit or delete only what they created.
- **BR-04, BR-05: video engagement.** Each Consumer has one rating per video, and like and dislike are mutually exclusive.
- **BR-06, BR-07: expiry.** Expired events and closed training entries are hidden, using **Asia/Riyadh (UTC+03:00)** time. They stay in the database, labelled *Expired* or *Closed*, for their creator and for Consumers who bookmarked them.
- **BR-08: role separation.** Only Producers create content and see analytics. Only Consumers engage and have a Consumer dashboard. This is enforced by service checks **and** SQLite triggers.

**Uploads keep their original format**

- PDF and DOCX files are stored **byte-for-byte unchanged** under random UUID names in a private folder. Downloads are identical to the original (same SHA-256).
- A PDF is previewed **visually from the original file** with `st.pdf`. It is never flattened into text.
- A DOCX preview shows its paragraphs (FR-M2-13).

**Deleting content**

- After a confirmation dialog, deleting an item also removes everything that depends on it:
  - **Resources:** bookmarks, related activities and the stored file.
  - **Videos:** ratings, reactions, comments, reports and bookmarks.
  - **Events and training entries:** bookmarks.
- Consumers can delete their own comments.

---

## Architecture (SDD Section 4)

The application uses a closed three-layer architecture. Each layer only calls the layer below it.

| Layer | Folders | Rules (checked by `tests/unit/test_architecture.py`) |
|---|---|---|
| Presentation | `app.py`, `pages/`, `ui/` | Streamlit widgets only; **no SQL and no `sqlite3` or `data` imports**; no `unsafe_allow_html` |
| Business logic | `services/`, `core/` | Validation, RBAC, ownership, expiry rules, hashing and analytics; **never builds SQL** |
| Data access | `data/` | `DatabaseGateway` (the only place connections are opened) and repositories that use **`?` placeholders only** |

```
techbridge/
├── app.py                   # router: session refresh → header + role menu → page
├── config.py                # every limit, list, path and timeout (defined once)
├── core/                    # session.py, guards.py, security.py, validators.py, timeutil.py, errors.py
├── services/                # auth, resource, video, engagement, video_link, event, calendar_builder,
│                            # training, dashboard, bookmark, activity, backup, registry, common
├── data/
│   ├── db.py                # DatabaseGateway: foreign_keys=ON, WAL, 5 s busy timeout, transactions
│   ├── file_store.py        # private upload store (UUID names, signature checks)
│   ├── sql/001_schema.sql   # 16 tables, 17 indexes, CHECKs, role triggers
│   ├── repositories/        # user, resource, video, engagement, event, training, bookmark, activity, analytics
│   └── seed.py              # creates the empty database (no sample data); --reset wipes storage/
├── ui/                      # components.py (header, menu, paginator, confirm dialog, viewers), navigation.py, state.py
├── pages/                   # SCR-01 … SCR-21 (m1_* … m6_*) + ops_maintenance.py
├── tests/unit, tests/integration
└── storage/                 # runtime only (git-ignored): techbridge.db, uploads/
```

**Security**

- **Passwords:** stored only as PBKDF2-HMAC-SHA256 hashes, with **210,000 iterations** and a **16-byte random salt** per user. An optional pepper from Streamlit secrets is added, and hashes are compared in constant time.
- **Failed logins:** the message is always generic. After 5 consecutive failures the account is locked for 5 minutes.
- **Sessions:** a session ends after 30 minutes of inactivity. Logging out clears the whole session.
- **Access checks:** every page calls `guard_page()` as its first statement, and every service method re-checks the user's role and ownership.
- **Database:** every connection runs with `PRAGMA foreign_keys = ON`, and all queries are parameterised.
- **User text:** always rendered as plain text, never as HTML.
- **Logs:** passwords, hashes and secrets are never logged.

---

## Setup and run (Windows, macOS, Linux)

```bash
# 1) create and activate a virtual environment
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)

# 2) install the pinned dependencies
pip install -r requirements.txt

# 3) (optional) create the empty database now — the app also does this on first start
python -m data.seed             # add --reset to delete ALL data and uploaded files and start again

# 4) run
streamlit run app.py
```

The database (`storage/techbridge.db`) and the uploads folder (`storage/uploads/`) are created
automatically and start **empty**: no sample accounts or content are included. Create accounts on the
**Register** page and add content through the app.

**Registration accepts only official Imam Abdulrahman Bin Faisal University email addresses**
(`name@iau.edu.sa`, or a university sub-domain such as `name@ccsit.iau.edu.sa`). Any other domain is
rejected with a clear message. One Producer account and one Consumer account may share the same
university email.

### Secrets (optional)

Copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml`, which is git-ignored. Its two settings are:

- **`[auth] pepper`:** an extra secret mixed into every password hash. Set it **once**: changing or losing it makes every existing password fail.
- **`[ops] maintenance_key`:** unlocks the hidden backup/restore page at `/maintenance`.

The app also runs without secrets. In that case there is no pepper and the maintenance page is disabled.

---

## Tests (STS Section 5)

```bash
pip install -r requirements-dev.txt
pytest -v                                                   # 296 tests: unit + integration
pytest --cov=core --cov=services --cov=data --cov-fail-under=70
flake8 && black --check .
```

**How the tests work**

- Every test creates a fresh temporary database and upload folder, and builds its own test files in memory. Nothing is written to your real `storage/` folder.
- Time-dependent tests fix the clock at **T0 = 2026-11-24 10:00 Asia/Riyadh** by monkeypatching `core.timeutil.now_riyadh`.
- Test names and comments cite the requirement and test-case IDs, for example `# TC-M3-15, BR-05`.

**What the tests cover**

- Every module M1–M6.
- Lockout, the idle timeout and the RBAC matrix.
- File signatures and the 10 MB boundary.
- Upload rollback.
- Cascades and orphan checks.
- The role-enforcement triggers.
- Expiry in Asia/Riyadh time, including a UTC-offset case.
- Backup and restore, including a tampered backup.
- The layering rules.

**What still needs a browser** (manual system tests in the STS): embedded playback, PDF viewing, layout widths, cross-browser checks and page-load timing.

---

## Deployment (Streamlit Community Cloud)

1. Push the repository to GitHub. `storage/`, `*.db` and `.streamlit/secrets.toml` are git-ignored.
2. At share.streamlit.io, choose **Create app**, then select the repository, the branch `main` and the main file `app.py`. Under **Advanced settings**, pick Python 3.11 or later and paste your secrets.
3. The free tier's disk is **ephemeral**: a redeploy or reboot can reset `storage/`. Before every redeploy, and weekly, use the maintenance page to **download a backup ZIP**. Keep it in the team's Google Drive, never in GitHub. Restore it after a reset (NFR-REL-04 and NFR-REL-05; a restore takes under 30 minutes). Backups larger than 10 MB need `maxUploadSize` raised in `.streamlit/config.toml` while restoring.
4. Wake the app before UAT sessions and the demo, and keep `streamlit run app.py` with a copy of the database as a fallback (NFR-REL-03).

---

## Design notes

- **`resources.original_name`** stores the uploader's file name so a download keeps it. The file on disk always uses the UUID name.
- **`videos.embed_url`** stores the embed URL derived from the link (FR-M3-05, SDD Table 21).
- **Course names:** a course code first created by a video link uses the code as a placeholder name. The first resource upload for that code sets the real course name.
- **Visual PDF preview** uses `st.pdf`, which is installed with `streamlit[pdf]`. This keeps C-02 (Streamlit components only, no custom JavaScript). If the viewer is unavailable, the page says so and the download still works.
- **Calendar weeks** start on Sunday. Times are entered and shown in Asia/Riyadh time; `tzdata` provides the zone on Windows. Month navigation (Previous / This month / Next) works across years, and months with no or few events render normally.
- **Look and feel:** a calm academic palette set in `.streamlit/config.toml` (primary blue `#1D4ED8`, background `#F8FAFC`, panels `#E8EEF7`, text `#0F172A`; text contrast ≈ 17:1). Section headings use coloured dividers and Material icons, and the header shows a green *Content Producer* or blue *Content Consumer* badge. No custom HTML/CSS (`unsafe_allow_html` is never used).

## Migrating from the ARTI 303 (AI recommender) version

This version replaces the AI project.

**Removed**

- The TF-IDF/cosine-similarity recommender.
- scikit-learn, Plotly and pypdf.
- The Coursera CSV dataset and its processing pipeline.
- PostgreSQL/Neon support (`DATABASE_URL`).

**To update the repository**, delete the old files and commit the new ones:

```bash
git rm -r src config.yaml data/raw data/processed tests/test_pipeline.py
# copy the new project files in, then:
git add . && git commit -m "TechBridge v1.0 – CSC 305 layered SQLite implementation"
```

Remove any old `DATABASE_URL` secret from the Streamlit Cloud settings.
