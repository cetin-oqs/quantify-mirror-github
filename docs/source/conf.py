"""
Configuration file for the Sphinx documentation builder.

This module contains all the configuration settings for building the Quantify
documentation using Sphinx, including project information, extensions, theme settings,
and intersphinx mappings.
"""

import contextlib
import sys
from datetime import datetime
from pathlib import Path

# -- Path setup --------------------------------------------------------------

# add project root (quantify/) to sys.path so autodoc can find your modules
sys.path.insert(0, str(Path(__file__).parents[2]))

import quantify  # noqa: E402

release = quantify.__version__
version = release.split("+", 1)[0]

# -- Project information -----------------------------------------------------

project = "Quantify"
author = "Quantify Consortium"
copyright = f"{datetime.now().year}, Qblox & Orange Quantum Systems"

# -- General configuration ---------------------------------------------------

# allow both .rst and .md source files
source_suffix = {
    ".rst": "restructuredtext",
    ".md": "markdown",
}

# root toctree document
root_doc = "index"

# Sphinx extensions
extensions = [
    "myst_parser",
    "nbsphinx",
    "sphinx.ext.autodoc",
    "sphinx_autodoc_typehints",
    "sphinx.ext.viewcode",
    "sphinx.ext.napoleon",
    "sphinx.ext.intersphinx",
    "sphinx.ext.autosectionlabel",
]

# automatically link section references
autosectionlabel_prefix_document = False

# paths that contain templates
templates_path = ["_templates"]

# patterns to ignore
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

# -- Options for autodoc -----------------------------------------------------

# show members in group order (init, methods, attributes)
autodoc_member_order = "groupwise"

# show type hints in the description
autodoc_typehints = "description"

# -- Options for HTML output -------------------------------------------------

html_theme = "pydata_sphinx_theme"
html_logo = "https://quantify-os.gitlab.io/_static/img/quantify_logo.svg"
html_static_path = ["_static"]

html_theme_options = {
    "logo": {"link": "https://quantify-os.org"},
    "navbar_end": ["search-field.html", "navbar-icon-links.html"],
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
    ],
    "secondary_sidebar_items": ["page-toc", "edit-this-page"],
}

# -- Intersphinx -------------------------------------------------------------

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "numpy": ("https://numpy.org/doc/stable/", None),
    "scipy": ("https://docs.scipy.org/doc/scipy/", None),
    "pandas": ("https://pandas.pydata.org/docs/", None),
    "lmfit": ("https://lmfit.github.io/lmfit-py/", None),
    "qcodes": ("https://qcodes.github.io/QCoDeS/", None),
}

# Override URLs with alternative locations if needed
with contextlib.suppress(Exception):
    intersphinx_mapping["python"] = ("https://docs.python.org/3", None)

with contextlib.suppress(Exception):
    intersphinx_mapping["numpy"] = ("https://numpy.org/doc/stable/", None)

with contextlib.suppress(Exception):
    intersphinx_mapping["scipy"] = ("https://docs.scipy.org/doc/scipy/", None)

with contextlib.suppress(Exception):
    intersphinx_mapping["pandas"] = ("https://pandas.pydata.org/docs/", None)

with contextlib.suppress(Exception):
    intersphinx_mapping["lmfit"] = ("https://lmfit.github.io/lmfit-py/", None)

with contextlib.suppress(Exception):
    intersphinx_mapping["qcodes"] = ("https://microsoft.github.io/Qcodes/", None)


# -- myst-parser -------------------------------------------------------------

myst_enable_extensions = [
    "dollarmath",
    "deflist",
    "html_admonition",
    "html_image",
]
myst_heading_anchors = 3
