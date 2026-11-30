# Relational schema

The production dialect is PostgreSQL. SQLite uses the same SQLAlchemy tables and foreign-key cascades in the workstation build. Each candidate-owned row has an owner foreign key or inherits ownership through its parent. The API resolves ownership before returning documents, messages or screenshots.

Migration 0006 introduced expiring, encrypted employer grants. Grants stay outside archives. Migration 0007 adds pasted posting links and application-linked confirmations. Migration 0008 allows a worker to retry an offline screenshot from encrypted source without sending another application.

## Relationships

```mermaid
erDiagram
    users ||--o{ ai_provider_settings : user_id
    users ||--o{ ai_usage_records : user_id
    users ||--o{ answer_templates : user_id
    users ||--o{ audit_logs : user_id
    users ||--o{ candidate_facts : user_id
    users ||--o{ candidate_profiles : user_id
    users ||--o{ email_connections : user_id
    users ||--o{ job_sources : user_id
    users ||--o{ jobs : user_id
    users ||--o{ posting_links : user_id
    users ||--o{ resumes : user_id
    users ||--o{ saved_searches : user_id
    users ||--o{ search_history : user_id
    users ||--o{ search_preferences : user_id
    users ||--o{ sessions : user_id
    users ||--o{ system_settings : user_id
    jobs ||--o{ applications : job_id
    users ||--o{ applications : user_id
    jobs ||--o{ job_matches : job_id
    users ||--o{ job_matches : user_id
    jobs ||--o{ job_origins : job_id
    users ||--o{ job_origins : user_id
    resumes ||--o{ resume_versions : resume_id
    applications ||--o{ application_answers : application_id
    answer_templates ||--o{ application_answers : template_id
    applications ||--o{ application_attempts : application_id
    applications ||--o{ application_events : application_id
    applications ||--o{ email_messages : application_id
    users ||--o{ email_messages : user_id
    applications ||--o{ employer_authorizations : application_id
    applications ||--o{ followup_reminders : application_id
    users ||--o{ followup_reminders : user_id
    applications ||--o{ interviews : application_id
    users ||--o{ interviews : user_id
    applications ||--o{ notifications : confirmed_application_id
    users ||--o{ notifications : user_id
    applications ||--o{ review_requests : application_id
    application_attempts ||--o{ browser_sessions : attempt_id
    notifications ||--o{ notification_deliveries : notification_id
```

## Columns

Binary columns containing candidate content, uploads, answers, browser captures and tokens hold authenticated ciphertext. The encryption key is stored separately in the private application volume. User email, job listings, workflow metadata and timestamps are stored in cleartext. Candidate facts are typed rows for employment, education, skills, certifications, projects, publications and portfolio links.

### auth_throttles

 | Column | Storage type | Constraint |
 |---|---|---|
 | bucket | VARCHAR(64) | primary key, required |
 | hits | INTEGER | required |
 | since | FLOAT | required |

### users

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | email | VARCHAR(254) | required |
 | password | TEXT | required |
 | demo | BOOLEAN | required |
 | created | VARCHAR(32) | required |

Unique keys: email.

### ai_provider_settings

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | config | JSON | required |
 | credential | BLOB |  |

Unique keys: user_id.

### ai_usage_records

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | provider | TEXT | required |
 | units | INTEGER | required |
 | cost | FLOAT | required |
 | created | VARCHAR(32) | required |

### answer_templates

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | question | TEXT | required |
 | answer | BLOB | required |
 | classification | TEXT | required |
 | source | TEXT | required |
 | reusable | BOOLEAN | required |
 | updated | TEXT | required |

Unique keys: user_id, question.

### audit_logs

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | action | TEXT | required |
 | created | VARCHAR(32) | required |

### candidate_facts

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | kind | VARCHAR(40) | required |
 | content | BLOB | required |
 | attributes | BLOB |  |
 | verified | BOOLEAN | required |
 | source | TEXT | required |
 | created | VARCHAR(32) | required |

### candidate_profiles

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | details | BLOB | required |
 | verified | BOOLEAN | required |

Unique keys: user_id.

### email_connections

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | refresh_token | BLOB |  |
 | oauth_state | VARCHAR(64) | required |
 | verifier | BLOB |  |
 | expires | FLOAT | required |
 | session_digest | VARCHAR(64) | required |

Unique keys: user_id.

### job_sources

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | kind | TEXT | required |
 | board | TEXT | required |
 | interval_minutes | INTEGER | required |
 | next_run | FLOAT | required |
 | enabled | BOOLEAN | required |

Unique keys: user_id, kind, board.

### jobs

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | identity | VARCHAR(64) | required |
 | title | TEXT | required |
 | employer | TEXT | required |
 | category | TEXT | required |
 | location | TEXT | required |
 | workplace | TEXT | required |
 | description | TEXT | required |
 | url | TEXT | required |
 | source | TEXT | required |
 | external_id | TEXT | required |
 | details | JSON | required |
 | expired | BOOLEAN | required |
 | demo | BOOLEAN | required |
 | created | VARCHAR(32) | required |

Unique keys: user_id, identity.

### posting_links

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | url | TEXT | required |
 | status | TEXT | required |
 | lease | FLOAT | required |
 | created | VARCHAR(32) | required |

Unique keys: user_id, url.

### resumes

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | name | TEXT | required |
 | created | VARCHAR(32) | required |

### saved_searches

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | name | TEXT | required |
 | criteria | JSON | required |
 | created | VARCHAR(32) | required |

### search_history

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | source | TEXT | required |
 | result | TEXT | required |
 | created | VARCHAR(32) | required |

### search_preferences

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | criteria | JSON | required |

Unique keys: user_id.

### sessions

 | Column | Storage type | Constraint |
 |---|---|---|
 | digest | VARCHAR(64) | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | csrf | TEXT | required |
 | expires | FLOAT | required |

### system_settings

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | options | JSON | required |

Unique keys: user_id.

### applications

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | job_id | INTEGER | required, references jobs.id |
 | status | TEXT | required |
 | priority | INTEGER | required |
 | snapshot | BLOB | required |
 | revision | INTEGER | required |
 | approved_revision | INTEGER | required |
 | receipt | VARCHAR(100) | required |
 | demo | BOOLEAN | required |
 | live | BOOLEAN | required |
 | created | VARCHAR(32) | required |

Unique keys: user_id, job_id.

### job_matches

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | job_id | INTEGER | required, references jobs.id |
 | score | INTEGER | required |
 | analysis | JSON | required |

Unique keys: user_id, job_id.

### job_origins

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | job_id | INTEGER | required, references jobs.id |
 | source | VARCHAR(600) | required |
 | source_key | VARCHAR(64) | required |
 | url | TEXT | required |
 | expired | BOOLEAN | required |
 | last_seen | TEXT | required |

Unique keys: user_id, source, source_key.

### resume_versions

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | resume_id | INTEGER | required, references resumes.id |
 | seq | INTEGER | required |
 | filename | TEXT | required |
 | document | BLOB | required |
 | text | BLOB | required |
 | digest | TEXT | required |
 | created | VARCHAR(32) | required |

Unique keys: resume_id, seq.

### application_answers

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | application_id | INTEGER | required, references applications.id |
 | template_id | INTEGER | required, references answer_templates.id |
 | created | VARCHAR(32) | required |

### application_attempts

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | application_id | INTEGER | required, references applications.id |
 | token | VARCHAR(64) | required |
 | phase | TEXT | required |
 | lease | FLOAT | required |
 | reason | TEXT | required |
 | created | VARCHAR(32) | required |

Unique keys: token.

### application_events

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | application_id | INTEGER | required, references applications.id |
 | status | TEXT | required |
 | message | TEXT | required |
 | created | VARCHAR(32) | required |

### email_messages

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | application_id | INTEGER | required, references applications.id |
 | external_id | VARCHAR(128) | required |
 | classification | TEXT | required |
 | subject | BLOB | required |
 | applied | BOOLEAN | required |
 | created | VARCHAR(32) | required |

Unique keys: user_id, external_id.

### employer_authorizations

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | application_id | INTEGER | required, references applications.id |
 | route | VARCHAR(64) | required |
 | payload | BLOB | required |
 | expires | FLOAT | required |

Unique keys: application_id.

### followup_reminders

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | application_id | INTEGER | required, references applications.id |
 | due | VARCHAR(32) | required |
 | sent | BOOLEAN | required |
 | created | VARCHAR(32) | required |

### interviews

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | application_id | INTEGER | required, references applications.id |
 | kind | TEXT | required |
 | scheduled | TEXT | required |
 | memo | BLOB | required |
 | created | VARCHAR(32) | required |

### notifications

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | user_id | INTEGER | required, references users.id |
 | confirmed_application_id | INTEGER | references applications.id |
 | message | TEXT | required |
 | read | BOOLEAN | required |
 | created | VARCHAR(32) | required |

### review_requests

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | application_id | INTEGER | required, references applications.id |
 | kind | TEXT | required |
 | prompt | TEXT | required |
 | resolved | BOOLEAN | required |
 | created | VARCHAR(32) | required |

### browser_sessions

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | attempt_id | INTEGER | required, references application_attempts.id |
 | stage | TEXT | required |
 | image | BLOB |  |
 | capture_source | BLOB |  |
 | next_capture | FLOAT | required |
 | created | VARCHAR(32) | required |

### notification_deliveries

 | Column | Storage type | Constraint |
 |---|---|---|
 | id | INTEGER | primary key, required |
 | notification_id | INTEGER | required, references notifications.id |
 | status | TEXT | required |
 | created | VARCHAR(32) | required |

Unique keys: notification_id.
