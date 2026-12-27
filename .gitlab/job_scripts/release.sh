#!/bin/sh
# Prepare values for use in a GitLab release:
# - identify the package IDs published for this tag
# - select the relevant milestone, first by exact match, then to nearest match for patch releases
# - extract changelog content
# - write computed values to files for use in the `release` job

# Ensure these variables are set for selecting packages.
# - PKG_ROOT
# - PKG_AUTO

set -eu

API_ROOT="$CI_API_V4_URL/projects/$CI_PROJECT_ID"
AUTH_HEADER="Authorization: Bearer $PROJECT_ACCESS_TOKEN"
TAG_NO_PREFIX="${CI_COMMIT_TAG#v}"
TAG_NO_PATCH="$(printf '%s\n' "$CI_COMMIT_TAG" | sed 's/\.[0-9][0-9]*$/.0/')"

package_id() (
  name="$1"
  version="$2"
  page=1
  per_page=100
  id=

  # Filter locally: names are fuzzy and GitLab 15.7 has no version filter.
  while :; do
    packages="$(curl -fsSL --get \
      --header "$AUTH_HEADER" \
      --data-urlencode "package_type=pypi" \
      --data-urlencode "page=$page" \
      --data-urlencode "per_page=$per_page" \
      "$API_ROOT/packages")" || exit 1
    count="$(printf '%s' "$packages" | jq -er '
      if type == "array" then length else error("Expected a package list") end
    ')" || exit 1
    page_id="$(printf '%s' "$packages" | jq -er --arg name "$name" --arg version "$version" '
      def normalize: ascii_downcase | gsub("[-_.]+"; "-");
      [.[] | select((.name | normalize) == ($name | normalize) and .version == $version) | .id]
      | if length == 0 then ""
        elif length == 1 then .[0]
        else error("Multiple packages match \($name) \($version)")
        end
    ')" || exit 1

    if [ -n "$page_id" ]; then
      if [ -n "$id" ]; then
        printf 'Multiple packages match %s %s\n' "$name" "$version" >&2
        exit 1
      fi
      id="$page_id"
    fi

    [ "$count" -lt "$per_page" ] && break
    page=$((page + 1))
  done

  if [ -z "$id" ]; then
    printf 'No package found for %s %s\n' "$name" "$version" >&2
    exit 1
  fi
  printf '%s\n' "$id"
)

PKG_ROOT_ID="$(package_id "$PKG_ROOT" "$TAG_NO_PREFIX")"
PKG_AUTO_ID="$(package_id "$PKG_AUTO" "$TAG_NO_PREFIX")"

MILESTONES_JSON="$(curl -fsSL --get \
  --header "$AUTH_HEADER" \
  --data-urlencode "title=$CI_COMMIT_TAG" \
  "$API_ROOT/milestones")"
MILESTONE_TITLE="$(printf '%s' "$MILESTONES_JSON" | jq -r '.[0].title // empty')"

if [ -z "$MILESTONE_TITLE" ]; then
  MILESTONES_JSON="$(curl -fsSL --get \
    --header "$AUTH_HEADER" \
    --data-urlencode "title=$TAG_NO_PATCH" \
    "$API_ROOT/milestones")"
  MILESTONE_TITLE="$(printf '%s' "$MILESTONES_JSON" | jq -r '.[0].title // empty')"
fi

curl -fsSL https://github.com/taiki-e/parse-changelog/releases/download/v0.6.8/parse-changelog-x86_64-unknown-linux-musl.tar.gz \
  | tar -xz -C /usr/local/bin/
parse-changelog CHANGELOG.md "$TAG_NO_PREFIX" > changelog.txt

printf '%s\n' "$TAG_NO_PREFIX" > tag_no_prefix.txt
printf '%s\n' "$PKG_ROOT_ID" > pkg_root_id.txt
printf '%s\n' "$PKG_AUTO_ID" > pkg_auto_id.txt
printf '%s\n' "$MILESTONE_TITLE" > milestone_title.txt
