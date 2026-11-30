"""Generate the SVG handoff diagrams using graphviz via the optional project-local Viz.js package."""

import json
from pathlib import Path
import subprocess
from app.db import meta

STYLE = 'graph [bgcolor="#f8faf9",pad="0.35",nodesep="0.35",ranksep="0.7",fontname="Arial",fontcolor="#263d34",labelloc="t",fontsize=22]; node [shape=box,style="rounded,filled",fontname="Arial",fontsize=12,margin="0.14,0.09",fillcolor="#ffffff",color="#90aa9d",fontcolor="#1d3329"]; edge [arrowsize=0.65,color="#658877",fontname="Arial",fontsize=10,fontcolor="#385949"];'


def render(name, dot):
    js = """const fs=require('fs');const {instance}=require('./.runtime/diagram/node_modules/@viz-js/viz');const data=JSON.parse(fs.readFileSync(0,'utf8'));instance().then(v=>fs.writeFileSync(data.path,v.renderString(data.dot,{format:'svg',engine:'dot'})));"""
    subprocess.run(
        ["node", "-e", js],
        input=json.dumps(
            {"path": str(Path("evidence") / (name + ".svg")), "dot": dot}
        ).encode(),
        check=True,
    )


def main():
    render(
        "architecture",
        "digraph architecture { rankdir=LR; "
        + STYLE
        + """
    label="AutoApply · service architecture";
    browser[label="Personal browser"]; web[label="Next.js web"];
    api[label="FastAPI application"]; db[label="PostgreSQL / SQLite",fillcolor="#e0efe6"];
    store[label="Private encryption key"]; runner[label="Playwright worker"];
    portal[label="Local simulated portal"]; receipts[label="Simulator receipts"];
    scheduler[label="Discovery scheduler"]; sources[label="Permitted job sources"];
    providers[label="Optional AI and read-only mail"];
    browser -> web [label="private HTTP(S)"]; web -> api [label="/api/v1"];
    api -> db [label="records + work queue"]; api -> store;
    db -> runner [label="leased attempts"]; runner -> portal [label="fixture forms"];
    portal -> receipts; runner -> db [label="events + confirmations"];
    scheduler -> sources [label="public listings"]; scheduler -> db;
    company[label="Approved company or board"]; mfa[label="Employer sign-in"]; alerts[label="Email / Google Chat"];
    runner -> company [style=dashed,label="opt-in contract"]; runner -> mfa [style=dashed,label="user verification"];
    scheduler -> alerts [style=dashed,label="generic notices"];
    api -> providers [label="explicit configuration"];
    }""",
    )
    parts = [
        "digraph schema { rankdir=LR;",
        STYLE,
        'label="AutoApply · database relationships";',
    ]
    for t in meta.sorted_tables:
        pk = ", ".join(col.name for col in t.primary_key.columns)
        parts.append(f'{t.name} [label="{t.name}\\nPK · {pk}"];')
        for fk in sorted(t.foreign_keys, key=lambda f: f.parent.name):
            parts.append(
                f'{fk.column.table.name} -> {t.name} [label="{fk.parent.name}"];'
            )
    render("entity-relationships", "\n".join(parts + ["}"]))


if __name__ == "__main__":
    main()
