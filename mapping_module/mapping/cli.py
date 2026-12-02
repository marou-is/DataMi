"""
Usage:
    # Step 1: get AI-assisted mapping proposals from Stage 1's output
    # -- with Anthropic (default):
    export ANTHROPIC_API_KEY=sk-ant-...
    python -m mapping.cli propose \\
        --source ../discovery_module/discovery_output/source_profile.json \\
        --target target_schema.json \\
        --out ./mapping_output

    # -- or with Groq (free tier):
    export GROQ_API_KEY=gsk_...
    python -m mapping.cli propose \\
        --source ../discovery_module/discovery_output/source_profile.json \\
        --target target_schema.json \\
        --provider groq \\
        --out ./mapping_output

    # Step 2: apply human review decisions (edit mapping_output/mapping_proposal.json
    # by hand, or write a separate corrections.json — see README) and log corrections
    python -m mapping.cli apply-corrections \\
        --proposals mapping_output/mapping_proposal.json \\
        --corrections corrections.json \\
        --out ./mapping_output
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from functools import partial

from .llm_mapper import MappingProposal, call_anthropic, call_groq, propose_mappings
from .report import build_mapping_json, build_mapping_report
from .reviewer import apply_review, log_corrections
from .schema import load_target_schema


def _cmd_propose(args: argparse.Namespace) -> None:
    source_profile = json.loads(Path(args.source).read_text(encoding="utf-8"))
    target_schema = load_target_schema(args.target)

    kwargs = {"api_key": args.api_key}
    if args.model:
        kwargs["model"] = args.model
    call_llm = partial(call_groq if args.provider == "groq" else call_anthropic, **kwargs)

    proposals = propose_mappings(source_profile, target_schema, call_llm=call_llm)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "mapping_proposal.json").write_text(build_mapping_json(proposals), encoding="utf-8")
    (out_dir / "mapping_report.md").write_text(build_mapping_report(proposals), encoding="utf-8")

    unmatched = sum(1 for p in proposals if not p.target_table)
    print(f"Proposed mappings for {len(proposals)} source column(s), {unmatched} with no confident match.")
    print(f"Wrote {out_dir / 'mapping_proposal.json'}")
    print(f"Wrote {out_dir / 'mapping_report.md'}  — review this before proceeding to extraction")


def _cmd_apply_corrections(args: argparse.Namespace) -> None:
    proposal_dicts = json.loads(Path(args.proposals).read_text(encoding="utf-8"))
    original = [MappingProposal(**d) for d in proposal_dicts]

    correction_dicts = json.loads(Path(args.corrections).read_text(encoding="utf-8"))
    decisions = {(c["source_table"], c["source_column"]): c for c in correction_dicts}

    reviewed = apply_review(original, decisions)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "mapping_proposal.json").write_text(build_mapping_json(reviewed), encoding="utf-8")
    (out_dir / "mapping_report.md").write_text(build_mapping_report(reviewed), encoding="utf-8")

    n_logged = log_corrections(original, reviewed, args.log)
    print(f"Applied {len(decisions)} review decision(s), logged {n_logged} correction(s) to {args.log}.")
    print(f"Wrote {out_dir / 'mapping_proposal.json'}")
    print(f"Wrote {out_dir / 'mapping_report.md'}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Stage 2: Schema Mapping")
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_propose = subparsers.add_parser("propose", help="Get AI-assisted mapping proposals")
    p_propose.add_argument("--source", required=True, help="Path to Stage 1's source_profile.json")
    p_propose.add_argument("--target", required=True, help="Path to target_schema.json")
    p_propose.add_argument("--out", default="./mapping_output", help="Output directory")
    p_propose.add_argument(
        "--provider", choices=["anthropic", "groq"], default="anthropic",
        help="Which LLM to call (default: anthropic). 'groq' uses a free-tier-friendly model.",
    )
    p_propose.add_argument("--model", default=None, help="Override the default model for the chosen provider")
    p_propose.add_argument(
        "--api-key", default=None,
        help="API key for the chosen provider (not recommended — ends up in shell history). "
             "Prefer ANTHROPIC_API_KEY or GROQ_API_KEY environment variables instead.",
    )

    p_apply = subparsers.add_parser("apply-corrections", help="Apply human review decisions")
    p_apply.add_argument("--proposals", required=True, help="Path to mapping_proposal.json from 'propose'")
    p_apply.add_argument("--corrections", required=True, help="Path to a JSON file of review decisions")
    p_apply.add_argument("--log", default="./correction_log.jsonl", help="Path to the correction log (appended to)")
    p_apply.add_argument("--out", default="./mapping_output", help="Output directory")

    args = parser.parse_args()
    if args.command == "propose":
        _cmd_propose(args)
    elif args.command == "apply-corrections":
        _cmd_apply_corrections(args)


if __name__ == "__main__":
    main()
