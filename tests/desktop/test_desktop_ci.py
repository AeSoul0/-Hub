"""
@file tests/desktop/test_desktop_ci.py
@description The desktop app is tested in CI on the systems it is installed
on, and ci.yml being split into smaller workflows must not change that:

- Windows (the owner's PC): the backend tests and every test of
  tests/desktop/ run on a Windows runner, with the desktop tests required
  (AEHUB_REQUIRE_DESKTOP_TEST=1, so a missing PostgreSQL fails instead of
  skipping), on the runner's PostgreSQL with pgvector built exactly as the
  installer bundles it, and the static frontend in a real Chromium;
- the Windows installer is built from that same pgvector build, its bundled
  engine smoke-tested, installed and uninstalled;
- Fedora: the RPM is upgraded through DNF from the newest older release and
  launched, on two Fedora releases;
- Ubuntu: the .deb (ADR-095) is installed through apt, which brings Python
  3.12, PostgreSQL 16 and pgvector, launched and removed; both packages come
  from one build and ship flat in one artifact, with one checksum list;
- Linux: the engine sidecar and the browser smoke test run against real
  PostgreSQL binaries with pgvector;
- a pull request builds the installers only with the `desktop-build` label
  and never from a fork, and never gets the signing secrets.

These run on runners no laptop has, so this test reads the workflows.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import yaml

ROOT = Path(__file__).resolve().parents[2]
GITHUB = ROOT / ".github"


def _yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8"))


CI = _yaml(GITHUB / "workflows" / "ci.yml")["jobs"]


def _job(caller: str, name: str) -> dict:
    return _yaml(ROOT / CI[caller]["uses"])["jobs"][name]


def _steps(job: dict) -> Dict[str, dict]:
    return {step.get("name", step.get("uses", "")): step for step in job["steps"]}


def _uses(job: dict) -> List[str]:
    return [step.get("uses", "") for step in job["steps"]]


def _action(name: str) -> dict:
    return _yaml(GITHUB / "actions" / name / "action.yml")


def test_every_desktop_test_runs_on_windows_and_must_not_skip():
    job = _job("windows", "backend-windows")
    assert job["runs-on"].startswith("windows")
    step = _steps(job)["Desktop Experience on Windows"]
    assert "pytest ../tests/desktop/ " in step["run"]
    assert step["env"]["AEHUB_REQUIRE_DESKTOP_TEST"] == "1"
    assert step["env"]["AEHUB_BROWSER_SMOKE"] == "1"
    assert "playwright install chromium" in step["run"]
    # The backend tests too, on Windows paths and folders.
    assert "pytest ../tests/ " in _steps(job)["Run the Backend Tests on Windows"]["run"]


def test_windows_tests_and_installer_use_the_same_postgres_build():
    """The desktop tests on Windows run on the pgvector the installer ships."""
    tests = _job("windows", "backend-windows")
    installer = _job("desktop-windows", "desktop-windows")
    assert "./.github/actions/pgvector-windows" in _uses(tests)
    assert "./.github/actions/pgvector-windows" in _uses(installer)
    # Neither job pins its own pgvector version: the action's default rules.
    for job in (tests, installer):
        for step in job["steps"]:
            if step.get("uses") == "./.github/actions/pgvector-windows":
                assert "pgvector-tag" not in step.get("with", {})
    # The tests find it through AEHUB_TEST_PG_BIN (tests/desktop/desktop_harness.py).
    exported = next(
        s for s in tests["steps"] if s.get("uses") == "./.github/actions/pgvector-windows"
    )
    assert exported["with"]["export-test-bin"] == "true"
    action = _action("pgvector-windows")
    assert action["inputs"]["pgvector-tag"]["default"].startswith("v")
    script = action["runs"]["steps"][0]["run"]
    assert "AEHUB_TEST_PG_BIN" in script and "PGROOT" in script
    assert 'throw "pgvector build failed"' in script


def test_the_desktop_jobs_serve_the_static_frontend():
    """The app serves frontend/out: every desktop job builds the static export."""
    action = _action("static-frontend")
    step = action["runs"]["steps"][0]
    assert step["env"]["AEHUB_STATIC_EXPORT"] == "1"
    assert "npm ci" in step["run"] and "test -f out/index.html" in step["run"]
    # bash on Windows too, where the default shell is pwsh.
    assert step["shell"] == "bash"
    for caller, name in (
        ("windows", "backend-windows"),
        ("desktop-windows", "desktop-windows"),
        ("linux-installer", "linux-installer"),
    ):
        assert "./.github/actions/static-frontend" in _uses(_job(caller, name)), name


def test_the_windows_installer_is_smoke_tested_installed_and_removed():
    steps = _steps(_job("desktop-windows", "desktop-windows"))
    assert "smoke_sidecar.py" in steps["Smoke Test the Bundled Engine"]["run"]
    assert "--pg-root" in steps["Assemble the App Bundle"]["run"]
    tried = steps["Install and Uninstall the Installer"]["run"]
    assert '"/S"' in tried and "uninstall.exe" in tried
    assert "initdb.exe" in tried  # the bundled PostgreSQL is really installed
    assert "The $shown shortcut is left in" in tried  # nothing left behind


def test_fedora_upgrades_and_launches_the_rpm():
    steps = _steps(_job("linux-installer", "linux-installer"))
    run = steps["Upgrade through DNF and launch the RPM on Fedora"]["run"]
    assert "for fedora in 43 45" in run
    assert "dnf -y install /previous/*.rpm" in run  # the upgrade path
    assert "sha256sum --check" in run  # the previous release is the published one
    assert "smoke_fedora.sh" in run
    assert (ROOT / "desktop" / "scripts" / "smoke_fedora.sh").is_file()


def test_ubuntu_installs_launches_and_removes_the_deb():
    job = _job("linux-installer", "linux-installer")
    # One check for both Linux packages: `installer / linux`, not `fedora`.
    assert job["name"] == "linux"

    steps = _steps(job)
    build = steps["Build the Linux packages"]["run"]
    assert "--bundles rpm,deb" in build
    assert 'dpkg-deb --field "${debs[0]}" Version' in build  # the version of the tag
    assert "SHA256SUMS-linux.txt" in build and "*.rpm *.deb" in build
    run = steps["Upgrade through apt and launch the deb on Ubuntu"]["run"]
    assert '"ubuntu:$ubuntu"' in run and "for ubuntu in 24.04" in run
    assert "apt-get install -y /packages/*.deb" in run
    assert "apt-get install -y /previous/*.deb" in run  # the upgrade path
    assert "test -x /usr/lib/postgresql/16/bin/initdb" in run
    assert "smoke_fedora.sh" in run  # the same launch check as on Fedora
    assert 'apt-get remove -y "$package_name"' in run
    # A list that names the .deb too still checks an older release with only the RPM.
    assert run.count("--ignore-missing") == 1
    assert "--ignore-missing" in steps["Upgrade through DNF and launch the RPM on Fedora"]["run"]
    upload = next(step for step in job["steps"] if step.get("name") == "Upload Linux installer")
    assert "dist-linux/*.deb" in upload["with"]["path"]


def test_the_deb_needs_what_the_engine_runs_on():
    import json

    conf = json.loads(
        (ROOT / "desktop" / "src-tauri" / "tauri.conf.json").read_text(encoding="utf-8")
    )
    depends = conf["bundle"]["linux"]["deb"]["depends"]
    for package in (
        "python3.12",
        "postgresql-16",
        "postgresql-16-pgvector",
        "gnome-keyring",
        "pkexec",
    ):
        assert package in depends
    main = (ROOT / "desktop" / "src-tauri" / "src" / "main.rs").read_text(encoding="utf-8")
    # Debian keeps initdb and pg_ctl out of PATH; the updater installs through apt.
    assert '"/usr/lib/postgresql/16/bin"' in main
    assert '"/usr/bin/apt-get", "--assume-yes", "install"' in main


def test_a_checksum_signature_only_with_its_secret():
    build = _steps(_job("linux-installer", "linux-installer"))["Build the Linux packages"]["run"]
    assert 'if [[ -n "$LINUX_GPG_PRIVATE_KEY" ]]' in build
    assert "--detach-sign --output SHA256SUMS-linux.txt.asc" in build
    assert "gpg --batch --verify" in build  # checked right after
    publish = _yaml(GITHUB / "workflows" / "desktop-publish.yml")["jobs"]["desktop-release"]
    script = _steps(publish)["Publish to the GitHub Release"]["run"]
    assert "SHA256SUMS-linux.txt.asc" in script and "*.deb" in script


def test_linux_runs_the_desktop_sidecar_and_browser_smoke():
    job = _job("build-and-test", "build-and-test")
    steps = _steps(job)
    assert (
        "AEHUB_TEST_PG_BIN"
        in steps["PostgreSQL Binaries with pgvector (desktop sidecar test)"]["run"]
    )
    assert steps["Run Unit and E2E Tests (M16 Gates)"]["env"]["AEHUB_REQUIRE_DESKTOP_TEST"] == "1"
    smoke = steps["Browser Smoke (Playwright)"]
    assert smoke["env"]["AEHUB_REQUIRE_DESKTOP_TEST"] == "1"
    assert (
        "test_desktop_sidecar.py" in smoke["run"] and "test_desktop_experience.py" in smoke["run"]
    )


def test_a_pull_request_builds_installers_only_with_the_label_and_never_from_a_fork():
    for name in ("desktop-windows", "linux-installer"):
        condition = CI[name]["if"]
        assert "contains(github.event.pull_request.labels.*.name, 'desktop-build')" in condition
        assert "github.event.pull_request.head.repo.full_name == github.repository" in condition
        assert "github.event_name == 'workflow_dispatch'" in condition
        assert "startsWith(github.ref, 'refs/tags/v')" in condition
    label = (GITHUB / "workflows" / "desktop-build-label.yml").read_text(encoding="utf-8")
    assert "github.event.label.name == 'desktop-build'" in label
    assert "github.event.pull_request.head.repo.full_name == github.repository" in label


def test_a_pull_request_never_gets_the_signing_secrets():
    """`secrets: inherit` passes them to the called workflow: each use must still refuse a pull request."""
    for caller, name, step in (
        ("desktop-windows", "desktop-windows", "Build the Installer (Tauri)"),
        ("linux-installer", "linux-installer", "Build the Linux packages"),
    ):
        assert CI[caller]["secrets"] == "inherit"
        env = _steps(_job(caller, name))[step]["env"]
        assert env, name
        for key, value in env.items():
            assert value.startswith("${{ github.event_name != 'pull_request' && secrets."), (
                f"{name}: {key}"
            )


def test_windows_signs_with_either_method_and_checks_the_signature():
    """The certificate is still to be chosen (ADR-095): both ways are ready, each only with its secrets."""
    step = _steps(_job("desktop-windows", "desktop-windows"))["Build the Installer (Tauri)"]
    run, env = step["run"], step["env"]
    for key in (
        "WINDOWS_CERTIFICATE",
        "AZURE_SIGNING_ENDPOINT",
        "AZURE_CLIENT_SECRET",
        "AZURE_TENANT_ID",
    ):
        assert key in env
    # The signtool plug-in is one pinned package, checked before use.
    assert "microsoft.artifactsigning.client.1.0.151.nupkg" in run
    assert "Get-FileHash $package -Algorithm SHA256" in run
    # Whichever signed, Windows must read the signature as valid.
    assert "Get-AuthenticodeSignature" in run and "-ne 'Valid'" in run
    sign = (ROOT / "desktop" / "scripts" / "sign.ps1").read_text(encoding="utf-8")
    assert "/dlib $env:AEHUB_AZURE_SIGNING_DLIB" in sign and "/f $env:AEHUB_SIGNING_PFX" in sign
    assert "verify /pa /tw" in sign  # checked and timestamped
    # No secret on a command line a log could print.
    assert "$env:AZURE_CLIENT_SECRET" not in sign
