from app import db, discovery
from app.domain import normalize


def test_multiple_sources_and_partial_expiry(account):
    with db.transaction() as c:
        uid = c.execute(db.users.select()).mappings().one()["id"]
        job = discovery.demo_records()[0]
        discovery.ingest(c, uid, [job], "manual")
        discovery.ingest(
            c, uid, [{**job, "url": job["url"] + "?utm_campaign=jobs"}], "board"
        )
        discovery.ingest(c, uid, [], "board", refresh=True)
        assert len(db.rows(c, db.jobs, db.jobs.c.user_id == uid)) == 1
        assert not c.execute(db.jobs.select()).mappings().one()["expired"]
        discovery.ingest(c, uid, [], "manual", refresh=True)
        assert c.execute(db.jobs.select()).mappings().one()["expired"]


def test_distinct_query_identifiers_survive():
    j = {"title": "Analyst", "employer": "Example"}
    assert (
        normalize({**j, "url": "https://example.invalid/careers?id=1"}, "manual")[
            "identity"
        ]
        != normalize({**j, "url": "https://example.invalid/careers?id=2"}, "manual")[
            "identity"
        ]
    )
