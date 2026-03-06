# Installation

## Stable release

To contribute to `quantify` instead, see {ref}`Setting up for local development <setting-up-for-local-development>`.

### Quick Install

We recommend installing `quantify` in a virtual environment to avoid environment-specific problems.

::::{tab-set}

:::{tab-item} Windows

1. Install `uv`: Open a PowerShell terminal and run

   ```powershell
   powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
   ```

2. Open a new terminal, then create a virtual environment, activate it, and install `quantify`:

   ```shell
   uv venv --python 3.12
   .venv\Scripts\activate
   uv pip install quantify
   ```

:::

:::{tab-item} Linux

1. Install `uv`:

   ```shell
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Open a new terminal, then create a virtual environment, activate it, and install `quantify`:

   ```shell
   uv venv --python 3.12
   source .venv/bin/activate
   uv pip install quantify
   ```

:::

:::{tab-item} macOS

1. Install `uv`:

   ```shell
   curl -LsSf https://astral.sh/uv/install.sh | sh
   ```

2. Open a new terminal, then create a virtual environment, activate it, and install `quantify`:

   ```shell
   uv venv --python 3.12
   source .venv/bin/activate
   uv pip install quantify
   ```

:::

::::

You are good to go! Head over to the {ref}`User guide <user-guide>` to get started.

## Update to the latest version

```shell
uv pip install --upgrade quantify
```

(setting-up-for-local-development)=

## Setting up for local development

Ready to contribute? Here's how to set up Quantify for local development.

00. Fork the `quantify` repo on GitLab.

01. Clone your fork locally:

    ```shell
    git clone git@gitlab.com:your_name_here/quantify.git
    cd quantify/
    ```

02. Create and activate a virtual environment:

    ```shell
    uv venv --python 3.12
    source .venv/bin/activate  # Windows: .venv\Scripts\activate
    ```

03. Install `quantify` locally (include test tools if you plan to run the test suite):

    ```shell
    uv sync --extra dev --extra test
    ```

    ```{note}
    If you prefer legacy `pip`, use `pip install -e ".[dev,test]"`.
    ```

04. (Optional) Set up `pre-commit` to run configured checks before each commit:

    ```shell
    pre-commit install
    ```

    ```{note}
    When the code is not well formatted, `git commit` will fail and `ruff format`
    will fix the files in place. Re-stage the fixed files with `git add` and commit again.
    ```

05. Create a branch for local development:

    ```shell
    git checkout -b name-of-your-bugfix-or-feature
    ```

06. To check code quality, run linting and typing checks:

    ```shell
    uv run --active ruff check .
    uv run --active pyright
    ```

07. When you are done making changes, format and run tests:

    ```shell
    uv run --active ruff format .
    uv run --active pytest --cov
    ```

    :::{tip}
    To run only part of the test suite, pass a path to pytest:

    ```shell
    uv run --active pytest tests/measurement --cov quantify/measurement
    ```

    :::

    :::{tip}
    Speed up tests with parallel execution using `-n auto`:

    ```shell
    uv run --active pytest -n auto --cov
    ```

    :::

08. If you worked on documentation or [docstrings](https://www.python.org/dev/peps/pep-0257/), build the docs locally and ensure *no errors or warnings are raised*:

    ```shell
    cd docs
    uv run --active make html        # unix
    uv run --active ./make.bat html  # windows
    ```

    The docs will be located in `quantify/docs/_build`.

    :::{tip}
    To automatically rebuild docs on change, use `sphinx-autobuild`:

    ```shell
    uv run --active sphinx-autobuild docs docs/_build/html
    ```

    The documentation will then be hosted on `localhost:8000`.
    :::

    :::{tip}
    Building the tutorials can be time consuming. If you are not editing them, feel free to delete your local copy of `quantify/docs/tutorials` to skip their build. Recover the files with git (do not commit the deletion).
    :::

09. Commit your changes and push your branch to GitLab:

    ```shell
    git add .
    git commit -m "Your detailed description of your changes."
    git push origin name-of-your-bugfix-or-feature
    ```

10. Review the {ref}`Merge Request Guidelines <merge-request-guidelines>` and submit a merge request through the GitLab website.

11. Add a short entry in the `CHANGELOG.md` under `Unreleased`, commit and push.

## Troubleshooting

If installation fails, try installing from source and running the test suite.

0. Uninstall `quantify`:

   ```shell
   uv pip uninstall quantify
   ```

1. Install from source:

   ```shell
   git clone https://gitlab.com/quantify-os/quantify.git
   cd quantify
   uv sync --extra dev --extra test
   uv run --active pytest -v
   ```

   :::{note}
   Legacy `pip` alternative:

   ```shell
   pip install -e ".[dev,test]"
   pytest -v
   ```

   :::

2. If tests fail, open an issue on the [issue tracker](https://gitlab.com/quantify-os/quantify/-/issues).

### Downgrade to a specific version

```shell
uv pip install quantify==0.3.0
```
