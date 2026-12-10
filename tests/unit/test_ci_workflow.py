"""
@file tests/unit/test_ci_workflow.py
@description The release path of ci.yml (ADR-090). On a version tag the
four test jobs are skipped and `tested` checks them instead; GitHub skips by
default every job with a skipped job anywhere above it, so each job after
them must say when it runs (`!cancelled()`), or the release is silently
never published. These jobs run only on a tag, which no pull request
exercises: this reads the workflow instead.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, Set

import yaml

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = yaml.safe_load((ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8"))
JOBS: Dict[str, dict] = WORKFLOW["jobs"]
TESTS = {"build-and-test", "docker-images", "windows-launcher", "backend-windows"}
RELEASE = {"tested", "desktop-windows", "linux-installer", "updater-manifest", "desktop-release"}


def _needs(name: str) -> Set[str]:
    needs = JOBS[name].get("needs", [])
    return {needs} if isinstance(needs, str) else set(needs)


def _above(name: str) -> Set[str]:
    seen: Set[str] = set()
    todo = list(_needs(name))
    while todo:
        job = todo.pop()
        if job not in seen:
            seen.add(job)
            todo.extend(_needs(job))
    return seen


def test_the_release_jobs_exist():
    assert RELEASE <= set(JOBS)


def test_the_tests_are_skipped_on_a_tag_and_checked_by_tested():
    for job in TESTS:
        assert "refs/tags/v" in str(JOBS[job].get("if", "")), job
    assert "refs/tags/v" in str(JOBS["tested"]["if"])


def test_every_job_after_a_skipped_one_says_when_it_runs():
    """A job below the skipped tests without !cancelled() is skipped too."""
    for name, job in JOBS.items():
        above = _above(name)
        if not above & (TESTS | {"tested"}):
            continue
        condition = str(job.get("if", ""))
        assert "!cancelled()" in condition or "always()" in condition, (
            f"{name} depends on jobs a tag skips: without !cancelled() GitHub skips it as well"
        )


def test_publishing_needs_both_installers_and_the_manifest_to_succeed():
    assert "needs.desktop-windows.result == 'success'" in JOBS["updater-manifest"]["if"]
    assert "needs.linux-installer.result == 'success'" in JOBS["updater-manifest"]["if"]
    assert "needs.updater-manifest.result == 'success'" in JOBS["desktop-release"]["if"]


def test_windows_shows_the_ae_name_and_the_installer_is_tried():
    """
    Windows shows ÆHub while the files keep "AEHub" (GitHub renames release
    assets with Æ, and the install folder and registry keys must not move
    under an update): the installer hooks rename what the owner sees, and
    the Windows job installs and uninstalls the built installer to check it.
    """
    import json

    config = json.loads((ROOT / "desktop" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    assert config["productName"] == "AEHub"
    hooks = ROOT / "desktop" / "src-tauri" / config["bundle"]["windows"]["nsis"]["installerHooks"]
    text = hooks.read_text(encoding="utf-8")
    assert '!define AEHUB_SHOWN_NAME "ÆHub"' in text
    assert "NSIS_HOOK_POSTINSTALL" in text and "NSIS_HOOK_PREUNINSTALL" in text

    steps = {step.get("name"): step for step in JOBS["desktop-windows"]["steps"]}
    tried = steps["Install and Uninstall the Installer"]["run"]
    assert "0x00C6" in tried and "uninstall.exe" in tried


def test_the_installer_and_the_release_page_say_aehub_with_the_ae():
    """
    The installer's title and pages say ÆHub: Tauri's NSIS template, copied
    for the bundler the pinned CLI uses, with Name changed. A CLI update must
    bring the new template, so the pin is checked here. On the release page
    the files are labelled ÆHub; their names stay ASCII.
    """
    import json

    desktop = ROOT / "desktop"
    config = json.loads((desktop / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8"))
    nsis = config["bundle"]["windows"]["nsis"]
    template = (desktop / "src-tauri" / nsis["template"]).read_text(encoding="utf-8")
    assert template.startswith("Unicode true\n")
    assert 'Name "${AEHUB_SHOWN_NAME}"' in template
    assert 'Name "${PRODUCTNAME}"' not in template
    # The hooks, which define the name, are included before it is used.
    assert template.index('!include "{{installer_hooks}}"') < template.index('Name "${AEHUB_SHOWN_NAME}"')
    assert "tauri-bundler 2.10.2" in template

    package = json.loads((desktop / "package.json").read_text(encoding="utf-8"))
    assert package["devDependencies"]["@tauri-apps/cli"] == "2.12.2", (
        "A new Tauri CLI may use a new NSIS template: copy it into windows/installer.nsi, "
        "mark the ÆHub lines again, then update this pin."
    )

    publish = {step.get("name"): step for step in JOBS["desktop-release"]["steps"]}["Publish to the GitHub Release"]
    assert '"$setup#ÆHub $TAG for Windows' in publish["run"] and '"$rpm#ÆHub $TAG for Fedora' in publish["run"]
