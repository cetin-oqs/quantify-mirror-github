import asyncio
import contextlib
from datetime import UTC, datetime
from unittest import mock

from bokeh.document import Document
from bokeh.document.events import DocumentPatchedEvent
from bokeh.models import ColumnDataSource, Div
from bokeh.server.callbacks import NextTickCallback, PeriodicCallback
import pytest

from quantify.visualization.plotmon.plotmon_app import PlotmonApp
from quantify.visualization.plotmon.services import graph_builder
from quantify.visualization.plotmon.utils.commands import CommandType, ExperimentState
from quantify.visualization.plotmon.utils.communication import PlotmonConfig
from quantify.visualization.plotmon.utils.figures import OneDFigureConfig


@pytest.fixture
def mock_config():
    return PlotmonConfig(
        graph_configs=[
            [
                OneDFigureConfig(
                    plot_name="test_plot", plot_type="1d", x_key="x", y_key="y"
                )
            ]
        ],
        data_source_name="ds",
    )


@pytest.fixture
def mock_services():
    cache = mock.Mock()
    cache.get.return_value = {}
    cache.get_all.return_value = {}
    cache.set.return_value = None
    return mock.Mock(cache=cache)


@pytest.fixture
def app(mock_config, mock_services):
    # Pass the cache from mock_services and the data_source_name from mock_config
    application = PlotmonApp(
        cache=mock_services.cache,
        data_source_name=mock_config.data_source_name,
    )
    application.config = mock_config
    return application


def _session_doc(session_id):
    """Return a Document that reports the given session ID, as Bokeh's server does."""
    doc = Document()
    context = mock.Mock(id=session_id)
    doc._session_context = lambda: context
    return doc


def _stub_setup(app):
    app.serve = mock.Mock()
    app.initialize_sources_from_cache = mock.Mock()
    app._check_for_sources = mock.Mock()


def test_setting_data_source_name_moves_store_and_updater(app):
    app.data_source_name = "other"

    assert app.store.data_source_name == "other"
    assert app._updater.store is app.store
    app.store.cache.get.return_value = None
    assert app.store.get_config() is None
    app.store.cache.get.assert_called_with("other_config")


def test_modify_document_first_session_sets_doc(app):
    _stub_setup(app)
    doc = _session_doc("s1")
    app.modify_document(doc)
    assert app._doc is doc
    assert app._session_id == "s1"
    periodic = [cb for cb in doc.session_callbacks if isinstance(cb, PeriodicCallback)]
    assert len(periodic) == 1
    app.initialize_sources_from_cache.assert_called_once_with(app._sources)
    app.serve.assert_called_once_with(doc, app._sources, None)


def test_modify_document_without_config_does_not_crash_on_next_session(app):
    app.config = None
    app.cache.get.return_value = None
    app.modify_document(_session_doc("s1"))
    doc2 = _session_doc("s2")
    app.modify_document(doc2)
    assert app._doc is doc2
    assert app._layout is None


def test_handover_drops_queued_data_the_new_session_loads_from_cache(app):
    _stub_setup(app)
    app.modify_document(_session_doc("s1"))
    app._updater.enqueue("plot", "tuid", {"x": [1]})

    app.modify_document(_session_doc("s2"))

    assert app._updater.data_queue.empty()


def test_destroyed_document_is_not_changed(app):
    doc = mock.Mock(session_context=None)
    app._doc, app._session_id, app._layout = doc, "s1", mock.Mock()
    app._safe_callback = mock.Mock()
    app._check_for_sources = mock.Mock()

    app._re_render()
    app._change_graph_config(app.config)

    app._safe_callback.assert_not_called()
    doc.add_next_tick_callback.assert_not_called()


def test_modify_document_hands_over_without_changing_old_doc_outside_its_lock(app):
    """Bokeh's server rejects changes to a session's doc outside its own callbacks."""
    _stub_setup(app)
    doc1 = _session_doc("s1")
    app.modify_document(doc1)
    app._layout = Div()  # built by the stubbed serve
    app._sources = {"test_plot": ColumnDataSource()}
    doc1.add_root(app._layout)
    locked = {"s1": False}

    def server_session(event):
        if isinstance(event, DocumentPatchedEvent) and not locked["s1"]:
            raise RuntimeError("document changed outside its lock")

    doc1.on_change(server_session)

    doc2 = _session_doc("s2")
    app.modify_document(doc2)

    assert app._doc is doc2
    assert app._session_id == "s2"
    app.serve.assert_called_with(doc2, app._sources, None)
    assert app._sources == {}
    (clear,) = doc1.session_callbacks
    locked["s1"] = True
    clear.callback()
    assert len(doc1.roots) == 1  # only the notice


def test_modify_document_after_previous_document_was_destroyed(app):
    """Bokeh destroys a session's document before it calls ``on_session_destroyed``."""
    _stub_setup(app)
    doc1 = _session_doc("s1")
    app.modify_document(doc1)
    server_session = mock.Mock()
    doc1.callbacks.on_change_dispatch_to(server_session)
    doc1.destroy(server_session)

    doc2 = _session_doc("s2")
    app.modify_document(doc2)

    assert app._doc is doc2
    app.serve.assert_called_with(doc2, app._sources, None)


def test_session_destroyed_clears_current_session(app):
    _stub_setup(app)
    doc1 = _session_doc("s1")
    app.modify_document(doc1)
    app._layout = Div()
    asyncio.run(app.on_session_destroyed(mock.Mock(id="s1")))
    assert app._doc is None
    assert app._session_id is None
    assert app._layout is None

    doc2 = _session_doc("s2")
    app.modify_document(doc2)
    assert app._doc is doc2


def test_session_destroyed_ignores_previous_session(app):
    _stub_setup(app)
    app.modify_document(_session_doc("s1"))
    doc2 = _session_doc("s2")
    app.modify_document(doc2)
    asyncio.run(app.on_session_destroyed(mock.Mock(id="s1")))
    assert app._doc is doc2
    assert app._session_id == "s2"


def test_history_select_resets_layout_and_sources(app, mock_config):
    app.cache.get.side_effect = lambda key: (
        mock_config.model_dump() if key.endswith("_config") else {}
    )
    app._doc, app._session_id = _session_doc("s1"), "s1"
    app._sources = {"a": ColumnDataSource()}
    app._layout = Div()
    app._on_history_select(mock.Mock(item="1"))
    assert app.current_index == 1
    assert app._sources == {}
    assert app._layout is None


def test_serve_updates_existing_layout(app):
    doc = _session_doc("s1")
    app._doc, app._session_id = doc, "s1"
    with mock.patch.object(graph_builder, "build_layout") as build_layout:
        app.serve(doc, {}, Div())
    build_layout.assert_called_once()


def test_repeated_serve_does_not_stack_periodic_callbacks(app):
    doc = _session_doc("s1")
    app._doc, app._session_id = doc, "s1"
    with mock.patch.object(graph_builder, "build_layout"):
        for _ in range(3):
            app.serve(doc, {}, Div())
    assert doc.session_callbacks == []


def test_reset_state_clears_sources_and_layout(app):
    app._sources = {"a": ColumnDataSource()}
    app._layout = Div()
    app._reset_state()
    assert app._sources == {}
    assert app._layout is None


def test_enqueue_data_only_queues_while_a_session_is_served(app):
    """Without a session nothing drains the queue, so it must stay empty."""
    _stub_setup(app)
    app.enqueue_data("plot", "tuid", {"x": [1]})
    assert app._updater.data_queue.empty()

    app.modify_document(_session_doc("s1"))
    app.enqueue_data("plot", "tuid", {"x": [1]})
    assert app._updater.data_queue.get_nowait() == ("plot", "tuid", {"x": [1]})

    app.enqueue_data("plot", "tuid", {"x": [2]})
    asyncio.run(app.on_session_destroyed(mock.Mock(id="s1")))
    app.enqueue_data("plot", "tuid", {"x": [3]})
    assert app._updater.data_queue.empty()


def test_start_experiment_updates_tuid_and_cache(app, mock_services):
    app._tuid_data.tuids = set()
    app._tuid_data.selected_tuid = {}
    app._re_render = mock.Mock()
    mock_services.cache.get.return_value = {}
    mock_services.cache.set.return_value = None
    app.start_experiment("tuid1", "2024-01-01_00-00-00.000")
    assert "tuid1" in app._tuid_data.tuids
    assert app._tuid_data.active_tuid == "tuid1"
    assert "tuid1_test_plot" in app._sources
    app._re_render.assert_called()
    mock_services.cache.set.assert_called()


def test_start_experiment_keeps_existing_table_source(app):
    table_source = ColumnDataSource(data={"tuid": ["old"]})
    app._sources["table_source"] = table_source
    app._re_render = mock.Mock()
    app.start_experiment("tuid1", "2024-01-01_00-00-00.000")
    assert app._sources["table_source"] is table_source


def test_end_experiment_updates_selected_and_cache(app, mock_services):
    app._tuid_data.selected_tuid = {}
    app._session_id = 1
    app._re_render = mock.Mock()
    mock_services.cache.get.return_value = {}
    mock_services.cache.set.return_value = None
    app.end_experiment("tuid2", "2024-01-02")
    assert app._tuid_data.selected_tuid[-1] == "tuid2"
    assert app._tuid_data.active_tuid == ""
    assert app._tuid_data.selected_tuid[1] == "tuid2"
    app._re_render.assert_called()
    mock_services.cache.set.assert_called()


def test_get_current_timestamp_format(app):
    ts = app.get_current_timestamp()
    assert isinstance(ts, str)
    assert "_" in ts


def test_process_event_calls_start_and_stop(app):
    app.start_experiment = mock.Mock()
    app.end_experiment = mock.Mock()
    app.get_current_timestamp = mock.Mock(return_value="ts")
    app._process_event(CommandType.START, "data")
    app.start_experiment.assert_called_with("data", "ts")
    app._process_event(CommandType.STOP, "data")
    app.end_experiment.assert_called_with("data", "ts")


def _cache_experiments(app, experiments):
    """Let the mock cache return ``experiments`` for the experiments key only."""
    app.cache.get.side_effect = lambda key: (
        experiments if key.endswith("_experiments") else {}
    )


def test_check_for_sources_creates_sources(app):
    _cache_experiments(app, {"now": ("tuid", ExperimentState.STARTED)})
    app._tuid_data.tuids = set()
    # Use a config with string keys, not mocks
    app.config = PlotmonConfig(
        graph_configs=[
            [
                OneDFigureConfig(
                    plot_name="test_plot", plot_type="1d", x_key="x", y_key="y"
                )
            ]
        ]
    )
    app._check_for_sources()
    assert "tuid" in app._tuid_data.tuids
    assert app._tuid_data.active_tuid == "tuid"
    assert "tuid_test_plot" in app._sources


def test_check_for_sources_keeps_existing_sources(app):
    _cache_experiments(app, {"now": ("tuid", ExperimentState.FINISHED)})
    existing = ColumnDataSource()
    app._sources = {"tuid_test_plot": existing}
    app._check_for_sources()
    assert app._sources["tuid_test_plot"] is existing


def test_initialize_sources_from_cache_sets_source_data(app):
    # Prepare mock sources and tuids
    tuid = "tuid1"
    plot_name = "test_plot"
    app._tuid_data.tuids = {tuid}
    sources = {f"{tuid}_{plot_name}": mock.Mock(spec=["data"])}

    # Prepare mock cache; the plot comes from the app's config
    cached_data = {"x": [1, 2, 3], "y": [4, 5, 6]}
    app.cache.get = mock.Mock(return_value=cached_data)

    # Patch data_processor methods
    with (
        mock.patch(
            "quantify.visualization.plotmon.services.data_processor.extract_data",
            return_value=cached_data,
        ) as extract_data_mock,
        mock.patch(
            "quantify.visualization.plotmon.services.data_processor.process",
            return_value=cached_data,
        ) as process_mock,
    ):
        app.initialize_sources_from_cache(sources)
        # Check that source.data was set
        assert sources[f"{tuid}_{plot_name}"].data == cached_data
        extract_data_mock.assert_called_once()
        process_mock.assert_called_once()


def test_check_for_update_empty_queue(app):
    doc = mock.Mock()
    app._updater.data_queue = mock.Mock()
    app._updater.data_queue.qsize.return_value = 0
    app._updater.data_queue.empty.return_value = True
    app._updater.data_queue.queue = []
    app._doc, app._session_id = doc, 1
    app._safe_callback = mock.Mock()
    app.check_for_update()
    app._safe_callback.assert_not_called()


def test_check_for_update_queue_overflow(app):
    doc = mock.Mock()
    app._updater.data_queue = mock.Mock()
    app._updater.data_queue.qsize.return_value = (
        app._updater.MAX_ITEMS_FOR_SCHEDULING + 1
    )
    app._updater.data_queue.empty.return_value = False
    app._updater.data_queue.queue = mock.Mock()
    app._updater.data_queue.mutex = contextlib.nullcontext()
    app._updater.data_queue.queue.clear = mock.Mock()
    app._doc, app._session_id = doc, 1
    app.initialize_sources_from_cache = mock.Mock()
    app._safe_callback = mock.Mock()
    app._updater.data_queue.get.return_value = ("plot", "tuid", {"x": [1]})
    app.check_for_update()
    app._updater.data_queue.queue.clear.assert_called()
    app._safe_callback.assert_called()


def test_check_for_update_normal_update(app):
    doc = mock.Mock()
    app._updater.data_queue = mock.Mock()
    app._updater.data_queue.qsize.return_value = 1

    # Use a side_effect that returns False once, then always True
    def empty_side_effect():
        calls = [False, True]

        def inner():
            return calls.pop(0) if calls else True

        return inner

    app._updater.data_queue.empty.side_effect = empty_side_effect()
    app._updater.data_queue.get.return_value = (
        "test_plot",
        "tuid",
        {"x": [1], "timestamp": [datetime.fromtimestamp(1, UTC)]},
    )
    app._updater.data_queue.task_done = mock.Mock()
    app._doc, app._session_id = doc, 1
    app._safe_callback = mock.Mock()
    app._updater.last_updated = {"tuid": datetime.fromtimestamp(0, UTC)}
    app.check_for_update()
    app._safe_callback.assert_called_once()
    assert app._safe_callback.call_args.args[0] is doc
    app._updater.data_queue.task_done.assert_called()


def test_check_for_update_leftover_tasks(app):
    doc = mock.Mock()
    app._updater.data_queue = mock.Mock()
    app._updater.data_queue.qsize.return_value = 2

    # Use a side_effect that returns False twice, then always True
    def empty_side_effect():
        calls = [False, False, True]

        def inner():
            return calls.pop(0) if calls else True

        return inner

    app._updater.data_queue.empty.side_effect = empty_side_effect()
    app._updater.data_queue.get.side_effect = [
        ("plot", "tuid", {"x": [1]}),
        ("plot", "tuid", {"x": [2]}),
    ]
    app._updater.data_queue.task_done = mock.Mock()
    app._doc, app._session_id = doc, 1
    app._safe_callback = mock.Mock()
    app.check_for_update()
    assert app._updater.data_queue.task_done.call_count == 2


def _run_next_tick_callbacks(doc):
    for cb in list(doc.session_callbacks):
        if isinstance(cb, NextTickCallback):
            doc.remove_next_tick_callback(cb)
            cb.callback()


def test_re_render_can_be_scheduled_again_after_it_ran(app):
    _stub_setup(app)
    doc = _session_doc("s1")
    app.modify_document(doc)
    app._layout = Div()

    app._re_render()
    _run_next_tick_callbacks(doc)
    app._re_render()

    assert app.serve.call_count == 2  # once from modify_document, once re-render
    assert any(isinstance(cb, NextTickCallback) for cb in doc.session_callbacks)


def test_re_render_is_not_scheduled_twice_while_pending(app):
    _stub_setup(app)
    doc = _session_doc("s1")
    app.modify_document(doc)
    app._layout = Div()

    app._re_render()
    app._re_render()

    pending = [cb for cb in doc.session_callbacks if isinstance(cb, NextTickCallback)]
    assert len(pending) == 1


def test_re_render_pending_on_previous_session_does_not_block_new_session(app):
    _stub_setup(app)
    doc1 = _session_doc("s1")
    app.modify_document(doc1)
    app._layout = Div()
    app._re_render()  # pending on doc1, removed by the handover

    doc2 = _session_doc("s2")
    app.modify_document(doc2)
    app._layout = Div()  # built by the stubbed serve
    app._re_render()

    assert any(isinstance(cb, NextTickCallback) for cb in doc2.session_callbacks)


def test_re_render_runs_again_when_its_tick_ran_before_scheduling_returned(app):
    """The data thread calls ``_re_render`` while the Bokeh loop runs the tick."""
    _stub_setup(app)
    doc = _session_doc("s1")
    app.modify_document(doc)
    app.serve.reset_mock()
    app._layout = Div()
    add_next_tick_callback = doc.add_next_tick_callback

    def tick_runs_first(fn):
        handle = add_next_tick_callback(fn)
        _run_next_tick_callbacks(doc)
        return handle

    with mock.patch.object(doc, "add_next_tick_callback", tick_runs_first):
        app._re_render()
    app._re_render()
    _run_next_tick_callbacks(doc)

    assert app.serve.call_count == 2


def test_re_render_tick_of_previous_session_does_nothing_after_handover(app):
    """Bokeh still runs a removed tick that already waits for its session lock."""
    _stub_setup(app)
    doc1 = _session_doc("s1")
    app.modify_document(doc1)
    app._layout = Div()
    app._re_render()
    (tick,) = [cb for cb in doc1.session_callbacks if isinstance(cb, NextTickCallback)]
    app.modify_document(_session_doc("s2"))
    app.serve.reset_mock()

    tick.callback()

    app.serve.assert_not_called()


def test_data_tick_of_previous_session_does_not_update_new_sources(app):
    _stub_setup(app)
    app._update_plots = mock.Mock()
    doc1 = _session_doc("s1")
    app.modify_document(doc1)
    app._updater.last_updated = {"tuid": datetime.fromtimestamp(0, UTC)}
    app._updater.data_queue.put(
        ("test_plot", "tuid", {"x": [1], "timestamp": [datetime.fromtimestamp(1, UTC)]})
    )
    app.check_for_update()
    (tick,) = [cb for cb in doc1.session_callbacks if isinstance(cb, NextTickCallback)]
    app.modify_document(_session_doc("s2"))

    tick.callback()

    app._update_plots.assert_not_called()
