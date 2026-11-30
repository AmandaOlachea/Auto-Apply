"""Render the schema reference and Mermaid graph from the same SQLAlchemy metadata as the API."""

from pathlib import Path
from app.db import meta


def main():
    target = Path("SCHEMA.md")
    lines = [
        "# Relational schema",
        "",
        "The production dialect is PostgreSQL. SQLite uses the same SQLAlchemy tables and foreign-key cascades in the workstation build. Each candidate-owned row has an owner foreign key or inherits ownership through its parent. The API resolves ownership before returning documents, messages or screenshots.",
        "",
        "Migration 0006 introduced expiring, encrypted employer grants. Grants stay outside archives. Migration 0007 adds pasted posting links and application-linked confirmations. Migration 0008 allows a worker to retry an offline screenshot from encrypted source without sending another application.",
        "",
        "## Relationships",
        "",
        "```mermaid",
        "erDiagram",
    ]
    for t in meta.sorted_tables:
        for fk in sorted(t.foreign_keys, key=lambda f: f.parent.name):
            lines.append(
                f"    {fk.column.table.name} ||--o{{ {t.name} : {fk.parent.name}"
            )
    lines.extend(
        [
            "```",
            "",
            "## Columns",
            "",
            "Binary columns containing candidate content, uploads, answers, browser captures and tokens hold authenticated ciphertext. The encryption key is stored separately in the private application volume. User email, job listings, workflow metadata and timestamps are stored in cleartext. Candidate facts are typed rows for employment, education, skills, certifications, projects, publications and portfolio links.",
            "",
        ]
    )
    for t in meta.sorted_tables:
        lines.extend(
            [
                "### " + t.name,
                "",
                " | Column | Storage type | Constraint |",
                " |---|---|---|",
            ]
        )
        for col in t.c:
            attributes = []
            if col.primary_key:
                attributes.append("primary key")
            if not col.nullable:
                attributes.append("required")
            attributes.extend(
                "references " + fk.target_fullname for fk in col.foreign_keys
            )
            lines.append(f" | {col.name} | {col.type} | {', '.join(attributes)} |")
        uniques = [
            ", ".join(c.name for c in x.columns)
            for x in t.constraints
            if x.__class__.__name__ == "UniqueConstraint"
        ]
        if uniques:
            lines.extend(["", "Unique keys: " + " / ".join(uniques) + "."])
        lines.append("")
    target.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
