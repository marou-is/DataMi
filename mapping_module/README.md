# Schema Mapping module (Stage 2)

Takes Stage 1's `source_profile.json` and a target schema, asks an LLM to propose
field mappings and transformation rules, then supports human review with every
correction logged — so mapping accuracy compounds across projects instead of
resetting with each new client.

## Pipeline flow
```
discovery/source_profile.json  +  target_schema.json
              │
              ▼
     mapping.cli propose  ──►  mapping_proposal.json + mapping_report.md
              │
      (human reviews mapping_report.md, writes corrections.json)
              │
              ▼
mapping.cli apply-corrections ──►  updated mapping_proposal.json + correction_log.jsonl
```

## Install
```
pip install -r requirements.txt
```

## Setup
Needs an API key from whichever provider you're using:

**Anthropic (default):**
```
export ANTHROPIC_API_KEY=sk-ant-...        # macOS/Linux
$env:ANTHROPIC_API_KEY = "sk-ant-..."      # Windows PowerShell
```

**Groq (free tier, OpenAI-compatible):**
```
export GROQ_API_KEY=gsk_...                # macOS/Linux
$env:GROQ_API_KEY = "gsk_..."              # Windows PowerShell
```
Add `--provider groq` to the `propose` command below to use it. `--model` overrides the
default model for either provider if you want something other than the built-in default
(`claude-sonnet-4-6` for Anthropic, `llama-3.3-70b-versatile` for Groq).

Prefer the environment variable over `--api-key` — a CLI flag ends up in shell history.

## Run

**Step 1 — get AI-assisted proposals:**
```
python -m mapping.cli propose \
    --source ../discovery_module/discovery_output/source_profile.json \
    --target target_schema.json \
    --out ./mapping_output
```

**Step 2 — review `mapping_output/mapping_report.md`,** then write your decisions to a
`corrections.json` file — only include columns you're overriding or rejecting; anything
you don't mention stays as the LLM proposed it:
```json
[
  {"source_table": "customers", "source_column": "status", "status": "corrected",
   "target_table": "res_partner", "target_column": "active",
   "transformation": "map Active/active/ACTIVE -> true, Inactive -> false"},
  {"source_table": "customers", "source_column": "id", "status": "rejected"}
]
```

**Step 3 — apply your review decisions:**
```
python -m mapping.cli apply-corrections \
    --proposals mapping_output/mapping_proposal.json \
    --corrections corrections.json \
    --out ./mapping_output
```
This rewrites `mapping_proposal.json`/`mapping_report.md` and appends every genuine
correction (not approvals — those don't teach the mapper anything new) to
`correction_log.jsonl`.

## Target schema format
A flat JSON list — one entry per destination field:
```json
[{"table": "res_partner", "column": "email", "type": "string", "required": false,
  "description": "Primary email address"}]
```
See `sample_target_schema/target_schema.json` for a fuller example.

## Files
- `mapping/schema.py` — target schema loading
- `mapping/llm_mapper.py` — prompt construction, the Anthropic API call, response validation
  (including a guard against the LLM proposing a target field that doesn't actually exist
  in the schema it was given — downgraded to "no match" rather than silently trusted)
- `mapping/reviewer.py` — applies human review decisions, logs corrections
- `mapping/report.py` — markdown report + JSON export (the Stage 2 → Stage 3 handoff)
- `mapping/cli.py` — `propose` and `apply-corrections` subcommands
- `sample_target_schema/` — an Odoo-like example target schema (`res_partner`, `sale_order`)
- `sample_output/` — a mapping proposal generated against Stage 1's sample data, for reference

## How this was tested — an important caveat
This sandbox can't reach `api.anthropic.com` or `api.groq.com` directly (network access here
is restricted to a specific domain allowlist), so neither provider's real endpoint has been
called from within this environment. What was actually tested:
- All mapping logic (prompt construction, response validation, the hallucination guard,
  human review, correction logging, report generation) — tested with a mocked LLM response
  standing in for either provider.
- `call_anthropic` and `call_groq`'s actual HTTP request/response handling (headers, body
  shape, error handling for bad/missing keys) — tested with real HTTP round-trips against
  local mock servers built to match each provider's real API shape. The Groq mock's response
  format was verified against a real `api.groq.com` call made outside this sandbox — a
  working key confirmed the request/response shape used here is correct.
- The full CLI path (`propose` with both `--provider anthropic` and `--provider groq`, and
  `apply-corrections`) — tested end-to-end against those mock servers.

What *hasn't* been proven: that a live call to either provider with a real key, using this
exact prompt, produces mapping proposals an LLM actually judges as good — as opposed to the
hand-written mock responses used for testing here. The HTTP plumbing is solid; prompt quality
in practice is worth a real smoke test before relying on this for a client engagement.

## Next steps to extend
- Feed `correction_log.jsonl` back into future prompts as few-shot examples, so the mapper
  actually gets better across clients rather than just recording that it should
- Add a lightweight review UI (the pipeline's planned React dashboard) instead of hand-editing JSON
- Extend `TargetField` with enum value lists, so status/category fields can be validated
  (not just type-checked) during the mapping step
