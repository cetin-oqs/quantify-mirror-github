"""
Configuration file for the Sphinx documentation builder.

This module contains all the configuration settings for building the Quantify
documentation using Sphinx, including project information, extensions, theme settings,
and intersphinx mappings.
"""

# os.environ.pop("MPLBACKEND", None)
from datetime import datetime
from importlib.metadata import PackageNotFoundError, version
import os
import re
import sys
from urllib.parse import quote
import warnings

from bokeh.resources import CDN as BOKEH_CDN
from sphinx.deprecation import RemovedInSphinx10Warning

# -- Warning filters and environment ----------------------------------------
# myst-nb triggers Sphinx deprecation warnings; filter them locally so we do not
# need CI-level suppression.
warnings.filterwarnings(
    "ignore",
    category=RemovedInSphinx10Warning,
    module=r"myst_nb(\.|$)",
)

# Avoid noisy warnings during docs build (used by notebook kernels too).
os.environ.setdefault("QUANTIFY_SUPPRESS_PY310_WARNING", "1")

# -- Path setup --------------------------------------------------------------

# add project root (quantify/) to sys.path so autodoc can find your modules
# package_path = os.path.abspath("..")
project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../"))
sys.path.insert(0, project_root)

try:
    release = version("quantify")
except PackageNotFoundError:
    release = "unknown"
version = release.split("+", 1)[0]

# -- Project information -----------------------------------------------------

project = "Quantify"
author = "Quantify Consortium"
copyright = f"{datetime.now().year} Orange Quantum Systems"

# -- General configuration ---------------------------------------------------

# allow both .rst and .md source files
source_suffix = {".rst": "restructuredtext", ".md": "restructuredtext"}

# The master toctree document.
master_doc = "index"

# Sphinx extensions
extensions = [
    # --- Core documentation + notebooks ---
    "myst_nb",  # Markdown + notebooks support
    # "nbsphinx",
    "jupyter_sphinx",  # Inline Jupyter cells
    # --- Sphinx built-ins ---
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",  # Google/Numpy docstring style
    "sphinx_autodoc_typehints",  # Inline type hints
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
    "sphinx.ext.autosectionlabel",
    "sphinx.ext.mathjax",
    # --- Enhancements and integrations ---
    "scanpydoc.elegant_typehints",  # Nicer typehints, external compat
    "sphinxcontrib.bibtex",  # Bibliography
    "sphinx_togglebutton",  # Collapsible sections
    "sphinx_design",  # Cards, grids, tabs, etc.
    "sphinx-jsonschema",  # Render JSON schemas
    "qcodes.sphinx_extensions.parse_parameter_attr",  # For QCoDeS params
    "autoapi.extension",  # Auto API docs
    # --- Mermaid diagrams ---
    "sphinxcontrib.mermaid",
]

# automatically link section references
# autosectionlabel_prefix_document = True
autosectionlabel_prefix_document = True

# paths that contain templates
templates_path = ["_templates"]

# patterns to ignore
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

# Enable numbered figures/tables for :numref: usage.
numfig = True

# -- Options for autodoc -----------------------------------------------------

# show members in group order (init, methods, attributes)
autodoc_member_order = "groupwise"

# show type hints in the description
autodoc_typehints = "description"

qualname_overrides = {
    # "<true path to module>" : "<API path>"
    "matplotlib.axes._axes.Axes": "matplotlib.axes.Axes",
    "xarray.core.dataset.Dataset": "xarray.Dataset",
    "xarray.core.dataarray.DataArray": "xarray.DataArray",
}

autodoc_default_options = {
    # Ignore any __all__ that might be added accidentally by inexperienced developers
    # This is done to avoid nasty complications with sphinx and its extensions and
    # plenty of "reference target not found" warnings.
    # See also qualname_overrides above, which has to be used for external packages.
    "ignore-module-all": True,
    "member-order": "groupwise",
}

# -- Options for HTML output -------------------------------------------------

html_theme = "pydata_sphinx_theme"
html_logo = "https://quantify-os.gitlab.io/_static/img/quantify_logo.svg"
html_static_path = ["_static"]
html_css_files = ["css/custom.css"]
html_js_files = [
    "https://cdnjs.cloudflare.com/ajax/libs/require.js/2.3.4/require.min.js",
    *BOKEH_CDN.js_files,
]
html_favicon = "images/quantify-favicon-16.png"
htmlhelp_basename = "quantifydoc"
html_context = {
    "display_gitlab": True,
    "gitlab_user": "quantify-os",
    "gitlab_repo": "quantify",
    "gitlab_version": "main/docs/",
}

binder_repo = "quantify-os/quantify"
binder_ref = "main"
binder_namespace = quote(binder_repo, safe="")
binder_ref_url = quote(binder_ref, safe="")
binder_base_url = f"https://mybinder.org/v2/gl/{binder_namespace}/{binder_ref_url}"
binder_url = f"{binder_base_url}?urlpath=lab/tree/docs/source/tutorials"

# Use block substitutions for Binder buttons to avoid MyST URL substitution limits.
binder_index_button = (
    f"```{{button-link}} {binder_url}\n:color: secondary\n\nRun in Binder\n```"
)


def binder_tutorial_button(docname: str) -> str:
    """Return a binder button directive for a specific tutorial notebook."""
    notebook_path = quote(f"{docname}.ipynb", safe="/")
    return (
        "```{button-link} "
        f"{binder_base_url}?urlpath=lab/tree/docs/source/{notebook_path}\n"
        ":color: secondary\n\n"
        "Run this tutorial in Binder\n"
        "```"
    )


tutorial_docnames = [
    "tutorials/Tutorial_1._Running_an_Experiment",
    "tutorials/Tutorial_2._Schedules_and_Pulses",
    "tutorials/Tutorial_3._Compiling_to_Hardware",
    "tutorials/Tutorial_4._Operations_and_Qubits",
    "tutorials/Tutorial_5._Acquisitions",
    "tutorials/Tutorial_6._Building_custom_analyses_-_the_data_analysis_framework",
    "tutorials/Tutorial_7._Adaptive_Measurements",
]

tutorial_binder_buttons = {
    f"binder_tutorial_{index}_button": binder_tutorial_button(docname)
    for index, docname in enumerate(tutorial_docnames, start=1)
}

advanced_concepts_docnames = [
    "user/advanced/Controlling_a_basic_experiment_using_MeasurementControl",
    "user/advanced/Advanced_capabilities_of_the_MeasurementControl",
]
advanced_concepts_binder_buttons = {
    f"binder_user_advanced_concepts_{index}_button": binder_tutorial_button(docname)
    for index, docname in enumerate(advanced_concepts_docnames, start=1)
}


html_theme_options = {
    "logo": {
        "link": "https://quantify-os.gitlab.io/quantify/",
        "image_light": "images/quantify-landscape.svg",
        "image_dark": "images/quantify-landscape-dark.svg",
    },
    "navbar_end": ["theme-switcher", "navbar-icon-links.html"],
    "icon_links": [
        {
            "name": "GitLab",
            "url": "https://gitlab.com/quantify-os/quantify",
            "icon": "fab fa-gitlab",
        },
        {
            "name": "PyPI",
            "url": "https://pypi.org/project/quantify",
            "icon": "fab fa-python",
        },
        {
            "name": "Binder",
            "url": binder_url,
            "icon": "fas fa-rocket",
        },
    ],
    "secondary_sidebar_items": ["page-toc", "edit-this-page"],
    "header_links_before_dropdown": 6,
    "navbar_align": "left",
    "navbar_center": ["version-switcher", "navbar-nav"],
    "switcher": {
        "json_url": os.environ.get(
            "DOCS_SWITCHER_JSON_URL",
            "https://quantify-os.gitlab.io/quantify/switcher.json",
        ),
        "version_match": "dev",
    },
}

# -- Intersphinx -------------------------------------------------------------

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "numpy": ("https://numpy.org/doc/stable/", None),
    "scipy": ("https://docs.scipy.org/doc/scipy/", None),
    "IPython": ("https://ipython.readthedocs.io/en/stable/", None),
}

nitpick_ignore_regex = [
    ("py:class", r"numpy\\.typing\\.NDArray"),
    ("py:class", r"numpy\\.float64"),
    ("py:class", r"numpy\\.ScalarType"),
    ("py:class", r"np\\.ndarray"),
    ("py:class", r"typing_extensions\\.Self"),
    ("py:class", r"networkx\\..*"),
    ("py:class", r"qcodes\\..*"),
    ("py:class", r"ruamel\\.yaml\\..*"),
    ("py:class", r"dataclasses_json\\..*"),
    ("py:class", r"plotly\\.graph_objects\\.Figure"),
    ("py:class", r"pydantic\\..*"),
    ("py:class", r"Ellipsis"),
    ("py:class", r"optional"),
    ("py:class", r"degrees"),
    ("py:class", r"are"),
    ("py:class", r"types\\.FrameType"),
    ("py:obj", r"BaseAnalysis"),
    ("py:obj", r"SingleQubitTimedomainAnalysis"),
    ("py:obj", r"_DecayFigMixin"),
    ("py:obj", r"QuantifyCompiler"),
    ("py:obj", r"ScheduleBase"),
    ("py:obj", r"quantify\\.__version__"),
    ("py:obj", r"qcodes\\..*"),
    ("py:mod", r"pydantic"),
    ("py:exc", r"fastjsonschema\\.JsonSchemaException"),
]

intersphinx_mapping.update(
    {
        "lmfit": ("https://lmfit.github.io/lmfit-py/", None),
        "qcodes": ("https://microsoft.github.io/Qcodes/", None),
        "xarray": ("https://docs.xarray.dev/en/stable/", None),
        "matplotlib": ("https://matplotlib.org/stable/", None),
        "dateutil": ("https://dateutil.readthedocs.io/en/stable/", None),
        "uncertainties": (
            "https://uncertainties.readthedocs.io/en/latest/",
            None,
        ),
        "IPython": ("https://ipython.readthedocs.io/en/stable/", None),
    }
)

# -- myst-parser -------------------------------------------------------------

# required to use sphinx_design in combination with myst
myst_enable_extensions = [
    "dollarmath",
    "deflist",
    "html_admonition",
    "html_image",
    "colon_fence",
    "substitution",
    "attrs_block",
    "amsmath",
    "linkify",
]
myst_heading_anchors = 3
myst_substitutions = {
    "binder_base_url": binder_base_url,
    "binder_url": binder_url,
    "binder_index_button": binder_index_button,
    **tutorial_binder_buttons,
    **advanced_concepts_binder_buttons,
}

# Keep helper function out of the Sphinx config namespace to avoid pickling errors
del binder_tutorial_button

# # -- myst-nb execution -------------------------------------------------------
nb_execution_mode = "cache"
nb_execution_raise_on_error = True
nb_execution_timeout = 120

myst_nb_execution_show_tb = True
myst_nb_execution_raise_on_error = True
# jupyter_execute_default_kernel = None
myst_nb_renderers = {
    "application/vnd.plotly.v1+json": "plotly",
}
myst_nb_plotly_js = (
    "https://cdnjs.cloudflare.com/ajax/libs/plotly.js/3.1.1/plotly.min.js"
)
IPYWIDGETS_EMBED_JS = "https://cdn.jsdelivr.net/npm/@jupyter-widgets/html-manager@0.20.0/dist/embed-amd.js"
nb_ipywidgets_js = {
    IPYWIDGETS_EMBED_JS: {
        "data-jupyter-widgets-cdn": "https://cdn.jsdelivr.net/npm/",
        "crossorigin": "anonymous",
    }
}

# -- auto-api ----------------------------------------------------------------

# required for autoapi to use the same template
autoapi_template_dir = "_templates"
# see https://sphinx-autoapi.readthedocs.io/en/latest/reference/config.html

autoapi_type = "python"
autoapi_generate_api_docs = True
autoapi_dirs = [os.path.join(project_root, "quantify")]
ignore_module_all = True
autoapi_add_toctree_entry = False
autoapi_options = [
    "members",
    "undoc-members",
    "private-members",
    "show-inheritance",
    "show-module-summary",
    "imported-members",
    "noindex",
]
suppress_warnings = [
    "app.add_directive",
    "autosectionlabel.*",
    "mystnb.unknown_mime_type",
    "mystnb.mime_priority",
    "autodoc.RemovedInSphinx80Warning",
    "ref.python",  # suppress more than one target found warnings. TODO: fix
]

# displays docstrings inside __init__
autoapi_python_class_content = "class"
autoapi_keep_files = False


# -- bibtex ------------------------------------------------------------------

bibtex_bibfiles = ["refs.bib"]
bibtex_reference_style = "author_year"

# Update version switcher based on CI environment
if (git_tag := os.environ.get("CI_COMMIT_TAG")) is not None and re.match(
    r"^v([0-9]+)\.([0-9]+)\.([0-9]+)((rc|a|b)([0-9]+))?$", git_tag
):
    html_theme_options["switcher"]["version_match"] = git_tag
elif (
    (branch := os.environ.get("CI_COMMIT_BRANCH"))
    and (default_branch := os.environ.get("CI_DEFAULT_BRANCH"))
    and branch == default_branch
):
    html_theme_options["switcher"]["version_match"] = "dev"

# Prefer an explicit override from environment if provided
if docs_ver := os.environ.get("DOCS_VERSION"):
    html_theme_options["switcher"]["version_match"] = docs_ver
