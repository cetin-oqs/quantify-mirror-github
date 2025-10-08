"""UI tool service for handling UI updates during measurements."""
from abc import ABC, abstractmethod
import threading
import time

from bokeh.application import Application
from bokeh.server.server import Server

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

    def init(self, name: str) -> None:  
        super().init(name)
        self._plotmon_app = self._create_plotmon_app()

    def _create_plotmon_app(self) -> PlotmonApp:
        if not self._name:
            raise ValueError("UITool not initialized with a name." \
            " Use tool.init(name) first.")
        plotmon_app = PlotmonApp(
            cache=self._plotmon_cache,
            data_source_name=self._name,
        )

        application = Application(plotmon_app)
        server = Server(
            {"/": application},
            port=5006, address="localhost", show=True,
            allow_websocket_origin=["*"]
            )
        #start server in a separate thread
        def _start():
            server.start()
            server.io_loop.start()

        thread = threading.Thread(target=_start, daemon=True)
        thread.start()
        

        print(f"Plotmon server started at http://{server.address}:{server.port}")
        time.sleep(2)  # give server time to start

        return plotmon_app