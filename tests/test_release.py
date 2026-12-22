"""Release scripts: the version check and notes (release_notes.py), building and checking the zip
(build_package.py, check_package.py), publishing on Gitea (publish_gitea_release.py) against a fake Gitea server,
working out which releases GitHub still needs (plan_github_releases.py), and the workflows' settings. These run in
both release workflows, so a mistake here would stop or spoil a release.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import zipfile

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_package  # noqa: E402  (scripts/ is put on the path just above)
import check_package  # noqa: E402
import plan_github_releases  # noqa: E402
import release_notes  # noqa: E402

DOMAIN = "cwfis"
REPO = "soullink9/HA-Marketplace-CWFIS"
ZIP = f"{DOMAIN}.zip"
VERSION = json.loads((ROOT / "custom_components" / DOMAIN / "manifest.json").read_text())["version"]


# --- release_notes.py: date versions, the tag must match the manifest and the changelog ------------------------
def notes_script(tag, out_dir, root=ROOT):
    """Run release_notes.py (from `root`, a copy of the repository when a test changes files) for a tag."""
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "release_notes.py"), tag, REPO, str(out_dir / "notes.md")],
        capture_output=True,
        text=True,
    )
    return result.returncode, result.stdout, result.stderr


def repository_copy(tmp_path):
    """The files release_notes.py reads, copied somewhere a test can change them."""
    copy = tmp_path / "copy"
    paths = ["scripts/release_notes.py", "CHANGELOG.md", "hacs.json", f"custom_components/{DOMAIN}/manifest.json"]
    paths += [path for path, _ in release_notes.VERSION_FILES]
    for path in paths:
        (copy / path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / path, copy / path)
    return copy


def test_the_version_is_a_date_version():
    assert release_notes.VERSION_TAG.fullmatch(f"v{VERSION}"), f"manifest.json's version {VERSION} isn't YYYY.M.D"


def test_notes_for_the_integrations_own_version(tmp_path):
    code, out, err = notes_script(f"v{VERSION}", tmp_path)
    assert code == 0, err
    assert f"tag=v{VERSION}\n" in out
    assert f"title=V{VERSION}\n" in out
    notes = (tmp_path / "notes.md").read_text()
    # How to install (the Marketplace, or the zip's own address), then that version's changelog.
    assert f"https://github.com/{REPO}/releases/download/v{VERSION}/{ZIP}" in notes
    assert "Marketplace" in notes
    minimum = json.loads((ROOT / "hacs.json").read_text())["homeassistant"].removesuffix(".0")
    assert f"Home Assistant {minimum} and newer" in notes
    assert "## What's in it" in notes and release_notes.changelog_section(VERSION) is not None
    # Every link is absolute, so it works on the release page.
    assert not re.search(r"\]\((?!https?:|#)", notes)
    assert notes_script(f"V{VERSION}", tmp_path)[0] == 0, "a capital V works too"


def test_another_version_is_refused(tmp_path):
    code, _, err = notes_script("v2020.1.1", tmp_path)
    assert code != 0 and "isn't the integration's version" in err


def test_a_version_without_a_changelog_section_is_refused(tmp_path):
    copy = repository_copy(tmp_path)
    manifest = copy / "custom_components" / DOMAIN / "manifest.json"
    manifest.write_text(json.dumps({**json.loads(manifest.read_text()), "version": "2020.1.1"}))
    code, _, err = notes_script("v2020.1.1", tmp_path, copy)
    assert code != 0 and "no section for 2020.1.1" in err


def test_a_same_day_releases_section_isnt_taken_for_the_first(tmp_path):
    copy = repository_copy(tmp_path)
    changelog = copy / "CHANGELOG.md"
    changelog.write_text(changelog.read_text().replace(f"## {VERSION}\n", f"## {VERSION}.2\n", 1))
    code, _, err = notes_script(f"v{VERSION}", tmp_path, copy)
    assert code != 0 and "no section" in err


@pytest.mark.parametrize(
    "tag",
    [
        VERSION,  # no v
        f"v{VERSION}\nlatest=true",
        f"v{VERSION}/../x",
        f"v{VERSION} ",
        "v2026.01.05",  # leading zeros: PEP 440 would turn it into 2026.1.5, which no longer matches the tag
        "v2026.13.1",
        "v2026.11.32",
        "v2026.11.29.1",  # the first release of a day has no fourth number
        "v2026.11.29.02",
        "v2026.11.29-R2",  # AwesomeVersion reads -R2 as a pre-release and sorts it below 2026.11.29
        "v2026.11.29-beta",
        "v1.4.3",  # the old X.Y.Z versions
        "v٢٠٢٦.١١.٢٩",
        "",
    ],
)
def test_anything_but_a_date_version_tag_is_refused(tmp_path, tag):
    code, _, err = notes_script(tag, tmp_path)
    assert code != 0 and "isn't a version tag" in err


@pytest.mark.parametrize("tag", ["v2026.1.5", "V2026.11.29", "v2026.11.29.2", "v2026.12.31.10"])
def test_date_version_tags_are_accepted(tag):
    assert release_notes.VERSION_TAG.fullmatch(tag)


def test_versions_sort_by_number_not_text():
    versions = ["2026.11.29.10", "2026.11.30", "2026.11.29", "2026.11.9", "2026.11.29.2", "2027.1.1"]
    assert sorted(versions, key=release_notes.version_key) == [
        "2026.11.9",
        "2026.11.29",
        "2026.11.29.2",
        "2026.11.29.10",
        "2026.11.30",
        "2027.1.1",
    ]


def test_release_titles():
    assert release_notes.release_title("2026.11.29") == "V2026.11.29"
    assert release_notes.release_title("2026.11.29.2") == "V2026.11.29.2"


# --- build_package.py and check_package.py: what installs as custom_components/<domain>/ ---------------------
def make_zip(path, files):
    """A zip with the given {name: content}."""
    with zipfile.ZipFile(path, "w") as archive:
        for member, data in files.items():
            archive.writestr(member, data)
    return path


@pytest.fixture(scope="module")
def built():
    """The real build, as {name: bytes}, after checking it passes and builds the same twice."""
    first = build_package.build()
    first_bytes = first.read_bytes()
    assert check_package.problems_in(first) == []
    assert build_package.build().read_bytes() == first_bytes, "building again gives the same zip, byte for byte"
    with zipfile.ZipFile(first) as archive:
        return {name: archive.read(name) for name in archive.namelist()}


def test_the_real_build_holds_only_the_integration(built):
    assert all(name.startswith(f"{DOMAIN}/") for name in built)
    assert not any("__pycache__" in name for name in built)


def replace_manifest(files, **changes):
    """A copy of the zip's files with manifest.json changed."""
    manifest = json.loads(files[f"{DOMAIN}/manifest.json"])
    return {**files, f"{DOMAIN}/manifest.json": json.dumps({**manifest, **changes})}


def tiny_png(size):
    """A PNG header claiming `size`×`size` pixels: all check_package reads."""
    return check_package.PNG_SIGNATURE + b"\0\0\0\rIHDR" + size.to_bytes(4, "big") * 2 + b"\0" * 20


@pytest.mark.parametrize(
    ("label", "change"),
    [
        ("files not inside the folder", lambda f: {name.split("/", 1)[1]: data for name, data in f.items()}),
        ("another version", lambda f: replace_manifest(f, version="2020.1.1")),
        ("another domain", lambda f: replace_manifest(f, domain="something_else")),
        ("__pycache__ left in", lambda f: {**f, f"{DOMAIN}/__pycache__/const.cpython-314.pyc": b"\0"}),
        ("no icon", lambda f: {k: v for k, v in f.items() if k != f"{DOMAIN}/brand/icon.png"}),
        ("no 2x icon", lambda f: {k: v for k, v in f.items() if k != f"{DOMAIN}/brand/icon@2x.png"}),
        ("icon the wrong size", lambda f: {**f, f"{DOMAIN}/brand/icon.png": tiny_png(128)}),
        ("2x icon the wrong size", lambda f: {**f, f"{DOMAIN}/brand/icon@2x.png": tiny_png(256)}),
        ("icon not a PNG", lambda f: {**f, f"{DOMAIN}/brand/icon.png": b"<svg/>"}),
        ("a path climbing out with ..", lambda f: {**f, f"{DOMAIN}/../evil.py": b""}),
    ],
)
def test_a_broken_zip_is_refused(tmp_path, built, label, change):
    assert check_package.problems_in(make_zip(tmp_path / "broken.zip", change(built))) != [], label


def test_a_web_page_saved_as_zip_is_refused(tmp_path):
    page = tmp_path / "page.zip"
    page.write_text("<html>release page</html>")
    assert check_package.problems_in(page) != []


# --- publish_gitea_release.py against a fake Gitea ------------------------------------------------------------
class FakeGitea(BaseHTTPRequestHandler):
    """Just enough of Gitea's release API: releases by tag, create, edit, delete and upload attachments."""

    releases: dict = {}
    calls: list = []
    uploads: dict = {}  # asset id -> (bytes, sent as "attachment", content type)
    next_id = 1

    def log_message(self, *args):
        """Keep the test's output to its results."""

    def reply(self, code, body=None):
        """Send a JSON reply."""
        data = json.dumps(body).encode() if body is not None else b""
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def handle_any(self):
        """Every method: check the token, then act like Gitea's release endpoints."""
        base = "/api/v1/repos/owner/repo"
        path = self.path.split("?")[0]
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        FakeGitea.calls.append((self.command, self.path, self.headers.get("Authorization")))
        if self.headers.get("Authorization") != "token secret":
            return self.reply(401, {"message": "token is required"})
        if not path.startswith(base):
            return self.reply(404, {"message": "not found"})
        path = path[len(base) :]
        if self.command == "GET" and path.startswith("/releases/tags/"):
            tag = path.rsplit("/", 1)[1]
            found = [release for release in FakeGitea.releases.values() if release["tag_name"] == tag]
            if found:
                return self.reply(200, found[0])
            return self.reply(404, {"message": "release not found"})
        if self.command == "POST" and path == "/releases":
            release = {**json.loads(body), "id": FakeGitea.next_id, "assets": []}
            FakeGitea.releases[release["id"]] = release
            FakeGitea.next_id += 1
            return self.reply(201, release)
        match = re.fullmatch(r"/releases/(\d+)(/assets(?:/(\d+))?)?", path)
        if not match or int(match[1]) not in FakeGitea.releases:
            return self.reply(404, {"message": "not found"})
        release = FakeGitea.releases[int(match[1])]
        if self.command == "PATCH" and not match[2]:
            release.update(json.loads(body))
            return self.reply(200, release)
        if self.command == "DELETE" and match[3]:
            release["assets"] = [asset for asset in release["assets"] if asset["id"] != int(match[3])]
            return self.reply(204)
        if self.command == "POST" and match[2] and not match[3]:
            boundary = self.headers["Content-Type"].split("boundary=")[1].encode()
            part = body.split(b"--" + boundary)[1]
            head, content = part.split(b"\r\n\r\n", 1)
            name = self.path.split("name=")[1]
            asset = {"id": FakeGitea.next_id, "name": name}
            content_type = re.search(rb"Content-Type: ([^\r]+)", head)[1].decode()
            FakeGitea.uploads[asset["id"]] = (content[:-2], b'name="attachment"' in head, content_type)
            FakeGitea.next_id += 1
            release["assets"].append(asset)
            return self.reply(201, asset)
        return self.reply(405, {"message": "method not allowed"})

    do_GET = do_POST = do_PATCH = do_DELETE = handle_any


@pytest.fixture
def gitea(socket_enabled):
    """A fake Gitea on a local port (the one test allowed to open a socket); yields its address."""
    FakeGitea.releases, FakeGitea.calls, FakeGitea.uploads = {}, [], {}
    server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitea)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def test_publishing_on_gitea(tmp_path, built, gitea):
    files = [ROOT / "dist" / ZIP] + [ROOT / "dist" / name for _, name in build_package.EXTRA_COPIES]
    env = {**os.environ, "GITHUB_SERVER_URL": gitea, "GITHUB_REPOSITORY": "owner/repo", "RELEASE_TOKEN": "secret"}
    notes_script(f"v{VERSION}", tmp_path)
    notes = (tmp_path / "notes.md").read_text()

    def publish(title, extra_env=None, upload=files, tag="v2026.11.29"):
        command = [sys.executable, str(ROOT / "scripts" / "publish_gitea_release.py"), tag, "abc123", title]
        command += [str(tmp_path / "notes.md")] + [str(path) for path in upload]
        return subprocess.run(command, env={**env, **(extra_env or {})}, capture_output=True, text=True)

    result = publish("V2026.11.29")
    assert result.returncode == 0, result.stderr
    release = next(iter(FakeGitea.releases.values()))
    # Created with its tag on the released commit, the title and notes, and never as a pre-release.
    assert (release["tag_name"], release["target_commitish"], release["name"]) == (
        "v2026.11.29",
        "abc123",
        "V2026.11.29",
    )
    assert release["body"] == notes and release["prerelease"] is False
    # Its files uploaded byte for byte, as Gitea's "attachment" field, the zip as application/zip.
    uploaded = {asset["name"]: FakeGitea.uploads[asset["id"]] for asset in release["assets"]}
    assert sorted(uploaded) == sorted(path.name for path in files)
    assert all(uploaded[path.name][:2] == (path.read_bytes(), True) for path in files)
    assert uploaded[ZIP][2] == "application/zip"
    assert all(auth == "token secret" for _, _, auth in FakeGitea.calls)

    # Run again for the same tag: the release is updated and its files replaced, not doubled.
    assert publish("V2026.11.29 again").returncode == 0
    assert len(FakeGitea.releases) == 1 and release["name"] == "V2026.11.29 again"
    assert sorted(asset["name"] for asset in release["assets"]) == sorted(path.name for path in files)

    # The public address unreachable from the runner: GITEA_INTERNAL_URL is used instead.
    result = publish(
        "V2026.11.29 inside", {"GITHUB_SERVER_URL": "https://gitea.example.invalid", "GITEA_INTERNAL_URL": gitea}
    )
    assert result.returncode == 0 and release["name"] == "V2026.11.29 inside"

    result = publish("V2026.11.29", {"RELEASE_TOKEN": "wrong"})
    assert result.returncode != 0 and "401" in result.stderr  # stops with Gitea's answer
    result = publish("V2026.11.29", {"RELEASE_TOKEN": ""})
    assert result.returncode != 0 and "RELEASE_TOKEN" in result.stderr
    result = publish("V2026.11.29", upload=[])
    assert result.returncode != 0 and "Nothing to upload" in result.stderr
    calls = len(FakeGitea.calls)
    result = publish("V1.9.0", tag="v1.9.0")
    assert result.returncode != 0 and "isn't a version tag" in result.stderr
    assert len(FakeGitea.calls) == calls, "a bad tag stops before touching Gitea"


# --- plan_github_releases.py: which releases GitHub still needs, after a push from Gitea's mirror ---
def test_plan_lists_missing_and_draft_releases_oldest_first():
    tags = ["v1.4.3", "v2026.11.9", "v2026.11.29", "v2026.11.29.10", "v2026.11.29.2", "v2026.11.30", "latest"]
    releases = [{"tagName": "v1.4.3", "isDraft": False}, {"tagName": "v2026.11.29", "isDraft": True}]
    planned, skipped = plan_github_releases.plan(tags, releases)
    # Numbers compared one by one (as text, 2026.11.9 would come last); the old X.Y.Z tags and others ignored.
    assert [entry["tag"] for entry in planned] == [
        "v2026.11.9",
        "v2026.11.29",
        "v2026.11.29.2",
        "v2026.11.29.10",
        "v2026.11.30",
    ]
    assert not skipped
    assert [entry["tag"] for entry in planned if entry["latest"]] == ["v2026.11.30"]


def test_plan_with_nothing_missing_does_nothing():
    assert plan_github_releases.plan(["v2026.11.29"], [{"tagName": "v2026.11.29", "isDraft": False}]) == ([], [])


def test_an_older_version_published_late_isnt_made_latest():
    planned, _ = plan_github_releases.plan(
        ["v2026.11.28", "v2026.11.29"], [{"tagName": "v2026.11.29", "isDraft": False}]
    )
    assert planned == [{"tag": "v2026.11.28", "latest": False}]


def test_plan_leaves_out_a_tag_without_the_scripts():
    planned, skipped = plan_github_releases.plan(
        ["v2026.1.1", "v2026.2.1"], [], buildable=lambda tag: tag != "v2026.1.1"
    )
    assert skipped == ["v2026.1.1"] and [entry["tag"] for entry in planned] == ["v2026.2.1"]


def test_the_plan_script_in_a_real_repository(tmp_path):
    """An old tag from before scripts/, then two releases, one published."""
    git = ["git", "-C", str(tmp_path), "-c", "user.name=Test", "-c", "user.email=test@example.invalid"]
    git += ["-c", "commit.gpgsign=false", "-c", "tag.gpgsign=false"]
    subprocess.run([*git, "init", "-q"], check=True)
    subprocess.run([*git, "commit", "-q", "--allow-empty", "-m", "old"], check=True)
    subprocess.run([*git, "tag", "v2026.1.1"], check=True)
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "release_notes.py").write_text("")
    subprocess.run([*git, "add", "."], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "scripts"], check=True)
    subprocess.run([*git, "tag", "v2026.2.1"], check=True)
    subprocess.run([*git, "tag", "v2026.2.1.2"], check=True)
    (tmp_path / "releases.json").write_text(json.dumps([{"tagName": "v2026.2.1", "isDraft": False}]))
    outputs = tmp_path / "outputs.txt"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "plan_github_releases.py"), "releases.json", str(outputs)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert outputs.read_text() == 'releases=[{"tag": "v2026.2.1.2", "latest": true}]\n'
    assert "::warning::v2026.1.1" in result.stdout  # in the run's log: the tag it can't build


# --- workflows: no telemetry, bash, Gitea without actions, and the shared scripts ------------------------------
WORKFLOWS = sorted([*ROOT.glob(".github/workflows/*.yml"), *ROOT.glob(".gitea/workflows/*.yml")])


def test_there_are_five_workflows():
    assert len(WORKFLOWS) == 5, [str(path.relative_to(ROOT)) for path in WORKFLOWS]


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: str(path.relative_to(ROOT)))
def test_no_telemetry(path):
    """Every workflow turns telemetry off for the tools its jobs run: the project allows no telemetry."""
    # the workflow-level env: block, from "env:" at the start of a line to the next line that isn't indented
    block = re.search(r"^env:\n((?:[ #].*\n|\n)*)", path.read_text(), re.M)
    env = block.group(1) if block else ""
    assert re.search(r'^  GH_TELEMETRY: "false"$', env, re.M)
    assert re.search(r'^  DO_NOT_TRACK: "1"$', env, re.M)


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda path: str(path.relative_to(ROOT)))
def test_bash_is_the_default_shell(path):
    """Gitea's runner otherwise uses sh in containers, where pipefail and [[ ]] silently break."""
    assert re.search(r"^defaults:\n  run:\n    shell: bash$", path.read_text(), re.M)


@pytest.mark.parametrize("path", sorted(ROOT.glob(".gitea/workflows/*.yml")), ids=lambda path: path.name)
def test_gitea_workflows_use_no_actions(path):
    """Actions are downloaded from GitHub: Gitea must keep testing and releasing when GitHub is down."""
    assert not re.search(r"^\s*-?\s*uses:", path.read_text(), re.M)


@pytest.mark.parametrize("path", sorted(ROOT.glob(".github/workflows/*.yml")), ids=lambda path: path.name)
def test_workflows_that_run_on_pull_requests_dont_use_checkout(path):
    """On a pull request, actions/checkout sends a report to GitHub that can't be turned off."""
    text = path.read_text()
    if re.search(r"^  pull_request:", text, re.M):
        assert "uses: actions/checkout" not in text


@pytest.mark.parametrize("path", sorted(ROOT.glob(".github/workflows/*.yml")), ids=lambda path: path.name)
def test_github_actions_are_pinned_by_commit(path):
    for action in re.findall(r"uses: (\S+)", path.read_text()):
        assert re.fullmatch(r"[\w./-]+@[0-9a-f]{40}", action), action


def test_every_script_is_executable_and_strict():
    for script in ROOT.glob("scripts/*.sh"):
        assert os.access(script, os.X_OK), f"{script.name} isn't executable"
        lines = script.read_text().splitlines()
        assert lines[0] == "#!/usr/bin/env bash", script.name
        assert "set -euo pipefail" in lines, script.name


def test_the_checks_run_the_dashboards_tests_and_install_node_where_its_missing():
    assert "node --test tests/frontend/*.test.mjs" in (ROOT / "scripts" / "check.sh").read_text()
    assert "apt-get install -y -qq --no-install-recommends nodejs" in (ROOT / "scripts" / "install.sh").read_text()
