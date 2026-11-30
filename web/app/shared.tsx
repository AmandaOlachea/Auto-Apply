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
export function Org({ job }: { job: Row }) {
  const colors = ["mint", "iris", "sand", "blue", "rose", "moss"];
  return (
    <span aria-hidden="true" className={"org " + colors[(job.id - 1) % 6]}>
      {job.employer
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
