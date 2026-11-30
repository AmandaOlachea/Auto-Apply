"use client";
import { useEffect, useState } from "react";
import { Bell, Check, Download, Shield } from "lucide-react";
import {
  api,
  Badge,
  Empty,
  Field,
  Form,
  Panel,
  Table,
  date,
  request,
  useApp,
} from "./shared";
import { pretty } from "./model.mjs";
import { ApplicationDetail } from "./activity";
export function Notices() {
  const { s, act, modal } = useApp();
  const open = (id: number) =>
    modal("Application review", <ApplicationDetail id={id} />);
  return (
    <Panel
      title="Review inbox and updates"
      action={
        <button onClick={() => act("read", {}, "Notifications marked as read")}>
          Mark all read
        </button>
      }
    >
      {s.reviews
        .filter((r) => !r.resolved)
        .map((r) => (
          <div className="notice" key={"r" + r.id}>
            <Bell size={17} />
            <div className="grow">
              <strong>{pretty(r.kind)}</strong>
              <p>{r.prompt}</p>
            </div>
            <button onClick={() => open(r.application_id)}>Review</button>
          </div>
        ))}
      {s.notifications
        .slice()
        .reverse()
        .map((n) => (
          <div className="notice" key={n.id}>
            <span className={n.read ? "muted" : "accent"}>
              <Bell size={17} />
            </span>
            <div>
              <strong>{n.message}</strong>
              <small>
                {date(n.created)} · {n.read ? "Read" : "Unread"}
              </small>
              {n.confirmed_application_id && (
                <button onClick={() => open(n.confirmed_application_id)}>
                  View confirmation
                </button>
              )}
            </div>
          </div>
        ))}
      {!s.notifications.length && <Empty title="No notifications yet" />}
    </Panel>
  );
}
export function Settings() {
  const { s, act, modal, close } = useApp();
  const [test, setTest] = useState("");
  const [providerKind, setProviderKind] = useState(s.provider.kind);
  const cloud = providerKind === "openai" || providerKind === "compatible";
  const [workspaceAddress, setWorkspaceAddress] = useState("");
  useEffect(() => {
    if (window.location.protocol === "https:") {
      setWorkspaceAddress(window.location.origin);
    }
  }, []);
  return (
    <>
      <Panel title="Application controls">
        <div className="pad">
          <Form
            onSubmit={async (f) => {
              await act(
                "settings",
                {
                  ...Object.fromEntries(f),
                  automatic_opt_in: f.has("automatic_opt_in"),
                  notification_channel: f.get("notification_channel") || "off",
                  live: f.has("live"),
                  auto_queue: f.has("auto_queue"),
                },
                "Controls saved",
              );
            }}
          >
            <div className="formgrid">
              <Field label="Execution mode">
                <select name="mode" defaultValue={s.options.mode}>
                  {["manual", "assisted", "automatic"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </Field>
              <Field label="Daily limit">
                <input
                  name="daily_limit"
                  type="number"
                  min="1"
                  max="100"
                  defaultValue={s.options.daily_limit}
                />
              </Field>
              <Field label="Screenshot retention (days)">
                <input
                  type="number"
                  name="retention_days"
                  min="1"
                  max="365"
                  defaultValue={s.options.retention_days}
                />
              </Field>
            </div>
            <label>
              <input
                type="checkbox"
                name="automatic_opt_in"
                defaultChecked={s.options.automatic_opt_in}
              />{" "}
              I authorize submission without final review in automatic mode
            </label>
            <label>
              <input
                type="checkbox"
                name="auto_queue"
                defaultChecked={s.options.auto_queue}
              />{" "}
              Automatically queue eligible matches using my latest résumé
            </label>
            <label>
              <input
                type="checkbox"
                name="live"
                disabled={!s.liveAvailable || s.user.demo}
                defaultChecked={s.options.live}
              />{" "}
              Send applications to verified employer destinations
            </label>
            {!s.liveAvailable && (
              <p>
                Employer submission requires a configured live route. Current
                destination is the local simulator.
              </p>
            )}
            <p>
              External alerts require a configured mail sender or Google Chat
              webhook. Alerts direct you back to your private workspace.
            </p>
            <Field label="Review notifications">
              <select
                disabled={s.user.demo}
                name="notification_channel"
                defaultValue={s.options.notification_channel || "off"}
              >
                <option value="off">In-app only</option>
                <option value="email">Email</option>
                <option value="google_chat">Google Chat</option>
              </select>
            </Field>
          </Form>
        </div>
      </Panel>
      <Panel title="AI provider">
        <div className="pad">
          <Form
            onSubmit={async (f) => {
              await act(
                "provider",
                Object.fromEntries(f),
                "Provider settings saved",
              );
            }}
          >
            <div className="formgrid">
              <Field label="Provider">
                <select name="kind" value={providerKind} onChange={(e) => setProviderKind(e.target.value)}>
                  {["mock", "ollama", "openai", "compatible"].map((x) => (
                    <option key={x}>{x}</option>
                  ))}
                </select>
              </Field>
              {[
                "model",
                "base_url",
                "timeout",
                "retries",
                ...(cloud ? ["monthly_budget", "price_per_million"] : []),
              ].map((k) => (
                <Field
                  key={k}
                  label={
                    pretty(k) +
                    (k.includes("budget") || k.includes("price")
                      ? " (USD)"
                      : "")
                  }
                >
                  <input name={k} defaultValue={s.provider[k]} />
                </Field>
              ))}
              {providerKind !== "mock" && (cloud || s.provider.has_key || s.provider.base_url !== "http://ollama:11434") && <Field label="API key (optional)">
                <input
                  name="key"
                  type="password"
                  autoComplete="new-password"
                  placeholder={s.provider.has_key ? "Key configured" : ""}
                />
              </Field>}
            </div>
          </Form>
          <div className="toolbar">
            <button
              onClick={async () => {
                const r = await act("test-provider");
                setTest(r?.status || "");
              }}
            >
              Test connection
            </button>
            <small role="status">{test}</small>
          </div>
          <p>
            {s.provider.kind === "ollama" && s.provider.base_url === "http://ollama:11434"
              ? "Local model on your server · No per-token API fee"
              : `${s.aiUsage.length} recorded requests · Estimated API cost $${s.aiUsage.reduce((n, v) => n + v.cost, 0).toFixed(4)}`}
          </p>
        </div>
      </Panel>
      <Panel title="Android app">
        <div className="pad">
          <p>
            Install AutoApply on Android 10 or later. Enter your private HTTPS
            workspace address and sign in with the same personal account on both
            devices. Each demo opens a separate sample workspace.
          </p>
          {workspaceAddress && (
            <Field label="Workspace address for Android">
              <input
                readOnly
                value={workspaceAddress}
                onFocus={(e) => e.target.select()}
              />
            </Field>
          )}
          <a className="secondary" href="/downloads/AutoApply.apk" download>
            <Download size={16} /> Download Android APK
          </a>
        </div>
      </Panel>
      <Panel title="Account data">
        <div className="pad toolbar">
          <a className="secondary" href={api + "/export"}>
            <Download size={16} /> Export account
          </a>
          <button
            className="danger"
            onClick={() =>
              modal(
                "Delete account",
                <Form
                  submit="Delete my account"
                  onSubmit={async (f) => {
                    await act("delete-account", Object.fromEntries(f));
                    close();
                    location.reload();
                  }}
                >
                  <p>
                    This removes your profile, documents and application records
                    from the active database.
                  </p>
                  <Field label="Type DELETE to confirm">
                    <input required name="confirmation" pattern="DELETE" />
                  </Field>
                </Form>,
              )
            }
          >
            Delete account
          </button>
        </div>
      </Panel>
    </>
  );
}
export function Health() {
  const { s } = useApp();
  const [h, set] = useState<Record<string, string>>({});
  useEffect(() => {
    request("/health")
      .then(set)
      .catch(() => set({ database: "unavailable" }));
  }, []);
  return (
    <>
      <Panel title="Service health">
        <Table
          headers={["Component", "Status"]}
          rows={Object.entries(h)
            .map(([k, v]) => [pretty(k), v])
            .concat([
              ["AI provider", s.provider.kind],
              ["Application mode", s.options.mode],
              [
                "Last browser activity",
                s.sessions[0]?.created || "No recorded sessions",
              ],
            ])}
        />
      </Panel>
      <Panel title="Recent source runs">
        <Table
          headers={["Source", "Result", "Recorded"]}
          rows={s.searchHistory
            .slice(-10)
            .reverse()
            .map((r) => [r.source, r.result, date(r.created)])}
        />
      </Panel>
    </>
  );
}
