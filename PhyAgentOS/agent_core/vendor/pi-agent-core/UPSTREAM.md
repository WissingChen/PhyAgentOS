# Upstream source: pi Agent core

The baseline import in this repository is commit `a40d862`; that commit
contains the original `PhyAgentOS/agent/` tree these files were extracted from.

Imported from [earendil-works/pi at `d4760131efe0740b9b7f7ad1f126734b96a011c0`](https://github.com/earendil-works/pi/tree/d4760131efe0740b9b7f7ad1f126734b96a011c0), package `packages/agent`.

## Retained source

- `src/agent.ts`
- `src/agent-loop.ts`
- `src/stream-fn.ts`
- `src/types.ts`
- `src/index.ts` (new trimmed entry point)

`src/proxy.ts` is not part of the PAOS execution path and is omitted from the
trimmed entry point. Examples, build output, and the upstream test suite are not
copied here; the PAOS adapter tests in `agent_core/test` exercise the retained
loop.

## Local changes

- `@earendil-works/pi-ai` imports resolve to the sibling PAOS package
  `@paos/agent-model`.
- `@earendil-works/pi-schema` type imports resolve to `@paos/agent-model`,
  which re-exports the vendored `Static` type.
- `src/index.ts` replaces the upstream barrel exports with the subset needed by
  the PAOS core (no proxy export).

The retained files are otherwise unchanged from the upstream commit. The
upstream project is MIT licensed; see `LICENSE`.
