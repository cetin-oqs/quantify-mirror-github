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

1. Every merge request is **squashed** on merge into one commit. That commit's
   message is the merge request title, for example
   `fix(core): handle an edge case`.
2. When a release tag `vX.Y.Z` is pushed, the `generate-changelog-mr` job
   (`changelog.yaml`) runs.
3. The job runs [git-cliff](https://git-cliff.org) with `cliff.toml` (in the
   repository root). git-cliff takes the commits added since the previous tag,
   sorts them into sections by type (🚀 Features / 🐛 Bug fixes /
   📚 Documentation / 🔧 Other), and adds a link to each commit's merge request.
4. The job adds the new section to the top of `CHANGELOG.md` and opens a merge
   request titled `chore(changelog): update for vX.Y.Z`. A person reviews and
   merges it.

Only the new section is built (`git cliff --unreleased`). Older entries in
`CHANGELOG.md` are never changed.

### The parts that are NOT in this repository

These live in GitLab under **Settings**. If the changelog automation misbehaves,
check these first.

| Setting | Where | Why it matters |
| --- | --- | --- |
| Squash commits = **Require** | Settings → Merge requests | Makes each merge request into exactly one commit, which is what git-cliff reads. If it is turned off, entries can land in the wrong section or be missed. |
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

- Merge request links (`!123`) only appear in CI, where the token is available.
- Your branch's own commits each show as a separate line. Every merge request is
  squashed into one commit on merge (see step 1), so a branch with several
  commits collapses to a single changelog line once it merges.
