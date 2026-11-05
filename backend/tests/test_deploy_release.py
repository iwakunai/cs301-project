"""Execute the real release shell with fake tools: no credentials, network or AWS calls."""
import importlib.util
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]


def test_migration_inventory_never_initializes_aws(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("inventory_migrate", ROOT / "scripts/migrate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "stack_env", lambda: pytest.fail("inventory must not read state"))
    monkeypatch.setenv("AWS_ADAPTERS_ENABLED", "0")
    assert module.main(["--list"]) == 0
    assert "0003_cloud_security.sql sha256=" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        module.main(["--list", "--apply"])


def test_migration_accepts_exact_legacy_line_endings_but_rejects_content_changes(tmp_path):
    spec = importlib.util.spec_from_file_location("line_ending_migrate", ROOT / "scripts/migrate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path = tmp_path / "0001_sample.sql"
    original = b"-- original migration\nSELECT 1;\n"
    path.write_bytes(original)
    lf = module.discover(tmp_path)
    path.write_bytes(original.replace(b"\n", b"\r\n"))
    crlf = module.discover(tmp_path)
    assert lf == crlf
    runner = module.Runner(None, "synthetic-cluster", "synthetic-secret", "synthetic")
    for raw in (original, path.read_bytes()):
        applied = {"0001": hashlib.sha256(raw).hexdigest()}
        assert runner._check(crlf, applied) == []
        path.write_bytes(original.replace(b"SELECT 1", b"SELECT 2"))
        with pytest.raises(module.MigrationError, match="was modified"):
            runner._check(module.discover(tmp_path), applied)


def release(tmp_path, *args, fail_migration=False, image_absent=False, rollout="staged", assessment_rollout="disabled", assessment_active=True, sign_in_ui="custom", pool_id=None, plan_json=None, ecr_denied=False):
    bash = "C:/Program Files/Git/bin/bash.exe" if os.name == "nt" else shutil.which("bash")
    if not bash or not Path(bash).is_file():
        pytest.skip("Bash required for isolated release orchestration check")
    for name in ("scripts", "stubs", "deploy", "tofu/workloads", "tofu/modules/manifest"):
        (tmp_path / name).mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / "scripts/deploy.sh", tmp_path / "scripts/deploy.sh")
    for phase in ("staged", "active"):
        name = f"transcribe-{phase}.tfvars.example"
        shutil.copyfile(ROOT / "tofu/workloads" / name, tmp_path / "tofu/workloads" / name)
    for name in ("tofu/backend.hcl", "tofu/workloads/backend.hcl", "tofu/workloads/prod.tfvars"):
        (tmp_path / name).write_text("", encoding="utf-8")
    (tmp_path / "tofu/prod.tfvars").write_text('allowed_account_id = "123456789012"\n', encoding="utf-8")
    # The fake manifest below knows only the core-audit slice, so the checkout's slices file lists just that.
    (tmp_path / "deploy/slices.txt").write_text("# slices\ncore-audit\n", encoding="utf-8")
    tools = {
        "git": '''case "$1" in
          status) exit 0;;
          rev-parse) echo synthetic-tree;;
          *) exit 91;;
        esac''',
        "tofu": '''echo "tofu:${PWD##*/}:$*" >> "$TRACE"
        case " $* " in
          *" plan "*) exit 2;;
          *" show "*) if [ -n "${PLAN_JSON_FILE:-}" ]; then cat "$PLAN_JSON_FILE"; else echo '{}'; fi;;
          *" console "*) echo '\"{\\\"core-audit\\\":[\\\"core\\\"],\\\"imports\\\":[\\\"processor\\\"],\\\"channels\\\":[\\\"email-adapter\\\"],\\\"transcribe\\\":[\\\"audio-start\\\",\\\"audio-result\\\"]}\"';;
          *" output -raw ecr_repository_url "*) echo '123456789012.dkr.ecr.ap-southeast-1.amazonaws.com/synthetic';;
          *" output -raw spa_bucket "*) echo synthetic-spa;;
          *" output -raw distribution_id "*) echo synthetic-distribution;;
          *" output -json stack "*) echo '{"project":"g4t1-crm","environment":"prod"}';;
          *" output -json assessment_identity "*) printf '{"pool_id":"ap-southeast-1_Assessment","client_id":"assessmentclient","active":%s}\n' "$ASSESSMENT_ACTIVE_JSON";;
          *" output -raw cognito_user_pool_id "*) echo ap-southeast-1_SyntheticPool;;
        esac''',
        "aws": '''echo "aws:$*" >> "$TRACE"
        case "$1 $2" in
          "sts get-caller-identity") echo 123456789012;;
          "ecr describe-images") if [ "$ECR_DENIED" = 1 ]; then echo AccessDeniedException >&2; exit 1; fi; if [ "$IMAGE_ABSENT" = 1 ]; then echo ImageNotFoundException >&2; exit 1; fi; echo "sha256:$(printf 'a%.0s' {1..64})";;
          "lambda get-function") echo "123456789012.dkr.ecr.ap-southeast-1.amazonaws.com/synthetic@sha256:$(printf 'b%.0s' {1..64})";;
          *) exit 92;;
        esac''',
        "python3": '''case "$*" in
          "-c import boto3") exit 0;;
          "scripts/migrate.py --list") echo inventory >> "$TRACE";;
          "scripts/migrate.py")
            test -z "${AURORA_CLUSTER_ARN+x}" && test -z "${AURORA_SECRET_ARN+x}" && test -z "${AURORA_DATABASE+x}" || exit 94
            test "$AWS_ADAPTERS_ENABLED" = 1 || exit 95
            echo migration-plan >> "$TRACE";;
          "scripts/migrate.py --apply")
            echo migration-apply >> "$TRACE"
            if [ "$FAIL_MIGRATION" = 1 ]; then exit 93; fi;;
          *) exec "$REAL_PYTHON" "$@";;
        esac''',
    }
    for name, body in tools.items():
        path = tmp_path / "stubs" / name
        path.write_bytes(("#!/usr/bin/env bash\nset -euo pipefail\n" + body + "\n").encode())
        path.chmod(0o755)
    for name in ("release-images.sh", "release-spa.sh"):
        path = tmp_path / "scripts" / name
        body = f'#!/usr/bin/env bash\nset -euo pipefail\necho "{name}" >> "$TRACE"\n'
        if name == "release-spa.sh":
            body += 'echo "spa-pool:${VITE_COGNITO_USER_POOL_ID:-unset}" >> "$TRACE"\n'
            body += 'echo "assessment-enabled:${VITE_ASSESSMENT_ENABLED:-unset}" >> "$TRACE"\n'
            body += '[ "${VITE_COGNITO_SIGN_IN_UI:-custom}" = hosted ] || [[ "${VITE_COGNITO_USER_POOL_ID:-}" =~ ^ap-southeast-1_[A-Za-z0-9]+$ ]]\n'
        path.write_bytes(body.encode())
        path.chmod(0o755)
    extra_env = {}
    if plan_json is not None:  # what the fake `tofu show -json` prints for every stack
        (tmp_path / "plan.json").write_text(plan_json, encoding="utf-8")
        extra_env["PLAN_JSON_FILE"] = str(tmp_path / "plan.json")
    env = {**os.environ, **extra_env, "REAL_PYTHON": sys.executable, "FAIL_MIGRATION": str(int(fail_migration)), "IMAGE_ABSENT": str(int(image_absent)), "TRANSCRIBE_ROLLOUT": rollout, "ASSESSMENT_ROLLOUT": assessment_rollout, "ECR_DENIED": str(int(ecr_denied)),
           "AURORA_CLUSTER_ARN": "must-not-use-inherited-target", "AURORA_SECRET_ARN": "wrong-target",
           "AURORA_DATABASE": "wrong_database"}
    import json
    env["ASSESSMENT_ACTIVE_JSON"] = json.dumps(assessment_active)
    env["VITE_COGNITO_SIGN_IN_UI"] = sign_in_ui
    if pool_id is None:
        env.pop("VITE_COGNITO_USER_POOL_ID", None)
    else:
        env["VITE_COGNITO_USER_POOL_ID"] = pool_id
    # PWD is resolved by Bash on each platform; fake tools precede every real deployment tool.
    done = subprocess.run([bash, "-c", 'export PATH="$PWD/stubs:$PATH" TRACE="$PWD/trace"; bash scripts/deploy.sh "$@"', "release-test", *args],
                          cwd=tmp_path, env=env, capture_output=True, text=True, timeout=30)
    trace = (tmp_path / "trace").read_text() if (tmp_path / "trace").exists() else ""
    return done, trace


def test_plan_only_lists_files_without_sql_or_release(tmp_path):
    done, trace = release(tmp_path, "plan", "--spa")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "inventory" in trace
    assert "migration-plan" not in trace and "migration-apply" not in trace
    assert "release-spa" not in trace and "release-images" not in trace
    assert "tofu:tofu:apply" not in trace and "tofu:workloads:apply" not in trace


def test_unbuilt_backend_still_previews_workloads_using_exact_live_core_digest(tmp_path):
    done, trace = release(tmp_path, "plan", image_absent=True)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "lambda get-function" in trace and "tofu:workloads:plan" in trace
    assert "Preview uses the currently deployed Core digest" in done.stdout
    assert "migration-apply" not in trace and "release-images.sh" not in trace


def test_ecr_permission_error_stops_instead_of_masking_as_an_unbuilt_backend(tmp_path):
    done, trace = release(tmp_path, "plan", ecr_denied=True)
    assert done.returncode != 0 and "AccessDeniedException" in done.stderr
    assert "lambda get-function" not in trace and "tofu:workloads:plan" not in trace
    assert "release-images.sh" not in trace


@pytest.mark.parametrize("phase", ["staged", "active"])
def test_audio_rollout_uses_reviewed_overlay_after_private_base_settings(tmp_path, phase):
    done, trace = release(tmp_path, "plan", "--slices", "core-audit,imports,channels,transcribe", rollout=phase)
    assert done.returncode == 0, done.stdout + done.stderr
    assert f"-var-file=prod.tfvars -out=workloads.tfplan -var-file=transcribe-{phase}.tfvars.example" in trace


def test_audio_rollout_cannot_omit_existing_live_slices(tmp_path):
    done, trace = release(tmp_path, "plan", "--slices", "core-audit,transcribe")
    assert done.returncode != 0 and "must preserve core-audit,imports,channels" in done.stderr
    assert "tofu:tofu:apply" not in trace and "tofu:workloads:apply" not in trace


def test_approved_release_migrates_before_lambda_and_spa(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", "--spa")
    assert done.returncode == 0, done.stdout + done.stderr
    events = ["tofu:tofu:apply", "migration-plan", "migration-apply", "aws:ecr describe-images", "tofu:workloads:apply", "release-spa.sh"]
    positions = [trace.index(event) for event in events]
    assert positions == sorted(positions)


def test_migration_failure_stops_image_lambda_and_spa(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", "--spa", fail_migration=True)
    assert done.returncode != 0
    assert "migration-apply" in trace
    assert "aws:ecr" not in trace and "tofu:workloads:apply" not in trace
    assert "release-spa.sh" not in trace and "release-images.sh" not in trace


def test_unapproved_noninteractive_release_stops_before_sql(tmp_path):
    done, trace = release(tmp_path, "apply", "--spa")
    assert done.returncode != 0
    assert "migration-plan" not in trace and "migration-apply" not in trace
    assert "tofu:tofu:apply" not in trace and "aws:ecr" not in trace


def test_slices_default_to_the_committed_file_and_can_be_overridden(tmp_path):
    done, _ = release(tmp_path, "plan")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Slices: core-audit (from deploy/slices.txt)" in done.stdout
    done, _ = release(tmp_path, "plan", "--slices", "core-audit")
    assert "Slices: core-audit (from --slices)" in done.stdout


def test_spa_command_releases_only_the_spa(tmp_path):
    done, trace = release(tmp_path, "spa")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "release-spa.sh" in trace
    assert "tofu:workloads:init" in trace and "tofu:workloads:output" in trace
    assert "tofu:tofu:init" in trace and "tofu:tofu:output -raw cognito_user_pool_id" in trace
    assert "spa-pool:ap-southeast-1_SyntheticPool" in trace
    for forbidden in ("inventory", "migration-plan", "migration-apply", "aws:ecr", "release-images.sh",
                      "tofu:tofu:apply", "tofu:workloads:apply", "tofu:workloads:plan", "tofu:tofu:plan"):
        assert forbidden not in trace, forbidden


def test_spa_only_uses_supplied_public_pool_without_reading_foundation(tmp_path):
    done, trace = release(tmp_path, "spa", pool_id="ap-southeast-1_SuppliedPool")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "spa-pool:ap-southeast-1_SuppliedPool" in trace
    assert "tofu:tofu:init" not in trace and "cognito_user_pool_id" not in trace


def test_hosted_spa_rollback_needs_no_public_pool_id(tmp_path):
    done, trace = release(tmp_path, "spa", sign_in_ui="hosted")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "spa-pool:unset" in trace and "cognito_user_pool_id" not in trace


def test_spa_command_takes_no_slices_or_rollback_flags(tmp_path):
    for flag in (["--slices", "core-audit"], ["--rollback"], ["--spa"]):
        done, trace = release(tmp_path, "spa", *flag)
        assert done.returncode != 0 and "release-spa.sh" not in trace
        assert "'spa' takes only --var-file" in done.stderr


def test_rollback_skips_migrations_and_never_builds(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", "--rollback")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "migration-plan" not in trace and "migration-apply" not in trace
    assert "release-images.sh" not in trace and "release-spa.sh" not in trace
    assert "tofu:tofu:apply" in trace and "tofu:workloads:apply" in trace
    assert "database migrations skipped" in done.stdout


def test_rollback_cannot_release_the_spa(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", "--rollback", "--spa")
    assert done.returncode != 0
    assert "does not release the SPA" in done.stderr
    assert trace == "" or "tofu:" not in trace


def plan_with(*changes):
    import json
    return json.dumps({"resource_changes": [
        {"address": address, "type": address.split(".")[0], "change": {"actions": actions}} for address, actions in changes]})


DESTROY_PLAN = plan_with(("aws_lambda_function.wa_adapter", ["delete"]))
REPLACE_PLAN = plan_with(("aws_lambda_function.core", ["delete", "create"]))


def test_unattended_apply_refuses_a_plan_that_destroys_resources(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", plan_json=DESTROY_PLAN)
    assert done.returncode != 0
    assert "destroy aws_lambda_function.wa_adapter" in done.stdout
    assert "--allow-destroy" in done.stderr and "deploy/slices.txt" in done.stderr
    # refused before the first stack was applied, and nothing later ran
    assert "tofu:tofu:apply" not in trace and "migration-apply" not in trace
    assert "tofu:workloads:apply" not in trace and "release-images.sh" not in trace


def test_replacement_counts_as_destruction(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", plan_json=REPLACE_PLAN)
    assert done.returncode != 0
    assert "replace aws_lambda_function.core" in done.stdout
    assert "tofu:tofu:apply" not in trace


def test_allow_destroy_lets_an_unattended_apply_proceed_and_still_lists_the_plan(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", "--allow-destroy", plan_json=DESTROY_PLAN)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "destroy aws_lambda_function.wa_adapter" in done.stdout
    assert "tofu:tofu:apply" in trace and "tofu:workloads:apply" in trace


def test_plan_only_lists_destroys_but_does_not_fail(tmp_path):
    done, trace = release(tmp_path, "plan", plan_json=DESTROY_PLAN)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "removes 1 resource(s)" in done.stdout and "tofu:tofu:apply" not in trace


def test_allow_destroy_is_only_for_apply(tmp_path):
    for args in (("plan", "--allow-destroy"), ("spa", "--allow-destroy")):
        done, trace = release(tmp_path, *args)
        assert done.returncode != 0 and trace == ""


DEPLOYMENT_REPLACE = ("aws_api_gateway_deployment.crm[0]", ["create", "delete"])


def test_replacing_the_api_gateway_deployment_is_routine_and_does_not_block(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", plan_json=plan_with(DEPLOYMENT_REPLACE))
    assert done.returncode == 0, done.stdout + done.stderr
    assert "replaces, by design (not counted)" in done.stdout and "aws_api_gateway_deployment.crm[0]" in done.stdout
    assert "removes" not in done.stdout
    assert "tofu:tofu:apply" in trace and "tofu:workloads:apply" in trace


def test_a_real_destroy_next_to_the_deployment_replacement_still_blocks(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes",
                          plan_json=plan_with(DEPLOYMENT_REPLACE, ("aws_lambda_function.wa_adapter", ["delete"])))
    assert done.returncode != 0
    assert "removes 1 resource(s)" in done.stdout and "destroy aws_lambda_function.wa_adapter" in done.stdout
    assert "tofu:tofu:apply" not in trace


def test_deleting_the_deployment_outright_is_not_exempt(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", plan_json=plan_with(("aws_api_gateway_deployment.crm[0]", ["delete"])))
    assert done.returncode != 0
    assert "destroy aws_api_gateway_deployment.crm[0]" in done.stdout
    assert "tofu:tofu:apply" not in trace


def test_other_replacements_are_still_counted(tmp_path):
    done, _ = release(tmp_path, "apply", "--yes", plan_json=plan_with(("aws_api_gateway_stage.crm[0]", ["delete", "create"])))
    assert done.returncode != 0 and "replace aws_api_gateway_stage.crm[0]" in done.stdout


@pytest.mark.parametrize("phase", ["staged", "active"])
def test_assessment_phase_reaches_both_stacks_without_changing_audio_overlay(tmp_path, phase):
    done, trace = release(tmp_path, "plan", "--slices", "core-audit,imports,channels,transcribe", assessment_rollout=phase)
    assert done.returncode == 0, done.stdout + done.stderr
    assert trace.count("-var assessment_rollout=" + phase) == 2
    assert "-var-file=transcribe-staged.tfvars.example" in trace


def test_assessment_spa_reads_actual_public_identity_outputs(tmp_path):
    done, trace = release(tmp_path, "spa", assessment_rollout="active")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "output -json assessment_identity" in trace
    assert "release-spa.sh" in trace


def test_bad_assessment_mode_cannot_apply_either_stack(tmp_path):
    done, trace = release(tmp_path, "apply", "--yes", assessment_rollout="typo")
    assert done.returncode != 0
    assert "tofu:tofu:apply" not in trace and "tofu:workloads:apply" not in trace


def test_manual_assessment_modes_cannot_run_the_infrastructure_apply_job():
    source=(ROOT / ".github/workflows/deploy.yml").read_text()
    condition=source.split("\n  apply:\n",1)[1].split("concurrency:",1)[0]
    assert "inputs.mode != 'plan'" not in condition
    for mode in ("apply", "rollback", "rollback-spa"):
        assert "inputs.mode == '"+mode+"'" in condition
    assert "assessment-preview" not in condition and "assessment-provision" not in condition
    account_job=source.split("\n  assessment-accounts:\n",1)[1]
    assert "test \"$REF\" = refs/heads/main" in account_job
    assert "group: deploy-apply" in account_job
    assert 'python scripts/provision-assessment.py' in account_job


def test_staff_relink_is_explicit_only_in_the_manual_assessment_job():
    source = (ROOT / ".github/workflows/deploy.yml").read_text()
    option = source.split("      assessment_relink_existing_staff:\n", 1)[1].split("\npermissions:", 1)[0]
    assert "type: boolean" in option and "default: false" in option
    job = source.split("\n  assessment-accounts:\n", 1)[1]
    assert "RELINK_EXISTING_STAFF: ${{ inputs.assessment_relink_existing_staff }}" in job
    assert 'if [ "$RELINK_EXISTING_STAFF" = true ]; then' in job
    assert "args+=(--relink-existing-staff)" in job
    assert 'if [ "$MODE" = assessment-provision ]; then args+=(--confirm-relink relink-assessment-staff); fi' in job
    assert "--relink-existing-staff" not in source.split("\n  assessment-accounts:\n", 1)[0]


@pytest.mark.parametrize("phase,active,expected", [
    ("staged", False, "0"), ("staged", "false", "0"),
    ("staged", True, "0"), ("active", False, "0"),
    ("active", "false", "0"), ("active", True, "1"),
])
def test_assessment_spa_enablement_requires_active_phase_and_a_real_true_boolean(tmp_path, phase, active, expected):
    done, trace = release(tmp_path, "spa", assessment_rollout=phase, assessment_active=active)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "assessment-enabled:"+expected in trace
