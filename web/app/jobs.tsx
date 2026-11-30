"use client";
import { useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BriefcaseBusiness,
  Compass,
  FolderInput,
  ListFilter,
  MapPin,
  Plus,
  Search,
  SlidersHorizontal,
  Sparkles,
  Workflow,
} from "lucide-react";
import {
  Badge,
  Empty,
  Field,
  Form,
  JobRow,
  LinkButton,
  Org,
  Panel,
  Row,
  Table,
  date,
  money,
  textareaList,
  useApp,
} from "./shared";
import { filteredJobs, pretty, queueRows } from "./model.mjs";

const careers: Record<string, string> = {
  "greenhouse:duolingo": "https://careers.duolingo.com/",
  "greenhouse:cockroachlabs": "https://www.cockroachlabs.com/careers/",
  "ashby:linear": "https://linear.app/careers",
  "lever:palantir": "https://www.palantir.com/careers/",
};

export function JobDetail({ job: j }: { job: Row }) {
  const { s, act, close, go } = useApp();
  j = s.jobs.find((v) => v.id === j.id) || j;
  const d = j.details,
    m = j.match;
  const company = (j.sources || [j.source]).map((source: string) => careers[source]).find(Boolean);
  return (
    <>
      <div className="jobhero">
        <Org job={j} />
        <div>
          <h3>{j.title}</h3>
          <p>
            {j.employer} · {j.location}
          </p>
        </div>
      </div>
      <div className="chips">
        <Badge tone="green">{m.score}/100 compatibility</Badge>
        <Badge>{m.confidence}% evidence coverage</Badge>
        <Badge>{pretty(m.recommendation)}</Badge>
      </div>
      <div className="toolbar">
        {company && <a href={company} target="_blank" rel="noreferrer">Company careers site</a>}
        {!j.demo && /^https:\/\//i.test(j.url || "") && <a href={j.url} target="_blank" rel="noreferrer">Original job posting</a>}
      </div>
      <p>{j.description}</p>
      <p>{m.explanation}</p>
      <dl className="facts">
        {Object.entries(m.breakdown).map(([k, v]) => (
          <div key={k}>
            <dt>{pretty(k)}</dt>
            <dd>
              {v === null ? "Unknown" : Math.round(Number(v) * 100) + "%"}
            </dd>
          </div>
        ))}
      </dl>
      {[
        ["Matching skills", m.matching],
        ["Missing skills", m.missing],
        ["Potential disqualifiers", m.disqualifiers],
        ["Questions for review", m.questions || []],
      ].map(([k, l]) => (
        <p key={k}>
          <b>{k}</b> · {l.join(", ") || "None recorded"}
        </p>
      ))}
      {m.preferred && (
        <p>
          <b>Preferred qualifications</b> · {m.preferred}
        </p>
      )}
      <button onClick={() => act("analyze-job", { id: j.id })}>
        Analyze requirements
      </button>{" "}
      <small>
        Source · {(j.sources || [j.source]).join(", ")}
        {j.demo ? " · Demonstration data" : ""}
      </small>
      <Form
        submit="Prepare application"
        onSubmit={async (f) => {
          await act(
            "queue",
            { job_id: j.id, version_id: Number(f.get("version")) || null },
            "Application queued",
          );
          close();
          go("Application Queue");
        }}
      >
        <Field label="Résumé version">
          <select name="version" required>
            {s.versions.map((v) => (
              <option key={v.id} value={v.id}>
                {v.filename} · v{v.seq}
              </option>
            ))}
          </select>
        </Field>
      </Form>
    </>
  );
}
export function Dashboard() {
  const { s, go, modal } = useApp();
  const matches = [...s.jobs].sort((a, b) => b.match.score - a.match.score);
  const qualified = matches.filter((j) => j.match.recommendation === "apply");
  const queue = queueRows(s.applications),
    review = s.reviews.filter((r) => !r.resolved);
  const metrics = [
    ["Discover Jobs", "Discovered", s.jobs.length, Compass],
    ["Recommended Matches", "Qualified matches", qualified.length, Sparkles],
    ["Application Queue", "In queue", queue.length, Workflow],
    [
      "Application History",
      "Confirmed",
      s.applications.filter((a) => a.receipt).length,
      BriefcaseBusiness,
    ],
  ] as const;
  return (
    <>
      <section className="hero">
        <div className="hero-copy">
          <div className="eyebrow">
            <span className="dot" /> SEARCH OVERVIEW
          </div>
          <h2>
            {s.profile.name
              ? "Welcome back, " + s.profile.name.split(" ")[0] + "."
              : "Welcome to your workspace."}
          </h2>
          <p>
            {qualified.length
              ? qualified.length + " roles meet your match criteria."
              : s.jobs.length
                ? "Review your matches and refine your search."
                : "Start with your profile, then bring in your first roles."}
          </p>
          <button
            onClick={() =>
              go(qualified.length ? "Recommended Matches" : "Candidate Profile")
            }
          >
            {qualified.length ? "Explore matches" : "Open profile"}{" "}
            <ArrowRight size={16} />
          </button>
        </div>
        <div className="orbit" aria-hidden="true">
          <i />
          <i />
          <i />
          <i />
          <span />
          <b />
        </div>
      </section>
      <section className="metrics">
        {metrics.map(([dest, label, value, Icon]) => (
          <button key={dest} onClick={() => go(dest)}>
            <span className="metric-label">
              <Icon size={17} />
              {label}
            </span>
            <strong>{value.toString().padStart(2, "0")}</strong>
          </button>
        ))}
      </section>
      <div className="twocol">
        <Panel
          title="Top matches"
          action={
            <LinkButton onClick={() => go("Recommended Matches")}>
              View all
            </LinkButton>
          }
        >
          {matches.length ? (
            matches
              .slice(0, 5)
              .map((j) => (
                <JobRow
                  key={j.id}
                  job={j}
                  open={() => modal("Match details", <JobDetail job={j} />)}
                />
              ))
          ) : (
            <Empty title="Your matches will appear here">
              <LinkButton onClick={() => go("Discover Jobs")}>
                Import jobs
              </LinkButton>
            </Empty>
          )}
        </Panel>
        <div className="stack">
          <Panel title="Review inbox">
            <div className="pad">
              <strong className="big">{review.length}</strong>
              <p>
                {review.length
                  ? "Items need your attention."
                  : "You’re all caught up."}
              </p>
              <LinkButton onClick={() => go("Application Queue")}>
                Open queue
              </LinkButton>
            </div>
          </Panel>
          <Panel title="Search preferences">
            <div className="pad">
              <div className="chips">
                {s.preferences.workplaces.map((v: string) => (
                  <Badge key={v}>{pretty(v)}</Badge>
                ))}
                {s.preferences.salary_min > 0 && (
                  <Badge>{money(s.preferences.salary_min)}+</Badge>
                )}
              </div>
              <p>
                {s.preferences.titles.join(", ") ||
                  "Define your preferred roles and locations."}
              </p>
              <LinkButton
                onClick={() => modal("Search preferences", <Preferences />)}
              >
                Edit preferences
              </LinkButton>
            </div>
          </Panel>
        </div>
      </div>
    </>
  );
}
export function Preferences() {
  const { s, act, close } = useApp();
  const [p, set] = useState<Row>(s.preferences),
    [nl, natural] = useState(""),
    [status, info] = useState("");
  const lists = [
    "titles",
    "workplaces",
    "locations",
    "industries",
    "employment_types",
    "experience_levels",
    "excluded_employers",
    "excluded_categories",
  ];
  return (
    <>
      <Field label="Describe the job you want">
        <textarea
          value={nl}
          onChange={(e) => natural(e.target.value)}
          placeholder="Remote database roles paying at least $85,000"
        />
      </Field>
      <button
        className="secondary"
        disabled={!nl.trim()}
        onClick={async () => {
          const r = await act("interpret", { text: nl });
          if (r) {
            set(r.criteria);
            info(r.status);
          }
        }}
      >
        Interpret preferences
      </button>
      <p role="status">{status}</p>
      <Form
        submit="Apply preferences"
        onSubmit={async (f) => {
          await act("preferences", p, "Preferences saved");
          if (f.get("searchname"))
            await act("save-search", {
              name: f.get("searchname"),
              criteria: p,
            });
          close();
        }}
      >
        <div className="formgrid">
          {lists.map((k) => (
            <Field key={k} label={pretty(k) + " (comma separated)"}>
              <input
                key={JSON.stringify(p[k]) + "-input"}
                defaultValue={p[k].join(", ")}
                onBlur={(e) => {
                  const v = textareaList(e.target.value);
                  if (JSON.stringify(v) !== JSON.stringify(p[k]))
                    set({ ...p, [k]: v });
                }}
              />
            </Field>
          ))}
          {["salary_min", "threshold", "max_age_days"].map((k) => (
            <Field key={k} label={pretty(k)}>
              <input
                type="number"
                min="0"
                value={p[k]}
                onChange={(e) => set({ ...p, [k]: Number(e.target.value) })}
              />
            </Field>
          ))}
        </div>
        <label>
          <input
            type="checkbox"
            checked={p.relocate}
            onChange={(e) => set({ ...p, relocate: e.target.checked })}
          />{" "}
          Willing to relocate
        </label>
        <details>
          <summary>Scoring weights</summary>
          <div className="formgrid">
            {Object.keys(p.weights).map((k) => (
              <Field key={k} label={pretty(k)}>
                <input
                  type="number"
                  min="0"
                  max="100"
                  value={p.weights[k]}
                  onChange={(e) =>
                    set({
                      ...p,
                      weights: { ...p.weights, [k]: Number(e.target.value) },
                    })
                  }
                />
              </Field>
            ))}
          </div>
        </details>
        <Field label="Save as a named search (optional)">
          <input name="searchname" />
        </Field>
      </Form>
    </>
  );
}
function ImportJobs({ link }: { link?: Row } = {}) {
  const { act, close } = useApp();
  const [kind, set] = useState(link ? "manual" : "links");
  return (
    <Form
      submit="Import jobs"
      onSubmit={async (f) => {
        const r =
          kind === "links"
            ? await act("queue-links", { links: f.get("links") })
            : await act("import", {
                ...Object.fromEntries(f),
                kind,
                link_id: link?.id,
              });
        if (r) close();
      }}
    >
      <Field label="Import method">
        <select
          disabled={!!link}
          value={kind}
          onChange={(e) => set(e.target.value)}
        >
          <option value="links">Paste posting links</option>
          <option value="manual">Manual job details</option>
          <option value="csv">CSV</option>
          <option value="url">Permitted employer URL</option>
          <option value="fixtures">Fictional sample listings</option>
        </select>
      </Field>
      {kind === "links" ? (
        <Field label="Public job links, one per line">
          <textarea name="links" required rows={5} maxLength={45025} />
        </Field>
      ) : kind === "csv" ? (
        <Field label="CSV with title and employer columns">
          <textarea
            name="csv"
            required
            rows={7}
            placeholder={
              "title,employer,location,workplace,skills\nDatabase Engineer,Example Studio,Remote,remote,SQL"
            }
          />
        </Field>
      ) : kind === "url" ? (
        <Field label="Job posting URL">
          <input type="url" name="url" required />
        </Field>
      ) : kind === "manual" ? (
        <>
          <div className="formgrid">
            {[
              "title",
              "employer",
              "location",
              "workplace",
              "category",
              "url",
              "salary_min",
              "salary_max",
              "skills",
            ].map((k) => (
              <Field label={pretty(k)} key={k}>
                <input
                  name={k}
                  defaultValue={k === "url" ? link?.url : undefined}
                  readOnly={k === "url" && !!link}
                  required={["title", "employer"].includes(k)}
                  type={
                    k.includes("salary")
                      ? "number"
                      : k === "url"
                        ? "url"
                        : "text"
                  }
                />
              </Field>
            ))}
          </div>
          <Field label="Job description">
            <textarea name="description" />
          </Field>
        </>
      ) : (
        <p>
          Import six fictional listings, including a multi-page application and
          a conditional question.
        </p>
      )}
    </Form>
  );
}
export function Discover({ recommended = false }: { recommended?: boolean }) {
  const { s, act, modal } = useApp();
  const [filters, set] = useState<Row>({}),
    [advanced, toggle] = useState(false);
  const jobs = filteredJobs(s.jobs, filters).sort((a: Row, b: Row) =>
    recommended ? b.match.score - a.match.score : b.id - a.id,
  );
  return (
    <>
      {!recommended && s.postingLinks?.length > 0 && (
        <Panel title="Pasted job links">
          <Table
            headers={["Posting", "Status", "Action"]}
            rows={s.postingLinks
              .slice()
              .reverse()
              .map((link) => [
                <a key="url" href={link.url} target="_blank" rel="noreferrer">
                  {link.url}
                </a>,
                pretty(link.status),
                link.status === "needs details" ? (
                  <div key="actions">
                    <button
                      onClick={() =>
                        modal(
                          "Enter posting details",
                          <ImportJobs link={link} />,
                        )
                      }
                    >
                      Enter details
                    </button>
                    <button
                      onClick={() =>
                        act("retry-link", { id: link.id }, "Link queued")
                      }
                    >
                      Retry import
                    </button>
                  </div>
                ) : null,
              ])}
          />
        </Panel>
      )}
      <div className="toolbar">
        <label className="search">
          <Search size={17} />
          <input
            aria-label="Search jobs"
            placeholder="Search roles, skills, or employers"
            value={filters.query || ""}
            onChange={(e) => set({ ...filters, query: e.target.value })}
          />
        </label>
        <button className="secondary" onClick={() => toggle(!advanced)}>
          <ListFilter size={16} /> Filters
        </button>
        <button className={filters.nonprofits ? "primary" : "secondary"}
          aria-pressed={Boolean(filters.nonprofits)}
          onClick={() => set({ ...filters, nonprofits: !filters.nonprofits })}>
          Nonprofit boards
        </button>
        <a className="secondary" target="_blank" rel="noopener noreferrer"
          href={`https://www.indeed.com/jobs?${new URLSearchParams({ q: filters.query || "", l: filters.location || "" })}`}>
          Search Indeed <ArrowUpRight size={16} aria-hidden="true" />
        </a>
        <button
          className="secondary"
          onClick={() => modal("Search preferences", <Preferences />)}
        >
          <SlidersHorizontal size={16} /> Preferences
        </button>
        <button
          className="primary"
          onClick={() => modal("Import jobs", <ImportJobs />)}
        >
          <Plus size={16} /> Import jobs
        </button>
      </div>
      {advanced && (
        <div className="panel pad formgrid">
          {[
            "location",
            "employer",
            "workplace",
            "min",
            "days",
            "experience",
          ].map((k) => (
            <Field
              key={k}
              label={
                k === "min"
                  ? "Minimum annual pay (USD)"
                  : k === "days"
                    ? "Maximum posting age (days)"
                    : pretty(k)
              }
            >
              <input
                value={filters[k] || ""}
                onChange={(e) => set({ ...filters, [k]: e.target.value })}
              />
            </Field>
          ))}
        </div>
      )}
      <div className="sectionline">
        <h2>{recommended ? "Ranked opportunities" : "Job listings"}</h2>
        <small>{jobs.length} roles</small>
      </div>
      <div className="jobgrid">
        {jobs.map((j: Row) => (
          <button
            className="jobcard"
            key={j.id}
            onClick={() => modal("Match details", <JobDetail job={j} />)}
          >
            <div className="split">
              <Org job={j} />
              <Badge tone="green">{j.match.score}/100 match</Badge>
            </div>
            <small>{j.employer}</small>
            <h3>{j.title}</h3>
            <p>
              <MapPin size={14} />
              {j.location}
            </p>
            <div className="chips">
              <Badge>{pretty(j.workplace)}</Badge>
              <Badge>{j.category}</Badge>
            </div>
            <footer>
              {j.details.salary_min
                ? money(j.details.salary_min) +
                  " – " +
                  money(j.details.salary_max || j.details.salary_min)
                : "Salary unspecified"}
              <ArrowUpRight size={15} />
            </footer>
          </button>
        ))}
      </div>
      {!jobs.length && (
        <Empty title={s.jobs.length ? "No matching jobs" : "No jobs imported yet"}>
          {s.jobs.length ? "Adjust your filters or review Discover Jobs." : "Your first scheduled employer boards will appear under Discovery sources. Listings arrive as each board refreshes. You can also add another employer."}
        </Empty>
      )}
      {!recommended && (
        <>
          <Panel title="Discovery sources">
            <div className="pad">
              <Form
                submit="Schedule source"
                onSubmit={async (f) => {
                  await act(
                    "source",
                    Object.fromEntries(f),
                    "Source scheduled",
                  );
                }}
              >
                <div className="formgrid">
                  <Field label="Platform">
                    <select name="kind">
                      {["greenhouse", "lever", "ashby", "direct"].map((x) => (
                        <option key={x}>{x}</option>
                      ))}
                    </select>
                  </Field>
                  <Field label="Board identifier or permitted employer URL">
                    <input name="board" required />
                  </Field>
                  <Field label="Refresh interval (minutes)">
                    <input
                      type="number"
                      name="interval_minutes"
                      min="15"
                      defaultValue="1440"
                    />
                  </Field>
                </div>
              </Form>
            </div>
            <Table
              headers={["Board", "Platform", "Frequency", "Refresh"]}
              rows={s.sources.map((v) => [
                v.board,
                v.kind,
                v.interval_minutes + " min",
                <button
                  key="run"
                  onClick={() =>
                    act("refresh-source", { id: v.id }, "Source refreshed")
                  }
                >
                  Run now
                </button>,
              ])}
              empty="No scheduled sources"
            />
          </Panel>
          <Panel title="Saved searches">
            <Table
              headers={["Name", "Created", "Criteria"]}
              rows={s.saved.map((v) => [
                v.name,
                date(v.created),
                <button
                  key="load"
                  onClick={() =>
                    act("preferences", v.criteria, "Saved criteria applied")
                  }
                >
                  Apply search
                </button>,
              ])}
            />
          </Panel>
          <Panel title="Search history">
            <Table
              headers={["Source", "Result", "Date"]}
              rows={s.searchHistory
                .slice(-10)
                .reverse()
                .map((r) => [r.source, r.result, date(r.created)])}
            />
          </Panel>
        </>
      )}
    </>
  );
}
