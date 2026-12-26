#!/usr/bin/env bash
# Publish the static homepage snapshot to a dedicated orphan branch
# (2026-12-26 no-card egress fix). R2 needs a payment method on file
# even on its free tier; this repo is public, so the same public
# snapshot JSON is served from raw.githubusercontent.com instead --
# no new account, card, or secret: the workflow's built-in token
# pushes with contents:write.
#
# Usage:
#   publish_snapshot_to_branch.sh prepare <snapshot-dir>
#       Seed <snapshot-dir>/snapshots/*-latest.json from the current
#       snapshots branch (if any) so the publisher's validation can
#       compare the candidate against last-good (no capture
#       regression, no >50% row collapse). No branch yet = first
#       publish, nothing seeded.
#   publish_snapshot_to_branch.sh push <snapshot-dir>
#       Validate the two *-latest.json files, then force-push them as
#       a single parentless commit on the snapshots branch. Only the
#       latest pointers are kept (the reader reads nothing else), so
#       the branch never grows. The push is the atomic commit point:
#       readers see the old pair or the new pair, never a mix, and a
#       failed publish never touches last-good.
#
# Env: SNAPSHOT_BRANCH (default snapshots), SNAPSHOT_REMOTE (origin).
set -euo pipefail

mode="${1:?usage: publish_snapshot_to_branch.sh prepare|push <snapshot-dir>}"
dir="${2:?usage: publish_snapshot_to_branch.sh prepare|push <snapshot-dir>}"
branch="${SNAPSHOT_BRANCH:-snapshots}"
remote="${SNAPSHOT_REMOTE:-origin}"
files=(snapshots/homepage-latest.json snapshots/facets-latest.json)

case "$mode" in
  prepare)
    mkdir -p "$dir/snapshots"
    if git fetch --quiet "$remote" "+refs/heads/$branch:refs/remotes/$remote/$branch" 2>/dev/null; then
      for f in "${files[@]}"; do
        if git show "refs/remotes/$remote/$branch:$f" > "$dir/$f" 2>/dev/null; then
          echo "seeded last-good $f from $branch"
        else
          rm -f "$dir/$f"
          echo "no last-good $f on $branch yet"
        fi
      done
    else
      echo "no $branch branch yet; first publish has no last-good to compare"
    fi
    ;;
  push)
    for f in "${files[@]}"; do
      test -s "$dir/$f" || { echo "missing or empty $dir/$f; not pushing" >&2; exit 1; }
      python3 -m json.tool "$dir/$f" > /dev/null || { echo "invalid JSON $dir/$f; not pushing" >&2; exit 1; }
    done
    # Build a parentless tree holding only the two latest pointers,
    # without touching the working checkout or index.
    tmp_index="$(mktemp)"
    trap 'rm -f "$tmp_index"' EXIT
    export GIT_INDEX_FILE="$tmp_index"
    git read-tree --empty
    for f in "${files[@]}"; do
      blob="$(git hash-object -w "$dir/$f")"
      git update-index --add --cacheinfo "100644,$blob,$f"
    done
    tree="$(git write-tree)"
    unset GIT_INDEX_FILE
    commit="$(
      GIT_AUTHOR_NAME="grainbids-snapshot" \
      GIT_AUTHOR_EMAIL="snapshot@grainbids.com" \
      GIT_COMMITTER_NAME="grainbids-snapshot" \
      GIT_COMMITTER_EMAIL="snapshot@grainbids.com" \
      git commit-tree "$tree" -m "Static homepage snapshot $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    )"
    git push --quiet --force "$remote" "$commit:refs/heads/$branch"
    echo "published snapshot to $branch ($commit)"
    ;;
  *)
    echo "unknown mode: $mode" >&2
    exit 2
    ;;
esac
