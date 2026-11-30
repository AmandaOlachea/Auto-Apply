"use client";
import { useEffect, useRef, useState } from "react";
import { Download, ExternalLink, Inbox } from "lucide-react";
import {
  api,
  Badge,
  Empty,
  Field,
  Form,
  Panel,
  Row,
  Table,
  date,
  request,
  useApp,
} from "./shared";
import { pretty, queueRows } from "./model.mjs";
function QuestionAnswer({
  review,
  application,
}: {
  review: Row;
  application: Row;
}) {
  const { s, act } = useApp();
  const [answer, setAnswer] = useState("");
  const [draft, setDraft] = useState<Row | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const requested = useRef(false);
  const bundledModel =
    s.provider.kind === "ollama" &&
    s.provider.base_url === "http://ollama:11434";
  const base = {
    id: application.id,
    revision: application.revision,
    review_id: review.id,
  };
  const suggest = async () => {
    setLoading(true);
    setError("");
    try {
      const proposal = await act("application", { ...base, op: "draft" });
      setDraft(proposal);
      if (proposal.answer) setAnswer(proposal.answer);
    } catch (failure) {
      setError((failure as Error).message);
    } finally {
      setLoading(false);
    }
  };
  useEffect(() => {
    if (bundledModel && !requested.current && !answer) {
      requested.current = true;
      void suggest();
    }
  }, [bundledModel, suggest, answer]);
  return (
    <Form
      submit="Save answer and resume"
      onSubmit={(f) =>
        act(
          "application",
          {
            ...base,
            op: "respond",
            answer: f.get("answer"),
            remember: f.has("remember"),
          },
          "Answer saved",
        )
      }
    >
      <button type="button" disabled={loading || !!answer} onClick={suggest}>
        {loading ? "Finding supporting facts…" : "Draft from my verified facts"}
      </button>
      {s.provider.kind !== "mock" && (
        <small>
          Drafting sends this question and selected verified career facts to
          your configured {s.provider.kind} model.
        </small>
      )}
      {draft && (
        <div role="status">
          {draft.reason ||
            (["mock", "fallback"].includes(draft.provider)
              ? "Suggested from matching facts."
              : "Model-selected facts. Review the response before saving.")}
          {draft.sources?.map((f: Row) => (
            <p key={f.id}>
              <strong>{f.source}</strong> · {f.text}
            </p>
          ))}
        </div>
      )}
      {error && <p role="alert">{error}</p>}
      <Field label="Your response">
        <textarea
          name="answer"
          required
          readOnly={loading}
          value={answer}
          onChange={(e) => setAnswer(e.target.value)}
        />
      </Field>
      <label>
        <input type="checkbox" name="remember" /> Save as an approved reusable
        answer
      </label>
    </Form>
  );
}

export function ApplicationDetail({ id }: { id: number }) {
  const { s, act } = useApp(),
    a = s.applications.find((x) => x.id === id);
  const [details, set] = useState<Row | null>(null),
    [original, orig] = useState(""),
    [err, error] = useState("");
  useEffect(() => {
    let alive = true;
    request("/applications/" + id + "/details")
      .then(async (v) => {
        const version = await request("/versions/" + v.version + "/text");
        if (alive) {
          set(v);
          orig(version.text);
        }
      })
      .catch((e) => error(e.message));
    return () => {
      alive = false;
    };
  }, [id, a?.revision, a?.status, s.reviews.length]);
  if (!a) return <Empty title="Application unavailable" />;
  const job = s.jobs.find((item) => item.id === a.job_id);
  const proof = s.sessions.find(
    (x) => x.application_id === id && x.stage === "submitted" && x.capture,
  );
  const r = s.reviews.find((x) => x.application_id === id && !x.resolved);
  const call = (op: string, values: Row = {}) =>
    act(
      "application",
      { id, op, revision: a.revision, ...values },
      "Application updated",
    );
  return (
    <div className="stack">
      <div className="chips">
        <Badge tone="green">{pretty(a.status)}</Badge>
        <Badge>{a.live ? "Employer application" : "Local simulation"}</Badge>
      </div>
      {job && !job.demo && !a.live && /^https:\/\//i.test(job.url || "") && (
        <div className="stack">
          <a className="primary" href={job.url} target="_blank" rel="noopener noreferrer">
            Open employer application
          </a>
          <small>Use your prepared materials and submit on the employer site.</small>
        </div>
      )}
      {err && <p role="alert">{err}</p>}
      {details && (
        <>
          <h3>
            {details.job} · {details.employer}
          </h3>
          {details.worker_desktop && (
            <p>
              <a href={details.worker_desktop} target="_blank" rel="noreferrer">
                Open private worker desktop
              </a>{" "}
              to complete employer sign-in in the running browser.
            </p>
          )}
          {a.live && details.destination && (
            <p>
              Reviewed destination ·{" "}
              <a href={details.destination} target="_blank" rel="noreferrer">
                {details.destination}
              </a>
            </p>
          )}
        </>
      )}
      {r && (
        <div className="reviewbox">
          <h3>{r.kind === "question" ? "Answer needed" : "Review required"}</h3>
          <p>{r.prompt}</p>
          {r.kind === "approval" && !a.live && (
            <p>This practice run stays inside AutoApply.</p>
          )}
          {r.kind === "question" ? (
            <QuestionAnswer key={r.id} review={r} application={a} />
          ) : r.kind === "approval" ? (
            <button className="primary" onClick={() => call("approve")}>
              {a.live
                ? "Approve employer submission"
                : "Approve simulated submission"}
            </button>
          ) : r.kind === "sign-in" && details?.desktop_handoff ? (
            <>
              <p>
                {details.remote_desktop_available
                  ? "Start the employer browser, then open your private worker desktop to sign in."
                  : "Complete sign-in yourself in the employer browser on your workstation."}{" "}
                {s.options.mode === "automatic"
                  ? "Eligible applications submit automatically after verification."
                  : "Review the completed employer form, then approve it here."}
              </p>
              <button onClick={() => call("employer-browser")}>
                Open employer browser
              </button>
            </>
          ) : r.kind === "employer MFA" && details?.verification ? (
            <p>
              <a
                href={details.verification.verification}
                target="_blank"
                rel="noreferrer"
              >
                Verify with employer
              </a>{" "}
              · Enter <strong>{details.verification.user_code}</strong> on that
              page. AutoApply resumes after confirmation.
            </p>
          ) : r.kind === "reconcile" && !a.live ? (
            <button onClick={() => call("reconcile")}>Check receipt</button>
          ) : (
            <p>
              {a.status === "submission uncertain"
                ? "Check your employer account for the existing receipt. Automatic resubmission is locked."
                : "Resolve the interruption before retrying."}
            </p>
          )}
        </div>
      )}
      {details && (
          <details>
            <summary>Review r�sum�, cover letter and answers</summary>
            <div className="compare">
              <div>
                <h4>Original résumé</h4>
                <pre>{original}</pre>
              </div>
              <div>
                <h4>Tailored résumé</h4>
                <pre>{details.resume.join("\n")}</pre>
              </div>
            </div>
            <div className="toolbar">
              <a href={api + "/applications/" + id + "/resume"}>
                Download tailored résumé
              </a>
              <a href={api + "/applications/" + id + "/cover"}>
                Download cover letter
              </a>
            </div>
            <details>
              <summary>Contact, cover letter and form answers</summary>
              <p>
                {details.name} · {details.email} · Résumé version{" "}
                {details.version}
              </p>
              <pre>{details.cover}</pre>
              {Object.entries(details.answers).map(([q, v]) => (
                <p key={q}>
                  <b>{q}</b> · {String(v)}
                </p>
              ))}
            </details>
          </details>
      )}
      {[
        "awaiting approval",
        "awaiting user input",
        "paused",
        "failed",
        "ready to submit",
      ].includes(a.status) && (
        <button onClick={() => call("regenerate")}>Regenerate materials</button>
      )}
      {a.receipt && (
        <section aria-label="Confirmation">
          <p className="receipt">Verified receipt · {a.receipt}</p>
          {proof ? (
            <details>
              <summary>Confirmation screenshot</summary>
              <img
                className="capture"
                src={api + "/screenshots/" + proof.id}
                alt={
                  a.live
                    ? "Offline rendering of the verified employer confirmation"
                    : "Verified simulator confirmation page"
                }
              />
              <a
                href={api + "/screenshots/" + proof.id}
                target="_blank"
                rel="noreferrer"
              >
                Open full-size screenshot
              </a>
            </details>
          ) : (
            <small>
              {s.sessions.some(
                (x) => x.application_id === id && x.capture_pending,
              )
                ? "Preparing confirmation screenshot."
                : "Confirmation screenshot unavailable."}
            </small>
          )}
        </section>
      )}
      <div className="toolbar">
        {(a.status === "paused"
          ? ["resume", "cancel"]
          : a.status === "failed"
            ? ["retry", "cancel"]
            : a.status === "submitted"
              ? ["withdraw"]
              : [
                    "queued",
                    "preparing",
                    "awaiting approval",
                    "awaiting user input",
                  ].includes(a.status)
                ? a.status === "awaiting user input" &&
                  ["interruption", "sign-in"].includes(r?.kind || "")
                  ? ["retry", "pause", "cancel"]
                  : ["prioritize", "pause", "cancel"]
                : []
        ).map((op) => (
          <button key={op} onClick={() => call(op)}>
            {pretty(op)}
          </button>
        ))}
      </div>
      <details>
        <summary>Application timeline</summary>
      <ul className="timeline">
        {s.events
          .filter((e) => e.application_id === id)
          .reverse()
          .map((e) => (
            <li key={e.id}>
              <strong>{pretty(e.status)}</strong>
              <small>
                {date(e.created)} · {e.message}
              </small>
            </li>
          ))}
      </ul>
      </details>
    </div>
  );
}
export function Applications({ history = false }: { history?: boolean }) {
  const { s, modal, act } = useApp();
  const list = history ? s.applications : queueRows(s.applications);
  const [selected, select] = useState<number[]>([]);
  return (
    <Panel
      title={history ? "Application timeline" : "Work queue"}
      action={
        !history && selected.length > 0 ? (
          <button
            onClick={async () => {
              for (const id of selected) {
                const row = s.applications.find((x) => x.id === id);
                if (row?.status === "awaiting approval")
                  await act("application", {
                    id,
                    op: "approve",
                    revision: row.revision,
                  });
              }
              select([]);
            }}
          >
            Approve {selected.length} applications
          </button>
        ) : (
          <Badge>{list.length} applications</Badge>
        )
      }
    >
      <Table
        headers={[
          ...(history ? [] : ["Select"]),
          "Opportunity",
          "Status",
          "Source",
          "Created",
          "Review",
        ]}
        rows={list.map((a: Row) => {
          const j = s.jobs.find((x) => x.id === a.job_id)!;
          return [
            ...(history
              ? []
              : [
                  <input
                    key="sel"
                    aria-label={"Select " + j.title}
                    type="checkbox"
                    disabled={a.status !== "awaiting approval"}
                    checked={selected.includes(a.id)}
                    onChange={(e) =>
                      select(
                        e.target.checked
                          ? [...selected, a.id]
                          : selected.filter((i) => i !== a.id),
                      )
                    }
                  />,
                ]),
            <span key="title">
              <strong>{j.title}</strong>
              <small>{j.employer}</small>
            </span>,
            <Badge
              key="s"
              tone={a.status.includes("awaiting") ? "amber" : "green"}
            >
              {pretty(a.status)}
            </Badge>,
            a.demo ? "Demo" : "Personal",
            date(a.created),
            <button
              key="review"
              onClick={() =>
                modal("Application review", <ApplicationDetail id={a.id} />)
              }
            >
              Open
            </button>,
          ];
        })}
        empty={history ? "No application history yet" : "Your queue is clear"}
      />
    </Panel>
  );
}
export function Sessions() {
  const { s, modal } = useApp();
  return (
    <Panel title="Recorded browser sessions">
      <Table
        headers={["Application", "Outcome", "Date", "Capture"]}
        rows={s.sessions.map((v) => [
          "#" + v.application_id,
          pretty(v.stage),
          date(v.created),
          v.capture ? (
            <button
              key="shot"
              onClick={() =>
                modal(
                  "Browser capture",
                  <img
                    className="capture"
                    alt={"Application capture at " + v.stage}
                    src={api + "/screenshots/" + v.id}
                  />,
                )
              }
            >
              View capture
            </button>
          ) : (
            "Unavailable"
          ),
        ])}
      />
    </Panel>
  );
}
export function Interviews() {
  const { s, act } = useApp();
  const confirmed = s.applications.filter((a) => a.receipt);
  return (
    <>
      <Panel title="Record an interview or sample message">
        <div className="pad">
          {confirmed.length ? (
            <Form
              submit="Record update"
              onSubmit={async (f) => {
                await act(
                  String(f.get("kind")),
                  Object.fromEntries(f),
                  "Activity recorded",
                );
              }}
            >
              <div className="formgrid">
                <Field label="Application">
                  <select name="id">
                    {confirmed.map((a) => (
                      <option key={a.id} value={a.id}>
                        {s.jobs.find((j) => j.id === a.job_id)?.title}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Update type">
                  <select name="kind">
                    <option value="interview">Interview</option>
                    <option value="mock-email">Classify mock email</option>
                  </select>
                </Field>
                <Field label="Scheduled time">
                  <input type="datetime-local" name="scheduled" />
                </Field>
              </div>
              <Field label="Notes or mock message">
                <textarea name="memo" required />
              </Field>
            </Form>
          ) : (
            <Empty title="No confirmed applications yet" />
          )}
        </div>
      </Panel>
      <Panel title="Follow-up reminders">
        <div className="pad">
          {s.applications.length > 0 && (
            <Form
              submit="Set reminder"
              onSubmit={async (f) => {
                await act(
                  "remind",
                  {
                    id: Number(f.get("aid")),
                    due: new Date(String(f.get("due"))).toISOString(),
                  },
                  "Reminder scheduled",
                );
              }}
            >
              <div className="formgrid">
                <Field label="Application">
                  <select name="aid">
                    {s.applications.map((a) => (
                      <option key={a.id} value={a.id}>
                        {s.jobs.find((j) => j.id === a.job_id)?.title}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Remind me at">
                  <input type="datetime-local" name="due" required />
                </Field>
              </div>
            </Form>
          )}
        </div>
        <Table
          headers={["Application", "Due", "Status"]}
          rows={s.reminders.map((r: Row) => [
            "#" + r.application_id,
            new Date(r.due).toLocaleString(),
            r.sent ? "Delivered" : "Scheduled",
          ])}
        />
      </Panel>
      <Panel title="Read-only mailbox">
        <div className="pad">
          {s.mailConnected ? (
            <>
              <Form
                submit="Find related messages"
                onSubmit={async (f) => {
                  await act(
                    "fetch-mail",
                    { id: f.get("application") },
                    "Mailbox checked",
                  );
                }}
              >
                <Field label="Application for mailbox search">
                  <select name="application" required>
                    {confirmed.map((a) => (
                      <option key={a.id} value={a.id}>
                        {s.jobs.find((j) => j.id === a.job_id)?.title}
                      </option>
                    ))}
                  </select>
                </Field>
              </Form>
              <button
                onClick={() =>
                  act("disconnect-mail", {}, "Local authorization removed")
                }
              >
                Disconnect mailbox
              </button>
            </>
          ) : s.mailConfigured ? (
            <button
              onClick={async () => {
                const r = await request("/mail/connect", {
                  method: "POST",
                  headers: { "X-CSRF-Token": s.csrf },
                });
                location.assign(r.url);
              }}
            >
              Connect Gmail read-only
            </button>
          ) : (
            <p>
              Mock email is available above. An operator can enable Gmail
              read-only access in deployment settings.
            </p>
          )}
        </div>
        <Table
          headers={["Subject", "Classification", "Action"]}
          rows={s.emails.map((m: Row) => [
            m.subject,
            pretty(m.classification),
            m.applied ? (
              "Recorded"
            ) : (
              <button
                key="apply"
                onClick={() =>
                  act("apply-message", { id: m.id }, "Message recorded")
                }
              >
                Confirm association
              </button>
            ),
          ])}
        />
      </Panel>
      <Panel title="Correspondence and interviews">
        <Table
          headers={["Application", "Type", "Scheduled", "Notes"]}
          rows={s.interviews.map((v) => [
            "#" + v.application_id,
            pretty(v.kind),
            v.scheduled || "—",
            v.memo,
          ])}
        />
      </Panel>
    </>
  );
}
export function Analytics() {
  const { s } = useApp(),
    [q, set] = useState({ start: "", end: "", origin: "all" }),
    [r, data] = useState<Row | null>(null),
    [error, err] = useState("");
  const params = new URLSearchParams(q).toString();
  useEffect(() => {
    let alive = true;
    request("/analytics?" + params)
      .then((v) => {
        if (alive) data(v);
      })
      .catch((e) => err(e.message));
    return () => {
      alive = false;
    };
  }, [params, s.events.length, s.jobs.length]);
  return (
    <>
      <div className="panel pad formgrid">
        {(["start", "end"] as const).map((k) => (
          <Field key={k} label={pretty(k) + " date"}>
            <input
              type="date"
              value={q[k]}
              onChange={(e) => set({ ...q, [k]: e.target.value })}
            />
          </Field>
        ))}
        <Field label="Data origin">
          <select
            value={q.origin}
            onChange={(e) => set({ ...q, origin: e.target.value })}
          >
            <option value="all">All activity</option>
            <option value="demo">Demo</option>
            <option value="personal">Personal</option>
          </select>
        </Field>
        <a
          className="secondary"
          href={api + "/analytics?" + params + "&fmt=csv"}
        >
          <Download size={16} /> Export CSV
        </a>
      </div>
      {error && <p role="alert">{error}</p>}
      {r && (
        <>
          <div className="metrics extended">
            {Object.entries(r)
              .filter(([, v]) => typeof v !== "object" || v === null)
              .map(([k, v]) => (
                <div key={k}>
                  <small>{pretty(k)}</small>
                  <strong>
                    {v === null
                      ? "—"
                      : String(v) + (k.includes("rate") ? "%" : "")}
                  </strong>
                </div>
              ))}
          </div>
          <p className="muted">
            Time saved assumes 10 minutes per prepared application. Counts
            include verified receipts for the selected records. Rates use
            confirmed and failed application outcomes.
          </p>
          <div className="jobgrid">
            {[
              "employer",
              "category",
              "source",
              "over_time",
              "missing",
              "failures",
            ].map((k) => (
              <Panel key={k} title={pretty(k)}>
                <Table
                  headers={["Group", "Count"]}
                  rows={Object.entries(r[k]).map(([a, b]) => [a, String(b)])}
                  empty="No activity in this range"
                />
              </Panel>
            ))}
          </div>
        </>
      )}
    </>
  );
}
