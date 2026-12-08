# Upstream source: pi-telemetry

The baseline import in this repository is commit `a40d862`; that commit
contains the original `PhyAgentOS/agent/` tree these files were extracted from.

Imported from [earendil-works/pi at `d4760131efe0740b9b7f7ad1f126734b96a011c0`](https://github.com/earendil-works/pi/tree/d4760131efe0740b9b7f7ad1f126734b96a011c0), package `packages/telemetry`.

The retained `src/` files (`index.ts`, `memory.ts`, `metrics.ts`, `noop.ts`)
provide the `TelemetrySpan` contract and the in-memory/no-op implementations
used by pi-ai's `types.ts` and request telemetry. The render and testing
helpers are not on the M05 path and are omitted.

Local changes: none. A `package.json` with name/version/license metadata was
added so the build can identify the vendored package, and so Node treats
`src/**/*.ts` as ESM. The upstream project is MIT licensed; see `LICENSE`.
