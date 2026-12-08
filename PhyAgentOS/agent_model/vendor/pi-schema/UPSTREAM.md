# Upstream source: pi-schema

The baseline import in this repository is commit `a40d862`; that commit
contains the original `PhyAgentOS/agent/` tree these files were extracted from.

Imported from [earendil-works/pi at `d4760131efe0740b9b7f7ad1f126734b96a011c0`](https://github.com/earendil-works/pi/tree/d4760131efe0740b9b7f7ad1f126734b96a011c0), package `packages/schema`.

The complete `src/` tree is retained because the model package uses JSON Schema
compilation and format checks for tool arguments. TypeBox compatibility logic is
covered by the upstream notice in `THIRD_PARTY_NOTICES/typebox-LICENSE`.

Local changes: none. A `package.json` with name/version/license metadata was
added so the build can identify the vendored package, and so Node treats
`src/**/*.ts` as ESM. The upstream project is MIT licensed; see `LICENSE`.
