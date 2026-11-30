"use client";
import {
  createContext,
  useContext,
  useRef,
  useEffect,
  useState,
  ReactNode,
} from "react";
import {
  ArrowUpRight,
  Check,
  ChevronRight,
  FolderOpen,
  LoaderCircle,
  MapPin,
  X,
} from "lucide-react";
import { pretty } from "./model.mjs";

// Dynamic JSON fields also carry provider-specific qualifications and metadata.
export type Row = Record<string, any>;
export type State = Record<string, any> & {
  jobs: Row[];
  applications: Row[];
  facts: Row[];
  events: Row[];
  reviews: Row[];
  sessions: Row[];
  answers: Row[];
  sources: Row[];
  postingLinks: Row[];
  resumes: Row[];
  versions: Row[];
  saved: Row[];
  notifications: Row[];
  interviews: Row[];
  searchHistory: Row[];
  aiUsage: Row[];
};
export const api = "/api/v1";
export async function request(path: string, opts: RequestInit = {}) {
  const res = await fetch(api + path, { cache: "no-store", ...opts });
  if (!res.ok) {
    const data = await res.json().catch(() => ({}));
    throw new Error(
      typeof data.detail === "string"
        ? data.detail
        : "Request failed (" + res.status + ")",
    );
  }
  return res.json();
}
export const Ctx = createContext<any>(null);
export function useApp(): {
  s: State;
  go: (p: string) => void;
  act: (name: string, b?: Row, msg?: string) => Promise<any>;
  refresh: () => Promise<void>;
  notify: (msg: string) => void;
  modal: (title: string, node: ReactNode) => void;
  close: () => void;
  busy: boolean;
} {
  return useContext(Ctx);
}
export function Field({
  label,
  children,
}: {
  label: string;
  children: ReactNode;
}) {
  return (
    <label className="field">
      <span>{label}</span>
      {children}
    </label>
  );
}
export function Empty({
  title,
  children,
}: {
  title: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <FolderOpen size={25} />
      <strong>{title}</strong>
      {children && <div>{children}</div>}
    </div>
  );
}
export function Badge({
  children,
  tone = "",
}: {
  children: ReactNode;
  tone?: string;
}) {
  return <span className={"badge " + tone}>{children}</span>;
}
export function Panel({
  title,
  action,
  children,
}: {
  title?: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="panel">
      {title && (
        <header className="panelhead">
          <h2>{title}</h2>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}
export function Modal({
  title,
  children,
  onClose,
}: {
  title: string;
  children: ReactNode;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const d = ref.current;
    const active = document.activeElement as HTMLElement;
    d?.showModal();
    return () => {
      d?.close();
      active?.focus();
    };
  }, []);
  return (
    <dialog ref={ref} onCancel={onClose} aria-labelledby="dialog-title">
      <header className="panelhead">
        <h2 id="dialog-title">{title}</h2>
        <button className="icon" aria-label="Close dialog" onClick={onClose}>
          <X size={20} />
        </button>
      </header>
      <div className="dialogbody">{children}</div>
    </dialog>
  );
}
export function Form({
  children,
  onSubmit,
  submit = "Save changes",
}: {
  children: ReactNode;
  onSubmit: (f: FormData) => unknown;
  submit?: string;
}) {
  const [pending, setPending] = useState(false),
    [error, setError] = useState("");
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (pending) return;
        const f = new FormData(e.currentTarget);
        setPending(true);
        setError("");
        try {
          await onSubmit(f);
        } catch (err) {
          setError((err as Error).message);
        } finally {
          setPending(false);
        }
      }}
      className="form"
    >
      {children}
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <button className="primary" disabled={pending}>
        {pending ? <LoaderCircle size={16} /> : <Check size={16} />} {submit}
      </button>
    </form>
  );
}
const employerIcons: Record<string, string> = {
  "ashby:neon": "https://neon.com/favicon/favicon.svg",
  "ashby:mux": "https://www.mux.com/favicon.ico?favicon.1q3rcv3wpya2b.ico",
  "ashby:clerk": "https://clerk.com/v2/favicon.ico",
  "greenhouse:calendly": "https://calendly.com/media/favicon/icon.svg",
  "greenhouse:khanacademy": "https://www.khanacademy.org/favicon.ico",
  "greenhouse:netlify": "https://www.netlify.com/favicon/v2/favicon.ico",
  "greenhouse:airtable": "https://www.airtable.com/favicon.ico",
  "ashby:railway": "https://railway.com/favicon.ico",
  "ashby:zapier": "https://zapier.com/favicon.ico",
  "ashby:posthog": "https://posthog.com/favicon-32x32.png?v=b269535480be66be70f82b8086587ec6",
  "greenhouse:cockroachlabs": "https://www.cockroachlabs.com/icon1.png?38190d312b196e2c",
  "ashby:resend": "https://resend.com/static/favicons/favicon-marketing.ico?v=1",
  "greenhouse:codepath": "https://www.codepath.org/hubfs/codepath-1x1_solid-dark.png",
  "greenhouse:squarespace": "https://images.squarespace-cdn.com/content/5134cbefe4b0c6fb04df8065/1541453017272-VW5DX9K6F21C7VZZTZYR/sqsp-favicon.ico?content-type=image%2Fx-icon",
  "greenhouse:betterment": "https://www.betterment.com/hubfs/Graphics/shared-assets/Favicon-navy-circle.png",
  "greenhouse:flatironhealth": "https://flatiron.com/hubfs/favicon-3.ico",
  "ashby:linear": "https://linear.app/favicon.ico?v=2",
  "ashby:webflow": "https://cdn.prod.website-files.com/686294e263eb7e215bd232f7/686d53ceda66a40cb6b6d546_favicon.png",
  "greenhouse:launchdarkly": "https://launchdarkly.com/favicon.ico",
  "greenhouse:coursera": "https://d3njjcbhbojbot.cloudfront.net/web/images/favicons/apple-touch-icon-v2-57x57.png",
  "greenhouse:newrelic": "https://newrelic.com/themes/custom/erno/assets/images/metadata/favicon.ico",
  "ashby:render": "https://render.com/icon.svg?icon.00d01gt742wgb.svg?dpl=bfa358770918",
  "ashby:sentry": "https://sentry.io/favicon.ico",
  "ashby:docker": "https://www.docker.com/favicon.ico",
  "greenhouse:pagerduty": "https://www.pagerduty.com/favicon.ico?favicon.35a0m9dn1h52c.ico",
  "greenhouse:dropbox": "https://cfl.dropboxstatic.com/static/metaserver/static/images/favicon.ico",
  "ashby:modal": "https://modal.com/assets/favicon.ico",
  "greenhouse:duolingo": "https://d35aaqx5ub95lt.cloudfront.net/images/duolingo-touch-icon2.png",
  "greenhouse:recordedfuture": "https://www.recordedfuture.com/favicon.ico",
  "ashby:vanta": "https://cdn.prod.website-files.com/64009032676f24f376f002fc/6a8611e08f776b721ca750c9_ilma-favicon.png",
  "ashby:1password": "https://1password.com/favicon.ico",
  "ashby:supabase": "https://supabase.com/favicon/favicon.ico",
  "greenhouse:vercel": "https://assets.vercel.com/image/upload/q_auto/front/favicon/vercel/favicon.ico",
  "ashby:cursor": "https://cursor.com/marketing-static/favicon-light.ico",
  "ashby:langchain": "https://cdn.prod.website-files.com/65b8cd72835ceeacd4449a53/69a17e4a429d54e956e2a763_favicon.png",
  "lever:spotify": "https://open.spotifycdn.com/cdn/images/favicon32.b64ecc03.png",
  "ashby:elevenlabs": "https://elevenlabs.io/favicon.ico?9c55860cee08706b",
  "greenhouse:twilio": "https://www.twilio.com/content/dam/twilio-com/core-assets/social/apple-touch-icon.png",
  "greenhouse:intercom": "https://www.intercom.com/intercom-marketing-site/favicons/favicon.ico",
  "greenhouse:grafanalabs": "https://grafana.com/favicon.ico?67f0da79a12facce",
  "ashby:plaid": "https://plaid.com/assets/img/favicons/apple-touch-icon.png",
  "greenhouse:robinhood": "https://robinhood.com/us/en/rh_favicon_32.png?v=2024",
  "ashby:notion": "https://www.notion.com/front-static/shared/logos/block-sticker.svg",
  "ashby:ramp": "https://ramp.com/favicon.ico?favicon.1drlcmj-8oww8.ico",
  "greenhouse:fivetran": "https://cdn.prod.website-files.com/6130fa1501794ed4d11867ba/6a106678b524f3ffeb0e6bc5_Light%20Favicon.png",
  "greenhouse:affirm": "https://www.affirm.com/favicon.ico",
  "greenhouse:gitlab": "https://about.gitlab.com/images/ico/favicon.ico",
  "lever:zoox": "https://zoox.com/common/favicons/favicon-16x16.png",
  "lever:palantir": "https://www.palantir.com/favicon.ico"
};

export function Org({ job }: { job: Row }) {
  const icon = (job.sources || [job.source]).map((source: string) => employerIcons[source]).find(Boolean);
  const [failed, setFailed] = useState<string>();
  const colors = ["mint", "iris", "sand", "blue", "rose", "moss"];
  return (
    <span aria-hidden="true" className={"org " + colors[(job.id - 1) % 6]}>
      {icon && failed !== icon ? <img src={icon} alt="" width={32} height={32} loading="lazy" referrerPolicy="no-referrer" style={{ objectFit: "contain" }} onError={() => setFailed(icon)} /> : job.employer
        .split(/\s+/)
        .filter((x: string) => x !== "&")
        .slice(0, 2)
        .map((x: string) => x[0])
        .join("")}
    </span>
  );
}
export function JobRow({ job, open }: { job: Row; open: () => void }) {
  return (
    <button className="jobrow" onClick={open}>
      <Org job={job} />
      <span className="grow">
        <strong>{job.title}</strong>
        <small>
          {job.employer} <span>·</span> {pretty(job.workplace)}
        </small>
      </span>
      <span className="score">
        {job.match?.score ?? 0}
        <small>/100</small>
      </span>
      <ChevronRight size={17} />
    </button>
  );
}
export const date = (v: string) =>
  new Date(v).toLocaleDateString(undefined, { month: "short", day: "numeric" });
export const money = (v: number) =>
  new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(v);
export function Table({
  headers,
  rows,
  empty = "No records yet",
}: {
  headers: string[];
  rows: ReactNode[][];
  empty?: string;
}) {
  if (!rows.length) return <Empty title={empty} />;
  return (
    <div className="scroller">
      <table>
        <thead>
          <tr>
            {headers.map((h) => (
              <th key={h}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i}>
              {row.map((x, j) => (
                <td key={j}><span className="mobile-field-name" aria-hidden="true">{headers[j]}</span>{x}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
export function LinkButton({
  onClick,
  children,
}: {
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button className="textbtn" onClick={onClick}>
      {children}
      <ArrowUpRight size={14} />
    </button>
  );
}
export function textareaList(v: string) {
  return v
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);
}
