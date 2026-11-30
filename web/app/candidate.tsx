"use client";
import { useState } from "react";
import { Check, Download, FileText, Plus, Upload } from "lucide-react";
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
import { pretty } from "./model.mjs";
const fields = [
  "name",
  "email",
  "phone",
  "location",
  "portfolio",
  "work_authorization",
  "sponsorship",
  "salary_expectation",
  "experience_level",
  "relocation",
];
const attributes: Record<string, string[]> = {
  background: [],
  employment: ["employer", "role", "start", "end"],
  education: ["institution", "degree", "field", "graduation"],
  certification: ["issuer", "credential", "issued", "expires"],
  skill: ["skill", "level"],
  project: ["project", "role", "url"],
  publication: ["title", "publisher", "date", "url"],
  portfolio: ["title", "url"],
};
const kinds = [
  "background",
  "employment",
  "education",
  "certification",
  "skill",
  "project",
  "publication",
  "portfolio",
];
function FactForm({ item = {} }: { item?: Row }) {
  const { act, close } = useApp();
  const [kind, setKind] = useState(item.kind || "employment");
  return (
    <Form
      onSubmit={async (f) => {
        await act(
          "fact",
          {
            ...Object.fromEntries(f),
            attributes: Object.fromEntries(
              attributes[kind].map((k) => [k, f.get("attr-" + k)]),
            ),
            id: item.id,
            verified: f.has("verified"),
          },
          "Fact saved",
        );
        close();
      }}
    >
      <Field label="Category">
        <select
          name="kind"
          value={kind}
          onChange={(e) => setKind(e.target.value)}
        >
          {kinds.map((k) => (
            <option key={k}>{k}</option>
          ))}
        </select>
      </Field>
      <div className="formgrid">
        {attributes[kind].map((k) => (
          <Field key={k} label={pretty(k)}>
            <input
              name={"attr-" + k}
              defaultValue={item.attributes?.[k] || ""}
            />
          </Field>
        ))}
      </div>
      <Field label="Candidate fact">
        <textarea name="text" required defaultValue={item.text} />
      </Field>
      <label>
        <input name="verified" type="checkbox" defaultChecked={item.verified} />{" "}
        I verified this fact
      </label>
    </Form>
  );
}
export function Profile() {
  const { s, act, modal, close } = useApp();
  return (
    <>
      <div className="toolbar">
        <a className="secondary" href={api + "/export?scope=profile"}>
          <Download size={16} /> Export profile
        </a>
        <button
          className="secondary"
          onClick={() =>
            modal(
              "Import structured profile",
              <Form
                submit="Import for review"
                onSubmit={async (f) => {
                  await act(
                    "import-profile",
                    JSON.parse(String(f.get("json"))),
                    "Imported for verification",
                  );
                  close();
                }}
              >
                <Field label="Profile export JSON">
                  <textarea name="json" rows={8} required />
                </Field>
              </Form>,
            )
          }
        >
          <Upload size={16} /> Import profile
        </button>
        <button
          className="secondary"
          onClick={() =>
            modal(
              "Add your background",
              <Form
                submit="Import background"
                onSubmit={async (f) => {
                  await act(
                    "about-me",
                    {
                      text: f.get("text"),
                      approve_intro: f.has("approve_intro"),
                    },
                    "Background imported for verification",
                  );
                  close();
                }}
              >
                <Field label="About me">
                  <textarea name="text" rows={9} maxLength={24000} required />
                </Field>
                <p>
                  Separate paragraphs with a blank line. Verify the facts you
                  want to include in your résumé.
                </p>
                <label>
                  <input name="approve_intro" type="checkbox" /> Use this exact
                  text as my reusable answer to “Tell us about yourself” (up to
                  2,000 characters). This updates that answer in my library.
                </label>
              </Form>,
            )
          }
        >
          Add About me
        </button>
      </div>
      <Panel
        title="Contact and work preferences"
        action={
          <Badge tone={s.profile.verified ? "green" : "amber"}>
            {s.profile.verified ? "Verified" : "Needs verification"}
          </Badge>
        }
      >
        <div className="pad">
          <Form
            onSubmit={async (f) => {
              await act(
                "profile",
                { ...Object.fromEntries(f), verified: f.has("verified") },
                "Profile saved",
              );
            }}
          >
            <div className="formgrid">
              {fields.map((k) => (
                <Field key={k} label={pretty(k)}>
                  <input
                    name={k}
                    type={k === "email" ? "email" : "text"}
                    defaultValue={s.profile[k] || ""}
                  />
                </Field>
              ))}
            </div>
            <label>
              <input
                name="verified"
                type="checkbox"
                defaultChecked={s.profile.verified}
              />{" "}
              I verified these details for use in applications
            </label>
          </Form>
        </div>
      </Panel>
      <Panel
        title="Candidate facts"
        action={
          <button onClick={() => modal("Add fact", <FactForm />)}>
            <Plus size={15} /> Add fact
          </button>
        }
      >
        <Table
          headers={["Category", "Fact", "Source", "Status", "Edit"]}
          rows={s.facts.map((v) => [
            pretty(v.kind),
            v.text,
            v.source,
            <Badge key="b" tone={v.verified ? "green" : "amber"}>
              {v.verified ? "Verified" : "Review"}
            </Badge>,
            <button
              key="e"
              onClick={() =>
                modal("Edit candidate fact", <FactForm item={v} />)
              }
            >
              Edit
            </button>,
          ])}
        />
      </Panel>
    </>
  );
}
export function Resumes() {
  const { s, refresh, notify, modal, go } = useApp();
  return (
    <>
      <Panel title="Upload a résumé">
        <div className="pad">
          <Form
            submit="Upload and extract"
            onSubmit={async (f) => {
              const version = f.get("resume_id");
              const form = new FormData();
              form.set("file", f.get("file")!);
              await request(
                "/resumes" + (version ? "?resume_id=" + version : ""),
                {
                  method: "POST",
                  headers: { "X-CSRF-Token": s.csrf },
                  body: form,
                },
              );
              await refresh();
              notify(
                "Résumé extracted. Verify the candidate facts before use.",
              );
            }}
          >
            <div className="formgrid">
              <Field label="PDF or DOCX · up to 5 MiB">
                <input type="file" name="file" accept=".pdf,.docx" required />
              </Field>
              <Field label="Version history">
                <select name="resume_id">
                  <option value="">Create new résumé</option>
                  {s.resumes.map((r) => (
                    <option key={r.id} value={r.id}>
                      New version of {r.name}
                    </option>
                  ))}
                </select>
              </Field>
            </div>
          </Form>
        </div>
      </Panel>
      <Panel title="Your documents">
        <Table
          headers={["File", "Version", "Added", "Preview", "Download"]}
          rows={s.versions.map((v) => [
            v.filename,
            "v" + v.seq,
            date(v.created),
            <button
              key="p"
              onClick={async () => {
                const t = await request("/versions/" + v.id + "/text");
                modal(v.filename, <pre>{t.text}</pre>);
              }}
            >
              Preview text
            </button>,
            <a key="d" href={api + "/versions/" + v.id + "/download"}>
              Download
            </a>,
          ])}
        />
      </Panel>
      <Panel title="Extracted information">
        <div className="pad">
          <p>
            {s.facts.filter((f) => !f.verified).length} candidate facts await
            verification.
          </p>
          <button onClick={() => go("Candidate Profile")}>
            Review candidate facts
          </button>
        </div>
      </Panel>
    </>
  );
}
const classifications = [
  "Verified factual answer",
  "User-approved reusable answer",
  "AI-generated draft",
  "Requires human review",
];
function AnswerForm({ v = {} }: { v?: Row }) {
  const { act, close } = useApp();
  return (
    <Form
      onSubmit={async (f) => {
        await act(
          "answer",
          { ...Object.fromEntries(f), reusable: f.has("reusable") },
          "Answer saved",
        );
        close();
      }}
    >
      {["question", "answer", "source"].map((k) => (
        <Field key={k} label={pretty(k)}>
          <textarea
            name={k}
            required={k !== "source"}
            defaultValue={v[k] || ""}
          />
        </Field>
      ))}
      <Field label="Classification">
        <select
          name="classification"
          defaultValue={v.classification || "Requires human review"}
        >
          {classifications.map((x) => (
            <option key={x}>{x}</option>
          ))}
        </select>
      </Field>
      <label>
        <input type="checkbox" name="reusable" defaultChecked={v.reusable} />{" "}
        Permit reuse for this exact question
      </label>
    </Form>
  );
}
export function Answers() {
  const { s, modal } = useApp();
  return (
    <Panel
      title="Application answers"
      action={
        <button
          className="primary"
          onClick={() => modal("New answer", <AnswerForm />)}
        >
          <Plus size={15} /> New answer
        </button>
      }
    >
      <Table
        headers={[
          "Question",
          "Classification",
          "Reuse",
          "Usage",
          "Updated",
          "Edit",
        ]}
        rows={s.answers.map((v) => [
          v.question,
          v.classification,
          v.reusable ? "Allowed" : "Review",
          v.used,
          date(v.updated),
          <button
            key="a"
            onClick={() => modal("Edit answer", <AnswerForm v={v} />)}
          >
            Edit
          </button>,
        ])}
      />
    </Panel>
  );
}
