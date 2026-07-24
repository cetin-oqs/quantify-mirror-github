```{highlight} shell
```

# Contributing

Contributions are welcome and greatly appreciated! Every little bit helps, and credit will always be given.

In order to contribute to the documentation and/or code, see the
{ref}`Setting up for local development <setting-up-for-local-development>` instructions.

The [quantify](https://gitlab.com/quantify-os/quantify) repository uses the same contribution guidelines as the [quantify-core](https://gitlab.com/quantify-os/quantify-core) repository:
please follow [these contribution guidelines](https://quantify-os.org/docs/quantify-core/dev/dev/guide.html) if you wish to contribute.

You can join our public [Slack workspace through this link](https://join.slack.com/t/quantify-hq/shared_invite/zt-1nd78r4e9-rbWdna53cW4DO_YbtMhVuA)!
Here you'll find the [software-for-users](https://quantify-hq.slack.com/archives/C01ETDK6P97) and the [software-for-developers](https://quantify-hq.slack.com/archives/C02DE4ZENNQ) channels.

You are also welcome to join our public weekly developer's meeting for which the meeting link is posted in the [software-for-developers](https://quantify-hq.slack.com/archives/C02DE4ZENNQ) channel.

## GitLab issues and merge requests

- [GitLab issues](https://gitlab.com/quantify-os/quantify/-/issues)
- [GitLab merge requests](https://gitlab.com/quantify-os/quantify/-/merge_requests)
- [Gitlab issue board](https://gitlab.com/groups/quantify-os/-/boards)

## Types of contributions

You can contribute in many ways:

### Reporting bugs and defects

A defect is any mismatch between expected and actual behavior (code or
documentation). Please open an issue on the GitLab tracker and include steps to
reproduce, expected behavior, and actual behavior. Use the most suitable issue
template if one is available.

### Features

If you want to propose a new feature, please open an issue first so the scope
and design can be discussed before implementation. This helps avoid work outside
the project boundaries.

### Documentation

Quantify documentation is built with [Sphinx](https://www.sphinx-doc.org/) and
written in the MyST Markdown flavor. Docstrings use the
[NumPy docstring format](https://numpydoc.readthedocs.io/en/latest/format.html).
Please describe parameter types via [type hints](https://docs.python.org/3/library/typing.html) rather than in docstrings.

## Code style

We use tools to keep code style and typing consistent. The exact settings live
in `pyproject.toml`.

- Linting and formatting: `uv run ruff check .` and `uv run ruff format .`.
- Typing: `uv run pyright`.
- Optional helpers: `uv run pre-commit install` and
  `uv run pre-commit run --all-files`.

## Working on issues

We track work on the GitLab issue board. Maintainers use `State | <state>`
labels to show whether an issue needs refinement, design, or implementation. If
you want to work on an issue, leave a short comment and ask to be assigned so
others can coordinate.

(merge-request-guidelines)=

## Merge request guidelines

Please target merge requests to the `main` branch and keep each request focused
on a single issue. Before submitting, make sure:

1. Tests pass (`uv run pytest`).
2. Linting/formatting and typing checks pass (`uv run ruff check .`,
   `uv run ruff format .`, `uv run pyright`).
3. Documentation is updated where needed (docs, docstrings, or examples).
4. The CI pipeline is green for the merge request.

### Merge request titles

Merge requests are squashed when merged, so each one becomes **a single commit**
on `main` and its **title becomes that commit message**. That same title becomes
the entry in `CHANGELOG.md` at the next release. So the title must follow the
[Conventional Commits](https://www.conventionalcommits.org/) format:

```text
type(scope): short description
```

- `type` is one of `feat`, `fix`, `docs`, `style`, `refactor`, `perf`, `test`,
  `build`, `ci`, `chore`, `revert`.
- `scope` is optional, for example `(core)` or `(io)`.
- Add a `!` to mark a breaking change, for example `feat(api)!: ...`.

Examples: `feat(core): add a new option`, `fix(io): handle an empty file`,
`docs: fix a broken link`.

GitLab blocks the merge if the title does not match this format. To close an
issue when the request merges, add `Closes #123` to the description.

**Maintainers:** this check is a GitLab setting, not code. It lives in
**Settings → Merge requests → Merge request title**, as an RE2 pattern:

```text
^(Draft: )?(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\([^)]+\))?(!)?: .+
```

Edit that field (and its title example) to change the allowed types or format.
In the pattern, `(Draft: )?` lets draft titles pass, `(\([^)]+\))?` is the
optional scope, and `(!)?` marks a breaking change.

For how the changelog is generated from these titles, see
[`.gitlab/ci/README.md`](.gitlab/ci/README.md).
