# PAOS agent model

Model adapter for the PAOS Agent Core. It selects a model runtime and returns a
`streamFn` shaped like pi's `Models.streamSimple`.

Supported providers:

- `fake` — deterministic local responses for Host/Core and end-to-end tests.
- `openai-compatible` — the OpenAI chat-completions API, configured by the
  Host with `baseUrl`, model id, and an environment variable name for the API
  key. A missing `apiKeyEnv` selects a keyless endpoint.

The package contains the needed local pi-ai source under `vendor/pi-ai/`, plus
its `vendor/pi-schema/` and `vendor/pi-telemetry/` dependencies. Provider
catalogs, generated model data, OAuth flows, and non-OpenAI API implementations
are not included.

## Build and test

The package is built as part of the `PhyAgentOS` workspace:

```bash
cd PhyAgentOS
npm ci --ignore-scripts
npm run build:model
npm run test -w @paos/agent-model
```

`npm test` at the workspace root builds and tests both packages. `test/model.test.ts`
was migrated from the pre-rework M05 `agent_core/test/model.test.ts`.

## Upstream source

The vendored source comes from `earendil-works/pi` at commit
`d4760131efe0740b9b7f7ad1f126734b96a011c0` and is MIT licensed. Retained paths
and local changes are listed in the `UPSTREAM.md` file of each vendor
directory. `THIRD_PARTY_NOTICES.txt` in the Core bundle lists the licenses of
everything included in the final worker.
