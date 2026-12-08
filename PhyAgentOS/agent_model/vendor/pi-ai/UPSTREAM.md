# Upstream source: pi-ai subset

The baseline import in this repository is commit `a40d862`; that commit
contains the original `PhyAgentOS/agent/` tree these files were extracted from.

Imported from [earendil-works/pi at `d4760131efe0740b9b7f7ad1f126734b96a011c0`](https://github.com/earendil-works/pi/tree/d4760131efe0740b9b7f7ad1f126734b96a011c0), package `packages/ai`.

## Retained source

- `src/types.ts`, `src/models.ts`, `src/models-store.ts`, `src/telemetry.ts`
- `src/auth/` (context, credential store, helpers, resolve, types)
- `src/utils/` (runtime helpers used by the retained modules)
- `src/api/` (lazy stream, OpenAI chat completions, constrained sampling,
  Copilot headers, prompt-cache keys, simple options, message transform)
- `src/providers/` (`faux.ts`, model/compat JSON Schema builders)
- `src/index.ts` (new trimmed entry point)

Provider catalogs, generated model data, OAuth implementations, non-OpenAI API
implementations, image/classifier APIs, and the compatibility facade are not
copied. The PAOS model adapter only needs the faux provider and the
OpenAI-compatible chat-completions API.

## Local changes

- `src/index.ts` is a trimmed barrel over the retained modules.
- `src/types.ts` keeps `OpenAICompletionsOptions` in `ApiOptionsMap`; imports
  and entries for the omitted API implementations were removed.
- `@earendil-works/pi-schema` imports are local relative imports into
  `agent_model/vendor/pi-schema`.
- `@earendil-works/pi-telemetry` imports are local relative imports into
  `agent_model/vendor/pi-telemetry`.

The retained files are otherwise unchanged. The upstream project is MIT
licensed; see `LICENSE`.
