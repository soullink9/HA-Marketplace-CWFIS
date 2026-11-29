#!/usr/bin/env bash
# Publishes one GitHub release with the GitHub CLI (gh), for .github/workflows/release.yml:
#
#   scripts/publish_github_release.sh <tag> <title> <notes file> <latest: true|false> <file>...
#
# Gitea's releases go through scripts/publish_gitea_release.py instead: Gitea's runners have no gh, and its API
# differs. Needs GH_TOKEN (a token that may write releases) in the environment.
#
# It never creates a tag (--verify-tag): tags come from Gitea through the push mirror, which deletes any tag
# Gitea doesn't have, so one made here wouldn't last.
set -euo pipefail

tag="$1" title="$2" notes="$3" latest="$4"
shift 4
if (($# == 0)); then
  echo "Nothing to upload: name the release's files after the latest flag" >&2
  exit 1
fi
# The same strict check as release_notes.py, before the tag reaches gh.
python3 - "$tag" <<'PY'
import sys
sys.path.insert(0, "scripts")
from release_notes import VERSION_TAG
sys.exit(0 if VERSION_TAG.fullmatch(sys.argv[1]) else f"{sys.argv[1][:80]!r} isn't a version tag")
PY

# A draft on this tag is what GitHub leaves when a tag goes missing from Gitea for a while: replace it.
if [[ "$(gh release view "$tag" --json isDraft --jq .isDraft 2>/dev/null || true)" == "true" ]]; then
  gh release delete "$tag" --yes
fi
# "Latest" only for the newest version, so publishing an older version after a newer one doesn't make it the one
# .../releases/latest/download/ hands out.
gh release create "$tag" "$@" --verify-tag --title "$title" --notes-file "$notes" --latest="$latest"
