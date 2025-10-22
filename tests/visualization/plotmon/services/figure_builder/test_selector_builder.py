"""
Unit tests for selector_builder.py
"""

import pytest
from bokeh.models import Column, ColumnDataSource, Dropdown

from quantify.visualization.plotmon.services.figure_builder import selector_builder
from quantify.visualization.plotmon.utils.tuid_data import TuidData


@pytest.fixture
def tuid_data():
    return TuidData(tuids=set(), active_tuid="", selected_tuid={-1: ""})


def test_get_prev_selector_from_layout_none():
    assert selector_builder.get_prev_selector_from_layout(None) is None


def test_get_prev_selector_from_layout_no_selector():
    layout = Column(children=[])
    assert selector_builder.get_prev_selector_from_layout(layout) is None


def test_get_prev_selector_from_layout_with_selector():
    dropdown = Dropdown()
    # Use valid Bokeh UI elements instead of None
    dummy1 = Column()
    dummy2 = Column()
    inner_col = Column(children=[dummy1, dummy2, dropdown])
    layout = Column(children=[inner_col])
    assert selector_builder.get_prev_selector_from_layout(layout) is dropdown


def test_build_selector_creates_new_selector(tuid_data):
    sources = {
        "experiment_titles_source": ColumnDataSource(
            data={"experiment_titles": ["exp1", "exp2"]}
        )
    }
    selector = selector_builder.build_selector(tuid_data, sources)
    assert isinstance(selector, Dropdown)
    assert selector.menu == ["exp1", "exp2"]
    assert selector.disabled is False
