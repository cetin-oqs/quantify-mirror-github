# Repository: https://gitlab.com/quantify-os/quantify
# Licensed according to the LICENSE file on the main branch
"""Useful widgets to use to show quantify-related information in the dashboard."""

import logging
from typing import Any

from bokeh.models.widgets.markups import Div

from ._experiment_containers import dashboard_displayable_fig_url

logger = logging.getLogger(__name__)

_figure_html_template: str = """
    <style>
    .bokeh-spinner {{
        display: flex;
        justify-content: center;
        align-items: center;
        height: 100px;
    }}
    .bokeh-spinner-circle {{
        border: 6px solid #f3f3f3;
        border-top: 6px solid #1976d2;
        border-radius: 50%;
        width: 40px;
        height: 40px;
        animation: bokeh-spin 1s linear infinite;
    }}
    @keyframes bokeh-spin {{
        0% {{ transform: rotate(0deg); }}
        100% {{ transform: rotate(360deg); }}
    }}
    </style>
    <div style="position:relative; margin: auto; width:{img_width}%">
        <div class="bokeh-spinner" id="spinner-{unique_id}">
            <div class="bokeh-spinner-circle"></div>
        </div>
        <img id="img-{unique_id}"
            src="{url}"
            width="{img_width}"
            style="cursor: pointer; display: none; margin:auto"
            onclick="window.open('{url}','_blank')"
            onload="this.style.display='block';
            var s=this.parentNode.querySelector('.bokeh-spinner');
            if(s) s.style.display='none';"
        >
    </div>
    """  # noqa: E501
"""HTML template for the figure with a spinner while loading."""


def create_figure_div(
    *,
    path: str | None = None,
    url: str | None = None,
    open_on_click: bool = False,
    img_width: str = "100%",
    **div_kwargs: Any,  # noqa: ANN401
) -> Div:
    """Create a Div that can be used to display a figure from a quantify analysis.

    This figure contains the following:

    - A spinner while it is being loaded;
    - The figure itself when it is loaded;

    In addition, it is possible to have it open in a new tab on clicking.

    Each figure receives an ID based on the has of the URL of the figure, to ensure
    uniqueness.

    Parameters
    ----------
    path : str | None
        The path to the figure file. This is used to generate the URL to the figure, and
        is mutually exclusive with `url`.
    url : str | None
        The URL to the figure. This is used directly, and is mutually exclusive with
        `path`.
    open_on_click : bool, optional
        Whether to open the figure in a new tab when clicking on it. Default is `False`.
    div_kwargs : dict, optional
        Additional keyword arguments to pass to the `Div` constructor. This can be used
        to set additional properties of the `Div`, such as `width` or `height`.
    """
    if path is None and url is None:
        raise ValueError("Either `path` or `url` must be provided.")
    if path is not None and url is not None:
        raise ValueError("Only one of `path` or `url` can be provided, not both.")

    if path is not None:
        url = dashboard_displayable_fig_url(path)
        logger.debug(f"Converted figure path {path} to url {url}")

    # Build the HTML
    html = _figure_html_template.format(
        unique_id=hash(url), url=url, img_width=img_width
    )

    # Remove the open on click if not desired
    if not open_on_click:
        html = html.replace("cursor: pointer; ", "")
        html = html.replace(f"onclick=\"window.open('{url}','_blank')\"", "")

    return Div(text=html, **div_kwargs)
