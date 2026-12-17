import json
import hashlib
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
POWERSHELL = "powershell.exe"
CAPTURE = ROOT / "scripts" / "release" / "capture_chapter_planning_baseline.ps1"
CLEANUP = ROOT / "scripts" / "release" / "compact_and_clean_predeployment_artifacts.ps1"
RESTORE = ROOT / "scripts" / "release" / "restore_chapter_planning_baseline.ps1"
OPTIMIZE_GIT = ROOT / "scripts" / "release" / "optimize_codex_git_objects.ps1"


def _run(script: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


def test_baseline_manifest_only_records_reproducible_current_installation(tmp_path: Path) -> None:
    """Catches a baseline script that omits source/data/environment recovery evidence."""
    manifest = tmp_path / "baseline-manifest.json"

    result = _run(
        CAPTURE,
        "-TargetRoot",
        str(ROOT),
        "-OutputRoot",
        str(tmp_path / "snapshot"),
        "-ManifestPath",
        str(manifest),
        "-ManifestOnly",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
    assert payload["schema_version"] == "italus.chapter-planning-baseline.v1"
    assert Path(payload["target_root"]).resolve() == ROOT.resolve()
    assert payload["git"]["head"]
    assert "app" in payload["source_roots"]
    assert "frontend" in payload["source_roots"]
    assert "data/projects" in payload["project_data_roots"]
    assert ".git" in payload["excluded_roots"]
    assert ".venv" in payload["excluded_roots"]
    assert "tmp" in payload["excluded_roots"]
    assert payload["environment"]["python"]


def test_cleanup_dry_run_lists_only_explicit_safe_targets(tmp_path: Path) -> None:
    """Catches an over-broad cleanup script that could target runtime or project data."""
    manifest = tmp_path / "cleanup-dry-run.json"

    result = _run(
        CLEANUP,
        "-TargetRoot",
        str(ROOT),
        "-Mode",
        "DryRun",
        "-ManifestPath",
        str(manifest),
    )

    assert result.returncode == 0, result.stdout + result.stderr
    payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
    relative_targets = {item["relative_path"] for item in payload["targets"]}
    assert ".test_runs" in relative_targets
    assert ".pytest_cache" in relative_targets
    assert ".test-artifacts" in relative_targets
    assert "tmp/gemma3-4b-repair.gguf" in relative_targets
    assert "tmp/nli-moritz-base-int8-onnx" in relative_targets
    assert "tmp/nli-deberta-v3-base-onnx" in relative_targets
    assert ".git" not in relative_targets
    assert ".venv" not in relative_targets
    assert "data" not in relative_targets
    assert "data/models/nli-deberta-v3-xsmall-onnx" not in relative_targets
    assert all(item["within_target_root"] is True for item in payload["targets"])
    assert all(item["action"] == "would_remove" for item in payload["targets"] if item["exists"])


def test_cleanup_rejects_a_non_italus_root(tmp_path: Path) -> None:
    """Catches removal against a directory that lacks the Italus runtime markers."""
    result = _run(
        CLEANUP,
        "-TargetRoot",
        str(tmp_path),
        "-Mode",
        "DryRun",
        "-ManifestPath",
        str(tmp_path / "cleanup.json"),
    )

    assert result.returncode != 0
    assert "Italus workspace markers" in (result.stdout + result.stderr)


def test_restore_verifies_archives_and_reconstructs_runtime_tree(tmp_path: Path) -> None:
    """Catches a restore script that reports success without rebuilding source and project data."""
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    source_archive = snapshot / "source.zip"
    project_archive = snapshot / "project.zip"
    with zipfile.ZipFile(source_archive, "w") as archive:
        archive.writestr("app/services/marker.txt", "source-ok")
        archive.writestr("frontend/workspace.js", "// restored")
        archive.writestr("run_dev.ps1", "# restored")
    with zipfile.ZipFile(project_archive, "w") as archive:
        archive.writestr("projects/demo/state.json", '{"restored":true}')

    def record(path: Path) -> dict[str, object]:
        return {
            "relative_path": path.name,
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }

    (snapshot / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "italus.chapter-planning-baseline.v1",
                "artifacts": {
                    "source_archive": record(source_archive),
                    "project_data_archive": record(project_archive),
                    "git_bundle": None,
                },
            }
        ),
        encoding="utf-8",
    )
    destination = tmp_path / "restored"

    result = _run(
        RESTORE,
        "-SnapshotRoot",
        str(snapshot),
        "-DestinationRoot",
        str(destination),
        "-SkipGit",
        "-SkipSmoke",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert (destination / "app" / "services" / "marker.txt").read_text() == "source-ok"
    assert (destination / "frontend" / "workspace.js").exists()
    assert json.loads((destination / "data" / "projects" / "demo" / "state.json").read_text()) == {
        "restored": True
    }


def test_restore_checks_out_the_captured_branch_from_bundle(tmp_path: Path) -> None:
    """Catches a bundle restore that leaves the recovered repository without a checked-out branch."""
    repository = tmp_path / "repository"
    repository.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repository, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "restore@example.invalid"], cwd=repository, check=True)
    subprocess.run(["git", "config", "user.name", "Restore Test"], cwd=repository, check=True)
    (repository / "seed.txt").write_text("seed", encoding="utf-8")
    subprocess.run(["git", "add", "seed.txt"], cwd=repository, check=True)
    subprocess.run(["git", "commit", "-m", "seed"], cwd=repository, check=True, capture_output=True)

    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    source_archive = snapshot / "source.zip"
    project_archive = snapshot / "project.zip"
    bundle = snapshot / "branches.bundle"
    with zipfile.ZipFile(source_archive, "w") as archive:
        archive.writestr("app/services/marker.txt", "source-ok")
        archive.writestr("frontend/workspace.js", "// restored")
        archive.writestr("run_dev.ps1", "# restored")
    with zipfile.ZipFile(project_archive, "w") as archive:
        archive.writestr("projects/demo/state.json", "{}")
    subprocess.run(
        ["git", "bundle", "create", str(bundle), "--branches", "--tags"],
        cwd=repository,
        check=True,
        capture_output=True,
    )

    def record(path: Path) -> dict[str, object]:
        return {
            "relative_path": path.name,
            "bytes": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        }

    (snapshot / "manifest.json").write_text(
        json.dumps(
            {
                "schema_version": "italus.chapter-planning-baseline.v1",
                "git": {"branch": "main"},
                "artifacts": {
                    "source_archive": record(source_archive),
                    "project_data_archive": record(project_archive),
                    "git_bundle": record(bundle),
                },
            }
        ),
        encoding="utf-8",
    )
    short_parent = ROOT / ".test-artifacts"
    short_parent.mkdir(exist_ok=True)
    destination = short_parent / f"restore-{uuid.uuid4().hex[:8]}"
    try:
        result = _run(
            RESTORE,
            "-SnapshotRoot",
            str(snapshot),
            "-DestinationRoot",
            str(destination),
            "-SkipSmoke",
        )

        assert result.returncode == 0, result.stdout + result.stderr
        branch = subprocess.run(
            ["git", "branch", "--show-current"],
            cwd=destination,
            text=True,
            capture_output=True,
            check=True,
        ).stdout.strip()
        assert branch == "main"
    finally:
        shutil.rmtree(destination, ignore_errors=True)


def test_git_optimization_removes_only_codex_refs_and_preserves_main(tmp_path: Path) -> None:
    """Catches Git cleanup that removes a protected branch or leaves Codex-only objects reachable."""
    repository = tmp_path / "repo"
    repository.mkdir()
    subprocess.run(["git", "init", "-b", "main"], cwd=repository, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "cleanup@example.invalid"], cwd=repository, check=True)
    subprocess.run(["git", "config", "user.name", "Cleanup Test"], cwd=repository, check=True)
    (repository / "app" / "services").mkdir(parents=True)
    (repository / "frontend").mkdir()
    (repository / "frontend" / "workspace.js").write_text("// marker", encoding="utf-8")
    (repository / "run_dev.ps1").write_text("# marker", encoding="utf-8")
    (repository / "seed.txt").write_text("main", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repository, check=True)
    subprocess.run(["git", "commit", "-m", "main"], cwd=repository, check=True, capture_output=True)
    main_head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repository, text=True, capture_output=True, check=True
    ).stdout.strip()

    (repository / "codex-only.bin").write_bytes(b"codex-only" * 1000)
    subprocess.run(["git", "add", "codex-only.bin"], cwd=repository, check=True)
    subprocess.run(["git", "commit", "-m", "codex snapshot"], cwd=repository, check=True, capture_output=True)
    codex_commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repository, text=True, capture_output=True, check=True
    ).stdout.strip()
    subprocess.run(["git", "reset", "--hard", main_head], cwd=repository, check=True, capture_output=True)
    codex_ref = "refs/codex/turn-diffs/captures/test/base"
    subprocess.run(["git", "update-ref", codex_ref, codex_commit], cwd=repository, check=True)

    bundle = tmp_path / "branches.bundle"
    subprocess.run(
        ["git", "bundle", "create", str(bundle), "--branches", "--tags"],
        cwd=repository,
        check=True,
        capture_output=True,
    )
    manifest = tmp_path / "git-cleanup.json"
    result = _run(
        OPTIMIZE_GIT,
        "-TargetRoot",
        str(repository),
        "-BundlePath",
        str(bundle),
        "-ManifestPath",
        str(manifest),
        "-Mode",
        "Apply",
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=repository, text=True, capture_output=True, check=True
    ).stdout.strip() == main_head
    assert subprocess.run(
        ["git", "show-ref", "--verify", "--quiet", codex_ref], cwd=repository
    ).returncode != 0
    assert subprocess.run(
        ["git", "cat-file", "-e", f"{codex_commit}^{{commit}}"], cwd=repository
    ).returncode != 0
    payload = json.loads(manifest.read_text(encoding="utf-8-sig"))
    assert payload["protected_refs_unchanged"] is True
    assert payload["deleted_codex_ref_count"] == 1
