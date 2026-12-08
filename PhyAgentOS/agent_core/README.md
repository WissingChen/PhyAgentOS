# PAOS agent Core

Host/Core execution core for the built-in PAOS Agent. It owns the JSONL
protocol, one active run at a time, the Agent loop, and the Host tool bridge.

The Core contains a local copy of the upstream pi Agent loop
(`Agent`, `runAgentLoop`, `AgentTool`, events, queues, abort handling) under
`vendor/pi-agent-core/`. It does not load the old pi monorepo, an installed
`pi-agent-core` npm package, or an existing `dist/` tree at runtime.

## Build

Requirements: Node.js >= 22.19.0 (verified with Node 24.22.3) and npm.

From the repository root, one entry point is enough:

```bash
bash scripts/build_agent_core.sh
```

The script changes into the `PhyAgentOS` npm workspace, runs
`npm ci --ignore-scripts` when `node_modules` is missing or incomplete, then
compiles `agent_model`, compiles `agent_core`, and bundles the worker. It
produces:

- `PhyAgentOS/agent_core/dist/worker.mjs`
- `PhyAgentOS/agent_core/dist/THIRD_PARTY_NOTICES.txt`

Manual equivalent:

```bash
cd PhyAgentOS
npm ci --ignore-scripts
npm run build
```

`npm ci` uses the pinned `PhyAgentOS/package-lock.json`. Dependencies are pinned
exactly; the workspace only depends on `openai` and `partial-json` at build
time, plus TypeScript, esbuild, and `@types/node` as development tools.

## Test

```bash
cd PhyAgentOS
npm test
```

This builds the model and core packages, runs the `node:test` suites, and
rebuilds the worker bundle.

## Layout

- `src/protocol.ts` — Host/Core wire types and validation
- `src/loop.ts` — PAOS adapter around the vendored `Agent`
- `src/worker.ts` — stdin/stdout entry point
- `src/index.ts` — public adapter exports
- `test/` — protocol, tool-loop, abort, and direct `runAgentLoop` tests
  migrated from the pre-rework M05 `agent_core/test` and adapted to the new
  package boundary
- `vendor/pi-agent-core/` — retained upstream Agent source and license
- `scripts/build-bundle.mjs` — esbuild bundle plus license notices

## Runtime

```bash
node PhyAgentOS/agent_core/dist/worker.mjs
```

The worker speaks newline-delimited JSON on stdin/stdout and writes diagnostics
to stderr. It is a standalone execution artifact; it is not a coding-agent CLI.
`worker.mjs`, `THIRD_PARTY_NOTICES.txt`, and the upstream MIT license are the
files a wheel or container needs. Node.js is required at runtime; the
`PhyAgentOS` workspace and `node_modules` are not.

## Upstream source

The vendored sources come from `earendil-works/pi` at commit
`d4760131efe0740b9b7f7ad1f126734b96a011c0`. Exact retained paths and local
changes are recorded in:

- `vendor/pi-agent-core/UPSTREAM.md`
- `../agent_model/vendor/pi-ai/UPSTREAM.md`
- `../agent_model/vendor/pi-schema/UPSTREAM.md`
- `../agent_model/vendor/pi-telemetry/UPSTREAM.md`

All retained upstream source is MIT licensed; the license text is reproduced in
each vendor directory and in the generated `dist/THIRD_PARTY_NOTICES.txt`.
