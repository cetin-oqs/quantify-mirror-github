import sys
from pathlib import Path
from datetime import datetime

# -- Path setup --------------------------------------------------------------
# add project root (quantify/) to sys.path so autodoc can find your modules
sys.path.insert(0, str(Path(__file__).parents[2]))

import quantify  # noqa: E402

release = quantify.__version__
version = release.split("+", 1)[0]

# -- Project information -----------------------------------------------------
project = quantify.__name__
author = ", ".join(quantify.__author__)  # if __author__ is a list/tuple
# fall back to a static string if needed
copyright = (
    quantify.__copyright__
    if hasattr(quantify, "__copyright__")
    else f"{datetime.now().year}, Qblox & Orange Quantum Systems"
)

# -- General configuration ---------------------------------------------------
source_suffix = {".rst": "restructuredtext", ".md": "markdown"}
master_doc = "index"

# Sphinx extensions
extensions = [
    "sphinx.ext.autodoc",
    "sphinx_autodoc_typehints",  # <— added
    "sphinx.ext.viewcode",
    "sphinx.ext.napoleon",
    "sphinx.ext.intersphinx",
    "sphinx.ext.autosectionlabel",
    "myst_parser",
    "nbsphinx",  # <— added
]

# automatically link section references
autosectionlabel_prefix_document = False  # only if you really need it

# templates, excludes, etc.
templates_path = ["_templates"]
exclude_patterns = ["_build"]

# -- Options for autodoc -----------------------------------------------------
autodoc_member_order = "groupwise"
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

# -- myst-parser -------------------------------------------------------------
myst_enable_extensions = [
    "dollarmath",
    "deflist",
    "html_admonition",
    "html_image",
]
myst_heading_anchors = 3
