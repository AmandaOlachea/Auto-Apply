export const pages = [
  "Dashboard",
  "Discover Jobs",
  "Recommended Matches",
  "Application Queue",
  "Application History",
  "Résumé Manager",
  "Candidate Profile",
  "Answer Library",
  "Browser Sessions",
  "Interview Tracker",
  "Analytics",
  "Notifications",
  "Settings",
  "System Health",
];
export const slug = (name) =>
  name
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replaceAll(" ", "-");
const nonprofitBoards = new Set([
  "greenhouse:recidiviz",
  "greenhouse:donorschoose",
  "greenhouse:codeforamerica",
  "greenhouse:propublica",
  "greenhouse:givewell",
  "greenhouse:givedirectly",
  "greenhouse:codepath",
  "greenhouse:khanacademy",
]);

export function filteredJobs(jobs, filters) {
  const query = (filters.query || "").toLowerCase();
  return jobs.filter((j) => {
    const d = j.details;
    const searchable = [j.title, j.employer, j.description, ...d.skills]
      .join(" ")
      .toLowerCase();
    return (
      (!filters.nonprofits || (j.sources || [j.source]).some(source => nonprofitBoards.has(source))) &&
      searchable.includes(query) &&
      (!filters.workplace || j.workplace === filters.workplace) &&
      (!filters.location ||
        j.location.toLowerCase().includes(filters.location.toLowerCase())) &&
      (!filters.employer ||
        j.employer.toLowerCase().includes(filters.employer.toLowerCase())) &&
      (!filters.experience || d.experience === filters.experience) &&
      (!filters.min ||
        (d.currency === "USD" &&
          d.period === "year" &&
          d.salary_max >= Number(filters.min))) &&
      (!filters.days ||
        (d.posted &&
          (Date.now() - Date.parse(d.posted)) / 86400000 <=
            Number(filters.days))) &&
      (filters.expired || !j.expired)
    );
  });
}
export function queueRows(apps) {
  return apps.filter(
    (a) =>
      ![
        "submitted",
        "rejected",
        "withdrawn",
        "skipped",
        "offer received",
        "interview requested",
        "recruiter response",
      ].includes(a.status),
  );
}
export function pretty(s) {
  return String(s || "")
    .replaceAll("_", " ")
    .replace(/^./, (c) => c.toUpperCase());
}
