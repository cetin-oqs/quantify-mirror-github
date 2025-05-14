# import pytest


# def pytest_collection_modifyitems(items):
#     """Skip specific failing tests for this branch."""
#     skip_mark = pytest.mark.skip(reason="Temporarily skipped for current branch")

#     tests_to_skip = [
#         # Spectroscopy analysis tests
#         "test_raw_data_not_in_processed_dataset",
#         "test_figures_generated",
#         "test_quantities_of_interest",
#         # Measurement control tests
#         "test_meas_ctrl_plotmon_integration",
#         "test_meas_ctrl_insmon_integration",
#         # Visualization tests
#         "test_attributes_created_during_init",
#         "test_update",
#         "test_setGeometry",
#         "test_change_update_interval",
#         "test_buildTreeSnapshot",
#         "test_buildTreeSnapshot_label",
#         "test_instrument_label_update",
#         "test_basic_1d_plot",
#         "test_basic_2d_plot",
#         "test_2d_plot_from_1d_scan_with_two_uniformly_spaced_settables",
#         "test_persistence",
#         "test_set_geometry",
#         "test_changed_datadir_main_process",
#     ]

#     for item in items:
#         if item.name in tests_to_skip:
#             item.add_marker(skip_mark)
