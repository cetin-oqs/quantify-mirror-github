"""
selector_builder module: Provides a builder for
Bokeh dropdown selectors for Plotmon applications.
"""

from collections.abc import Callable

from bokeh.events import MenuItemClick
from bokeh.models import ColumnDataSource, Dropdown, FlexBox

from quantify.visualization.plotmon.utils.tuid_data import TuidData


def get_prev_selector_from_layout(current_layout: FlexBox | None) -> Dropdown | None:
    """
    Extract the previous selector from the current layout if it exists.
    Parameters.
    ----------
    current_layout : Column | None
        The current Bokeh layout of the application.
    Returns.
    -------
    Dropdown | None
        The previous Dropdown selector if found, else None.
    """
    if (
        current_layout
        and len(current_layout.children) > 0
        and isinstance(current_layout.children[0], FlexBox)
        and len(current_layout.children[0].children) > 1
        and isinstance(current_layout.children[0].children[3], Dropdown)
    ):
        return current_layout.children[0].children[3]
    return None


def build_selector(
    tuids: TuidData,
    sources: dict[str, ColumnDataSource],
    on_select_callback: Callable = lambda menu_item: print(
        f"Selection changed: {menu_item.item}"
    ),
    titles: dict[int, str] = {},
    selector: Dropdown | None = None,
) -> Dropdown:
    """
    Build or update the dropdown selector.
    Parameters.
    ----------
    tuids : TuidData
        TUID related data for the application.
    """
    selector_source = sources.get("experiment_titles_source")
    if selector_source is None:
        selector_source = ColumnDataSource(data={"experiment_titles": []})
        sources["experiment_titles_source"] = selector_source

    disabled = tuids.active_tuid != ""
    if selector:
        selector.disabled = disabled
        selector.update(
            menu=list(map(lambda item: (item[1], str(item[0])), titles.items()))
        )
        return selector

    selector = Dropdown(
        menu=list(map(lambda item: (item[1], str(item[0])), titles.items())),
        disabled=disabled,
        label="History",
        button_type="primary",
        width=300,
        height=50,
    )

    selector.on_event(MenuItemClick, on_select_callback)
    return selector
