/**
 * Promptfoo javascript assertions that shell out to TraceBench (no LLM providers).
 */
const { execSync } = require("node:child_process");
const path = require("node:path");

const ROOT = process.env.TRACEBENCH_ROOT || path.join(__dirname, "..");

function run(command) {
  execSync(command, {
    cwd: ROOT,
    stdio: "pipe",
    env: { ...process.env, PATH: `${process.env.PATH || ""}` },
    shell: true,
  });
}

const CLI = process.env.TRACEBENCH_CLI || "tracebench";

module.exports = (output, context) => {
  const gate = context.vars?.gate;
  if (gate === "context-smoke") {
    run(`${CLI} context-pr-evidence examples/kga-sql-context-smoke.json`);
    return true;
  }
  if (gate === "validate-baseline") {
    run(`${CLI} validate examples/baseline.otlp.json`);
    return true;
  }
  throw new Error(`unknown gate: ${gate}`);
};