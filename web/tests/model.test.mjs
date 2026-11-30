import test from "node:test";
import assert from "node:assert/strict";
import { filteredJobs, queueRows, slug } from "../app/model.mjs";
test("salary and location filters respect currency", () => {
  const j = {
    title: "Analyst",
    description: "SQL",
    employer: "Fiction",
    workplace: "remote",
    location: "US",
    details: { skills: [], salary_max: 90000, currency: "USD", period: "year" },
  };
  assert.equal(
    filteredJobs([j], { min: 85000, workplace: "remote" }).length,
    1,
  );
  assert.deepEqual(
    filteredJobs([{ ...j, details: { ...j.details, currency: "EUR" } }], {
      min: 10,
    }),
    [],
  );
});
test("uncertain outcomes stay in queue", () =>
  assert.deepEqual(
    queueRows([{ status: "submitted" }, { status: "submission uncertain" }]),
    [{ status: "submission uncertain" }],
  ));
test("accessible page hashes", () =>
  assert.equal(slug("Résumé Manager"), "resume-manager"));

test("nonprofit board selection includes secondary origins and combines with search", () => {
  const job = {title: "Data Analyst", employer: "Example", description: "", details: {skills: []}};
  const nonprofit = {...job, sources: ["csv", "greenhouse:recidiviz"]};
  const other = {...job, source: "greenhouse:asana"};
  assert.deepEqual(filteredJobs([nonprofit, other], {nonprofits: true, query: "analyst"}), [nonprofit]);
  assert.deepEqual(filteredJobs([nonprofit], {nonprofits: true, query: "nurse"}), []);
  assert.equal(filteredJobs([nonprofit, other], {}).length, 2);
});
