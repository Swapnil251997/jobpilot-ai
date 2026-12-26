-- JobPilot AI — job search warehouse (SQLite 3.25+)
-- Star-ish model: applications is the fact table; jobs, companies, skills are dimensions.

PRAGMA foreign_keys = ON;

DROP TABLE IF EXISTS application_events;
DROP TABLE IF EXISTS applications;
DROP TABLE IF EXISTS job_skills;
DROP TABLE IF EXISTS skills;
DROP TABLE IF EXISTS jobs;
DROP TABLE IF EXISTS companies;

CREATE TABLE companies (
    company_id   INTEGER PRIMARY KEY,
    name         TEXT NOT NULL UNIQUE,
    industry     TEXT NOT NULL,          -- Fintech, Banking, IT Services, Consulting, E-commerce, Healthcare, GCC
    size_band    TEXT NOT NULL,          -- Startup, Mid, Large, Enterprise
    hq_city      TEXT
);

CREATE TABLE jobs (
    job_id         INTEGER PRIMARY KEY,
    company_id     INTEGER NOT NULL REFERENCES companies(company_id),
    title          TEXT NOT NULL,
    role_family    TEXT NOT NULL,        -- Business Analyst, Data Analyst, Operations, BI, Product Ops, AI BA
    seniority      TEXT NOT NULL,        -- Associate, Mid, Senior, Lead
    location       TEXT NOT NULL,        -- city name or 'Remote'
    work_mode      TEXT NOT NULL,        -- Onsite, Hybrid, Remote
    source         TEXT NOT NULL,        -- Naukri, LinkedIn, Greenhouse, Referral, Company Site, WhatsApp
    posted_date    DATE NOT NULL,
    min_exp        INTEGER,
    max_exp        INTEGER,
    salary_min_lpa REAL,                 -- NULL when not disclosed
    salary_max_lpa REAL,
    description    TEXT NOT NULL
);

CREATE TABLE skills (
    skill_id   INTEGER PRIMARY KEY,
    name       TEXT NOT NULL UNIQUE,
    category   TEXT NOT NULL             -- Data, BI, Cloud, BA Practice, Domain, AI, Tooling
);

CREATE TABLE job_skills (
    job_id      INTEGER NOT NULL REFERENCES jobs(job_id),
    skill_id    INTEGER NOT NULL REFERENCES skills(skill_id),
    is_required INTEGER NOT NULL DEFAULT 1,   -- 1 = must-have, 0 = nice-to-have
    PRIMARY KEY (job_id, skill_id)
);

CREATE TABLE applications (
    application_id INTEGER PRIMARY KEY,
    job_id         INTEGER NOT NULL UNIQUE REFERENCES jobs(job_id),
    applied_date   DATE NOT NULL,
    channel        TEXT NOT NULL,        -- how the application was sent
    resume_variant TEXT NOT NULL,        -- B = core BA, O = operations/MIS, G = GenAI-oriented
    match_score    REAL,                 -- 0-100, from the NLP matcher
    current_status TEXT NOT NULL         -- Applied, Viewed, Shortlisted, Interview, Offer, Rejected, Withdrawn
);

CREATE TABLE application_events (
    event_id       INTEGER PRIMARY KEY,
    application_id INTEGER NOT NULL REFERENCES applications(application_id),
    event_type     TEXT NOT NULL,        -- applied, viewed, recruiter_reply, shortlisted, interview, offer, rejected, withdrawn
    event_date     DATE NOT NULL,
    notes          TEXT
);

CREATE INDEX idx_jobs_company     ON jobs(company_id);
CREATE INDEX idx_jobs_posted      ON jobs(posted_date);
CREATE INDEX idx_app_status       ON applications(current_status);
CREATE INDEX idx_events_app_type  ON application_events(application_id, event_type);

-- Convenience view used by the dashboard and the chatbot.
DROP VIEW IF EXISTS v_application_funnel;
CREATE VIEW v_application_funnel AS
SELECT
    a.application_id,
    j.job_id,
    c.name            AS company,
    c.industry,
    j.title,
    j.role_family,
    j.seniority,
    j.location,
    j.work_mode,
    j.source,
    a.channel,
    a.resume_variant,
    a.match_score,
    a.applied_date,
    j.posted_date,
    CAST(julianday(a.applied_date) - julianday(j.posted_date) AS INTEGER) AS days_to_apply,
    a.current_status,
    MAX(CASE WHEN e.event_type = 'viewed'          THEN 1 ELSE 0 END) AS was_viewed,
    MAX(CASE WHEN e.event_type IN ('recruiter_reply','shortlisted','interview','offer','rejected')
             THEN 1 ELSE 0 END)                                         AS got_response,
    MAX(CASE WHEN e.event_type IN ('shortlisted','interview','offer') THEN 1 ELSE 0 END) AS was_shortlisted,
    MAX(CASE WHEN e.event_type IN ('interview','offer')               THEN 1 ELSE 0 END) AS got_interview,
    MAX(CASE WHEN e.event_type = 'offer'           THEN 1 ELSE 0 END) AS got_offer,
    MIN(CASE WHEN e.event_type IN ('recruiter_reply','shortlisted','interview','offer','rejected')
             THEN e.event_date END)                                     AS first_response_date
FROM applications a
JOIN jobs j       ON j.job_id = a.job_id
JOIN companies c  ON c.company_id = j.company_id
LEFT JOIN application_events e ON e.application_id = a.application_id
GROUP BY a.application_id;
