"""CLI Runner for AutoBench AI — Official Track 1 Coding Task Factory (Harbor 0.25.x + Docker).

Usage:
    ./backend/.venv/Scripts/python.exe ./scripts/run_track1_factory.py --repo pallets/click
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.track1.orchestrator import Track1FactoryOrchestrator


def main() -> int:
    parser = argparse.ArgumentParser(description="Run AutoBench AI Track 1 Coding Task Factory.")
    parser.add_argument("--repo", default="pallets/click", help="Approved starter repo (pallets/click | colinhacks/zod | open-source-parsers/jsoncpp)")
    parser.add_argument("--base-ref", default="cf19179e8e2fd54c601378cec9e0d21bb12b6fb1", help="Exact commit SHA or stable tag")
    parser.add_argument("--packages-dir", default=str(ROOT / "harbor_tasks"), help="Output directory for the 5 Harbor 0.25.x task packages")
    parser.add_argument("--evidence-dir", default=str(ROOT / "validation_evidence"), help="Output directory for baseline, NOP, Oracle, and mutation evidence")
    parser.add_argument("--skip-harbor", action="store_true", help="Skip Docker Harbor NOP/Oracle trials (packaging only)")
    parser.add_argument("--skip-mutation", action="store_true", help="Skip Docker mutation testing")
    parser.add_argument("--resume", action="store_true", help="Resume failed tasks/stages from existing run_record.json without altering base_commit")
    args = parser.parse_args()

    orch = Track1FactoryOrchestrator()
    print(f"=== AutoBench AI Track 1 Factory ===")
    print(f"Repository : {args.repo}")
    print(f"Target Ref : {args.base_ref}")
    print(f"Packages   : {args.packages_dir}")
    print(f"Evidence   : {args.evidence_dir}")
    print()

    if args.resume:
        run = orch.resume_failed_stages(
            packages_root=Path(args.packages_dir),
            evidence_root=Path(args.evidence_dir),
            rerun_mutation_tests=not args.skip_mutation,
        )
    else:
        run = orch.run_factory(
            repo_key=args.repo,
            base_ref=args.base_ref,
            packages_root=Path(args.packages_dir),
            evidence_root=Path(args.evidence_dir),
            run_harbor_validation=not args.skip_harbor,
            run_mutation_tests=not args.skip_mutation,
        )

    print(f"\n=== RUN SUMMARY ({run.run_id}) ===")
    print(f"Base Commit    : {run.base_commit}")
    print(f"Harbor Version : {run.harbor_version}")
    print(f"Baseline Tests : {run.baseline.passed_tests} passed, {run.baseline.failed_tests} failed (Docker={run.baseline.validated_in_docker})")
    print(f"Discovery      : {run.feature_discovery.accepted_count if run.feature_discovery else 0} accepted, {run.feature_discovery.rejected_count if run.feature_discovery else 0} rejected")
    print(f"Passed Tasks   : {run.passed_tasks_count}/5 (all_five_passed={run.all_five_passed})")
    print()
    for rec in run.tasks:
        nop_r = rec.harbor_validation.nop.reward if rec.harbor_validation else None
        ora_r = rec.harbor_validation.oracle.reward if rec.harbor_validation else None
        mut_ok = rec.mutation_test.feature_tests_caught_mutation if rec.mutation_test else None
        print(
            f"  [{rec.spec.task_id}] {rec.spec.slug:28s} | {rec.spec.feature_category:30s} | "
            f"NOP={nop_r} | ORACLE={ora_r} | MUTATION_CAUGHT={mut_ok} | STATUS={rec.final_status}"
        )
        if rec.harbor_validation and rec.harbor_validation.failure_reasons:
            for fr in rec.harbor_validation.failure_reasons:
                print(f"      FAILURE: {fr}")

    print(f"\nComparison Report: {Path(args.evidence_dir) / 'comparison_report.md'}")
    print(f"Run Record JSON  : {Path(args.evidence_dir) / 'run_record.json'}")
    return 0 if (args.skip_harbor or run.all_five_passed) else 1


if __name__ == "__main__":
    raise SystemExit(main())
