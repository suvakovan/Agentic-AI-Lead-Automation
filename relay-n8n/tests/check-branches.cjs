const fs = require("node:fs");
const vm = require("node:vm");
const path = require("node:path");

const workflow = JSON.parse(fs.readFileSync(path.join(__dirname, "../workflows/relay-ai.json"), "utf8"));
const code = workflow.nodes.find((node) => node.name === "Sanitize Backend Receipt").parameters.jsCode;
const base = { success: true, lead_id: 1, event_id: "synthetic", source: "website",
  workflow_id: "workflow", workflow_status: "completed", correlation_id: "correlation",
  score: "Hot", status: "Invited", next_action: "await_meeting_preference", is_duplicate: false };
const cases = [
  [{}, "hot"],
  [{ score: "Warm", status: "Followed up", next_action: "await_customer" }, "warm"],
  [{ score: "Cold", status: "Parked", next_action: "none" }, "cold"],
  [{ next_action: "human_review", workflow_status: "pending_review" }, "review"],
  [{ next_action: "suppress", is_duplicate: true }, "opt_out"],
  [{ is_duplicate: true }, "duplicate"],
  [{ status: "Closed", next_action: "none" }, "other"],
];
for (const [changes, expected] of cases) {
  const context = { $input: { first: () => ({ json: { ...base, ...changes } }) } };
  const result = vm.runInNewContext(`(function(){${code}})()`, context);
  if (result[0].json.branch !== expected) throw new Error(`Expected ${expected}`);
}
console.log(`${cases.length} receipt routes passed`);
