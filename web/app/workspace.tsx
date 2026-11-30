"use client";
import { ReactNode, useCallback, useEffect, useRef, useState } from "react";
import {
  Activity,
  ArrowRight,
  ArrowUpRight,
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  BriefcaseBusiness,
  CalendarDays,
  Check,
  ChevronRight,
  CircleHelp,
  Compass,
  FileText,
  FolderClock,
  Inbox,
  Layers,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  PanelTop,
  Search,
  Settings2,
  ShieldCheck,
  Sparkles,
  Sun,
  UserRound,
  X,
} from "lucide-react";
import { Ctx, Field, Form, Modal, Row, State, request } from "./shared";
import { pages, slug } from "./model.mjs";
import { Dashboard, Discover } from "./jobs";
import { Answers, Profile, Resumes } from "./candidate";
import { Analytics, Applications, Interviews, Sessions } from "./activity";
import { Health, Notices, Settings } from "./settings";
const icons = [
  LayoutDashboard,
  Compass,
  Sparkles,
  Inbox,
  FolderClock,
  FileText,
  UserRound,
  BookOpen,
  PanelTop,
  CalendarDays,
  BarChart3,
  Bell,
  Settings2,
  Activity,
];
const groups = [
  ["Workspace", [0, 1, 2, 3, 4]],
  ["Candidate", [5, 6, 7]],
  ["Activity", [8, 9, 10, 11]],
  ["System", [12, 13]],
] as const;
const sub = [
  "Your job search in one place.",
  "Discover, import, and organize opportunities.",
  "Explore roles ranked against your verified profile.",
  "Prepare applications and resolve outstanding reviews.",
  "Track application outcomes and verified receipts.",
  "Manage documents, versions, and extracted facts.",
  "Maintain the verified information used in applications.",
  "Manage approved answers and their sources.",
  "Inspect browser session outcomes and available captures.",
  "Track interviews and recruiter correspondence.",
  "Measure your search and application activity.",
  "Review messages and requests for input.",
  "Manage execution, privacy, and AI preferences.",
  "Inspect local services and recent activity.",
];
function Brand() {
  return (
    <div className="brand">
      <span className="brandmark">
        <Layers size={21} strokeWidth={2.5} />
      </span>
      AutoApply
    </div>
  );
}
function Login({ reload }: { reload: () => Promise<void> }) {
  const [mode, set] = useState("login"),
    [err, error] = useState(""),
    [working, busy] = useState(false);
  const auth = async (action: string, b: Row) => {
    busy(true);
    error("");
    try {
      await request("/auth/" + action, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(b),
      });
      await reload();
    } catch (e) {
      error((e as Error).message);
    } finally {
      busy(false);
    }
  };
  return (
    <main className="login">
      <div className="loginbox">
        <Brand />
        <div className="loginhead">
          <span className="eyebrow">CAREER WORKSPACE</span>
          <h1>{mode === "login" ? "Welcome back." : "Create your account."}</h1>
          <p>
            Discover roles, prepare applications, and review what gets sent.
          </p>
        </div>
        <Form
          submit={mode === "login" ? "Sign in" : "Create account"}
          onSubmit={(f) => auth(mode, Object.fromEntries(f))}
        >
          <Field label="Email address">
            <input name="email" type="email" autoComplete="username" required />
          </Field>
          <Field label="Password">
            <input
              name="password"
              type="password"
              minLength={12}
              maxLength={256}
              autoComplete={
                mode === "login" ? "current-password" : "new-password"
              }
              required
              placeholder="At least 12 characters"
            />
          </Field>
        </Form>
        {err && (
          <p role="alert" className="error">
            {err}
          </p>
        )}
        <div className="loginlinks">
          <button onClick={() => set(mode === "login" ? "register" : "login")}>
            {mode === "login" ? "Create an account" : "Back to sign in"}
          </button>
          <button disabled={working} onClick={() => auth("demo", {})}>
            Explore demo <ArrowUpRight size={15} />
          </button>
        </div>
        <small className="secure">
          <ShieldCheck size={15} /> Private, self-hosted workspace
        </small>
      </div>
    </main>
  );
}
export default function Workspace() {
  const [s, set] = useState<State | null>(null),
    [starting, start] = useState(true),
    [fault, fail] = useState(""),
    [page, pageSet] = useState("Dashboard"),
    [drawer, draw] = useState(false),
    [dialog, dlg] = useState<{ title: string; node: ReactNode } | null>(null),
    [toast, msg] = useState(""),
    [dark, theme] = useState(false),
    [pending, busy] = useState(false);
  const active = useRef(0);
  const refresh = useCallback(async () => {
    const id = ++active.current;
    try {
      const r = await request("/state");
      if (id === active.current) {
        set(r);
        fail("");
      }
    } catch (e) {
      if (id !== active.current) return;
      if ((e as Error).message === "Please sign in.") set(null);
      else fail((e as Error).message);
    } finally {
      start(false);
    }
  }, []);
  useEffect(() => {
    refresh();
    theme(localStorage.getItem("autoapply-theme") === "dark");
    const sync = () => {
      pageSet(
        pages.find((p) => slug(p) === location.hash.slice(1)) || "Dashboard",
      );
      draw(false);
    };
    sync();
    window.addEventListener("hashchange", sync);
    return () => window.removeEventListener("hashchange", sync);
  }, [refresh]);
  useEffect(() => {
    if (!drawer) return;
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        draw(false);
        requestAnimationFrame(() =>
          document.querySelector<HTMLButtonElement>(".mobile.icon")?.focus(),
        );
      }
    };
    document.querySelector<HTMLElement>("aside nav a.current")?.focus();
    window.addEventListener("keydown", escape);
    return () => window.removeEventListener("keydown", escape);
  }, [drawer]);
  useEffect(() => {
    document.documentElement.dataset.theme = dark ? "dark" : "light";
  }, [dark]);
  useEffect(() => {
    if (!s) return;
    const refreshVisible = () => {
      if (!document.hidden) refresh();
    };
    const timer = setInterval(refreshVisible, 4000);
    document.addEventListener("visibilitychange", refreshVisible);
    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", refreshVisible);
    };
  }, [!!s, refresh]);
  useEffect(() => {
    if (!toast) return;
    const timer = setTimeout(() => msg(""), 4200);
    return () => clearTimeout(timer);
  }, [toast]);
  const go = (p: string) => {
    location.hash = slug(p);
    pageSet(p);
    draw(false);
    dlg(null);
    window.scrollTo(0, 0);
  };
  const act = async (name: string, b: Row = {}, success = "") => {
    busy(true);
    try {
      const r = await request("/actions/" + name, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-CSRF-Token": s?.csrf || "",
        },
        body: JSON.stringify(b),
      });
      await refresh();
      if (success || r.message) msg(success || r.message);
      return r;
    } catch (e) {
      msg((e as Error).message);
      throw e;
    } finally {
      busy(false);
    }
  };
  const modal = (title: string, node: ReactNode) => dlg({ title, node });
  if (starting)
    return (
      <main className="login">
        <Brand />
        <p role="status">Opening workspace…</p>
      </main>
    );
  if (fault && !s)
    return (
      <main className="login">
        <Brand />
        <p role="alert">{fault}</p>
        <button onClick={refresh}>Retry connection</button>
      </main>
    );
  if (!s) return <Login reload={refresh} />;
  const ix = pages.indexOf(page);
  const content = [
    <Dashboard />,
    <Discover />,
    <Discover recommended />,
    <Applications />,
    <Applications history />,
    <Resumes />,
    <Profile />,
    <Answers />,
    <Sessions />,
    <Interviews />,
    <Analytics />,
    <Notices />,
    <Settings />,
    <Health />,
  ][ix];
  return (
    <Ctx.Provider
      value={{
        s,
        refresh,
        go,
        act,
        notify: msg,
        modal,
        close: () => dlg(null),
        busy: pending,
      }}
    >
      <a
        className="skip"
        href="#main"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("main")?.focus();
        }}
      >
        Skip to content
      </a>
      <div className="shell">
        {drawer && (
          <button
            className="backdrop"
            aria-label="Close navigation"
            onClick={() => draw(false)}
          />
        )}
        <aside className={drawer ? "opened" : ""}>
          <Brand />
          <div className="workspace-id">
            <span className="wsicon">
              <BriefcaseBusiness size={17} />
            </span>
            <div>
              <strong>Personal workspace</strong>
              <small>
                {s.user.demo ? "Demonstration" : "Private workspace"}
              </small>
            </div>
          </div>
          <nav aria-label="Main navigation">
            {groups.map(([label, ids]) => (
              <div key={label}>
                <div className="navlabel">{label}</div>
                {ids.map((i) => {
                  const Icon = icons[i];
                  return (
                    <a
                      key={i}
                      className={ix === i ? "current" : ""}
                      aria-current={ix === i ? "page" : undefined}
                      href={"#" + slug(pages[i])}
                      onClick={() => go(pages[i])}
                    >
                      <Icon size={17} />
                      {pages[i]}
                      {i === 3 &&
                        s.reviews.filter((r) => !r.resolved).length > 0 && (
                          <i>{s.reviews.filter((r) => !r.resolved).length}</i>
                        )}
                    </a>
                  );
                })}
              </div>
            ))}
          </nav>
          <div className="userline">
            <span className="avatar">
              {(s.profile.name || s.user.email).slice(0, 1).toUpperCase()}
            </span>
            <div>
              <strong>{s.profile.name || "My account"}</strong>
              <small>{s.user.demo ? "Demo account" : "Local account"}</small>
            </div>
            <button
              className="icon"
              aria-label="Sign out"
              onClick={async () => {
                await request("/auth/logout", {
                  method: "POST",
                  headers: { "X-CSRF-Token": s.csrf },
                });
                set(null);
                dlg(null);
              }}
            >
              <LogOut size={16} />
            </button>
          </div>
        </aside>
        <div className="body" inert={drawer}>
          <header className="topbar">
            <button
              className="mobile icon"
              aria-label="Open navigation"
              onClick={() => draw(!drawer)}
            >
              <Menu size={20} />
            </button>
            <span className="crumb">
              Workspace <ChevronRight size={13} /> <b>{page}</b>
            </span>
            <div className="topactions">
              <span className="modepill">
                <span className="dot" />
                {s.options.mode} mode
              </span>
              <button
                className="icon"
                aria-label={dark ? "Use light mode" : "Use dark mode"}
                onClick={() => {
                  localStorage.setItem(
                    "autoapply-theme",
                    dark ? "light" : "dark",
                  );
                  theme(!dark);
                }}
              >
                {dark ? <Sun size={18} /> : <Moon size={18} />}
              </button>
              <button
                className="icon"
                aria-label="Open notifications"
                onClick={() => go("Notifications")}
              >
                <Bell size={18} />
              </button>
            </div>
          </header>
          <main id="main" tabIndex={-1}>
            <div className="pagehead">
              <div>
                <div className="eyebrow">
                  {
                    groups.find(([, ids]) =>
                      (ids as readonly number[]).includes(ix),
                    )?.[0]
                  }
                </div>
                <h1>{page}</h1>
                <p>{sub[ix]}</p>
              </div>
              {s.user.demo && (
                <span className="demotag">
                  <span />
                  Demo data
                </span>
              )}
            </div>
            {fault && (
              <p role="alert" className="error">
                {fault}
              </p>
            )}
            {content}
          </main>
        </div>
      </div>
      {dialog && (
        <Modal title={dialog.title} onClose={() => dlg(null)}>
          {dialog.node}
        </Modal>
      )}
      {toast && (
        <div className="toast" role="status">
          {toast}
        </div>
      )}
    </Ctx.Provider>
  );
}
