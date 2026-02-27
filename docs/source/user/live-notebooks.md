# Live notebooks in the docs

Each tutorial includes a **Run in Binder** button for executing notebooks in a full remote
environment. Binder is created and maintained by the [Jupyter team](https://jupyter.org/binder).

## What this is for

- Give newcomers a zero-install way to run tutorials from this repository.
- Provide a simple, disposable environment for learning the API and notebook flow.
- Avoid custom infrastructure for tutorial execution.

## How this repository configures Binder

- `binder/requirements.txt`: installs this repo with `-e .`.
- `binder/runtime.txt`: pins the Binder Python runtime to `python-3.11`.
- Docs Binder links open JupyterLab directly at `docs/source/tutorials`.

This setup intentionally uses standard repo2docker configuration files instead of a custom
`Dockerfile`, because repo2docker treats Dockerfile usage as an advanced path and recommends
trying configuration files first
([repo2docker](https://repo2docker.readthedocs.io/en/latest/configuration/system/),
[mybinder](https://mybinder.readthedocs.io/en/latest/tutorials/dockerfile.html)).

## How to use it

- Click **Run in Binder** to open JupyterLab with the tutorial notebooks.
- Start a kernel and run cells as in a normal notebook.
- The session is temporary; files and state are not saved after it stops.

## Notes and limits

- Startup can take a minute if Binder is cold.
- Results may differ from your local machine if you rely on hardware, files, or data not in the repo.
