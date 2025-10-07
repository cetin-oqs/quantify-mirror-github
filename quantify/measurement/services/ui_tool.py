"""UI tool service for handling UI updates during measurements."""
from abc import ABC, abstractmethod
from quantify.visualization.plotmon.utils.communication import Message
from quantify.visualization.plotmon.plotmon_server import process_message
from quantify.visualization.plotmon.caching.in_memory_cache import InMemoryCache
from quantify.visualization.plotmon.plotmon_app import PlotmonApp


class UITool(ABC):
    _name: str | None = None
    def init(self, name: str) -> None:
        self._name = name

    @abstractmethod
    def callback(self, msg: Message) -> None:
        pass

class QuantifyUI(UITool):
    def __init__(self) -> None:
        self._plotmon_cache = InMemoryCache()
        self._plotmon_app = None

    def callback(self, msg: Message) -> None:
        if not self._plotmon_app:
            self._plotmon_app = self._create_plotmon_app()
        process_message(msg, self._plotmon_app, self._plotmon_cache)

    def _create_plotmon_app(self) -> PlotmonApp:
        if not self._name:
            raise ValueError("UITool not initialized with a name." \
            " Use tool.init(name) first.")
        return PlotmonApp(
            cache=self._plotmon_cache,
            data_source_name=self._name,
        )