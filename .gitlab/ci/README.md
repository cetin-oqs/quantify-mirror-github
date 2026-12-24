# CI pipeline

This folder holds the GitLab CI configuration. The top-level `.gitlab-ci.yml`
includes each file here, one per part of the pipeline (build, tests, docs,
release, changelog).

Most of it is ordinary GitLab CI. This README explains only the **changelog
automation**, because part of it lives in GitLab **project settings**, not in
this repository, and that is easy to miss.

## Changelog automation

Goal: keep `CHANGELOG.md` up to date without writing entries by hand.

### How it works

1. Every merge request is **squashed** and then merged with a merge commit. The
   merge commit holds the merge request title in its body, for example
   `fix(core): handle an edge case`.
2. When a release tag `vX.Y.Z` is pushed, the `generate-changelog-mr` job
   (`changelog.yaml`) runs after `release-pypi`.
3. The job runs [git-cliff](https://git-cliff.org) with `cliff.toml` (in the
   repository root). git-cliff takes the merge commits added since the previous
   tag and skips the squashed ones. It sorts them into sections by type
   (🚀 Features / 🐛 Bug fixes / 📚 Documentation / 🔧 Other) and adds a link to
   each merge request.
4. The job adds the new section to the top of `CHANGELOG.md` and opens a merge
   request titled `chore(changelog): update for vX.Y.Z`. A person reviews and
   merges it.

Only the new section is built (`git cliff --latest`). Older entries in
`CHANGELOG.md` are never changed.

### The parts that are NOT in this repository

These live in GitLab under **Settings**. If the changelog automation misbehaves,
check these first.

| Setting | Where | Why it matters |
| --- | --- | --- |
| Merge method = **Merge commit** | Settings → Merge requests | git-cliff reads the merge commit. Without one, the entry is missed. |
| Squash commits = **Require** | Settings → Merge requests | Keeps each branch to one commit, which git-cliff skips. If it is turned off, branch commits with a body show up as extra entries. |
| `CHANGELOG_TOKEN` | Settings → CI/CD → Variables | A masked, protected token that can read and write the project. git-cliff uses it to look up merge request links; the job uses it to push the branch and open the merge request. It must be available on `v*` tags (those tags are protected). |

### Changing the changelog

Everything about the output is in `cliff.toml`:

- Which commit type goes in which section: the `commit_parsers` list.
- The line format of each entry: the `[changelog].body` template.
- Reference: <https://git-cliff.org/docs/>.

### Trying it locally

Run the preview in the same environment where you installed git-cliff:

```
pip install git-cliff
git cliff --unreleased --tag v99.0.0   # preview the next release section
```

The local preview shows the wording and grouping, but it is not identical to
the released changelog:

- A commit on your branch shows up only if it has a body, and it has no merge
  request link. One-line commits are skipped.
- After the merge, the whole merge request is one entry: its title.
