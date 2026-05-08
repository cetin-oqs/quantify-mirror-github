"""Smoke test for Plotmon integration.

Checks that the Plotmon API used by this extension is still compatible.
"""

from typing import Any

from bokeh.document import Document
import pytest

from quantify.juice.plotmon import dashboard


def test_plotmon_api_smoke(monkeypatch: pytest.MonkeyPatch) -> None:
    """Smoke test: ensure Plotmon API used by dashboard is still compatible.

    This test will fail if a breaking change is introduced in Plotmon's API.
    """

    # Patch asyncio.create_task to avoid scheduling real coroutines
    monkeypatch.setattr("asyncio.create_task", lambda _=0: object())

    # Mock subscriber_async to avoid real async operations
    class DummySubscriber:
        def subscribe(self, _):
            pass

        async def listen(self):
            pass

    monkeypatch.setattr(
        "quantify.juice.plotmon.dashboard.subscriber_async",
        DummySubscriber,
    )

    # Mock subscriber_async to avoid real async operations

    monkeypatch.setattr(
        "quantify.juice.plotmon.dashboard.subscriber_async",
        DummySubscriber,
    )

    class DummyEnv:
        def __init__(self, loader: Any = 0, autoescape: bool = True):
            self.loader = loader
            self.autoescape = autoescape

        def get_template(self, _):
            return "template"

    monkeypatch.setattr(
        "quantify.juice.plotmon.dashboard.Environment",
        lambda loader=0, autoescape=True: DummyEnv(
            loader=loader, autoescape=autoescape
        ),
    )
    monkeypatch.setattr(
        "quantify.juice.plotmon.dashboard.FileSystemLoader",
        lambda _=True, __=0: None,
    )
    doc = Document()
    template_vars: dict[str, Any] = {}
    # This will raise if Plotmon's API has changed incompatibly
    dashboard.create_plotmon_doc(template_vars, doc, data_source_name="test_source")
