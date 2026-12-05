#!/usr/bin/env bash
set -u
mkdir -p /logs/verifier
cd /app

# Copy independent feature tests into /app/tests without overwriting baseline tests
cp /tests/test_feature_*.py /app/tests/ 2>/dev/null || true

python - <<'PY'
import json, pathlib, re, subprocess, sys

log_dir = pathlib.Path("/logs/verifier")
log_dir.mkdir(parents=True, exist_ok=True)

f2p = json.loads(pathlib.Path("/tests/fail_to_pass.json").read_text(encoding="utf-8"))
p2p = json.loads(pathlib.Path("/tests/pass_to_pass.json").read_text(encoding="utf-8"))

f2p_targets = f2p.get("tests", [])
p2p_targets = p2p.get("tests", [])

def run_pytest(targets, log_file):
    if not targets:
        return {"exit_code": 0, "passed": 0, "failed": 0, "errors": 0, "output_tail": ""}
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", "-v", "--tb=short", *targets],
        cwd="/app",
        capture_output=True,
        text=True,
    )
    out = (proc.stdout or "") + "\n" + (proc.stderr or "")
    (log_dir / log_file).write_text(out, encoding="utf-8")
    m_p = re.search(r"(\d+)\s+passed", out)
    m_f = re.search(r"(\d+)\s+failed", out)
    m_e = re.search(r"(\d+)\s+error", out)
    passed = int(m_p.group(1)) if m_p else 0
    failed = int(m_f.group(1)) if m_f else 0
    errors = int(m_e.group(1)) if m_e else 0
    return {
        "exit_code": proc.returncode,
        "passed": passed,
        "failed": failed,
        "errors": errors,
        "output_tail": out[-4000:],
    }

reg = run_pytest(p2p_targets, "regression_pytest.log")
feat = run_pytest(f2p_targets, "feature_pytest.log")

reg_ok = (reg["exit_code"] == 0 and reg["failed"] == 0 and reg["errors"] == 0)
feat_total = max(len(f2p_targets), feat["passed"] + feat["failed"] + feat["errors"])

# Official Track 1 Reward Policy:
# - If any regression test fails -> 0.0
# - If all feature tests pass and regression tests pass -> 1.0
# - Otherwise -> share of passing feature tests
if not reg_ok:
    reward = 0.0
elif feat["exit_code"] == 0 and feat["passed"] > 0 and feat["failed"] == 0 and feat["errors"] == 0:
    reward = 1.0
elif feat_total > 0 and feat["passed"] > 0:
    reward = round(feat["passed"] / feat_total, 4)
else:
    reward = 0.0

(log_dir / "reward.txt").write_text(f"{reward}\n", encoding="utf-8")
(log_dir / "autobench_results.json").write_text(
    json.dumps(
        {
            "reward": reward,
            "regression_passed": reg_ok,
            "regression": reg,
            "feature": feat,
            "fail_to_pass_count": len(f2p_targets),
            "pass_to_pass_count": len(p2p_targets),
        },
        indent=2,
    ),
    encoding="utf-8",
)
print(f"[AutoBench Verifier] regression_ok={reg_ok} feature={feat['passed']}P/{feat['failed']}F/{feat['errors']}E reward={reward}")
PY
exit 0
