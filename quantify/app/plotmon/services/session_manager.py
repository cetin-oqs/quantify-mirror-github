"""
SessionManager module for managing Bokeh documents and their associated data sources per session.
Ensures thread-safe, isolated data for each Bokeh session in Plotmon applications.
"""

import copy
import logging
from typing import Tuple
from bokeh.document import Document
from bokeh.models import ColumnDataSource
from bokeh.core.types import ID


class SessionManager:
    """Manages documents and their sources per session."""

    def __init__(self):
        self._docs: dict[int | ID, Document] = {}
        self._sources: dict[int | ID, dict[str, ColumnDataSource]] = {}
        self._base_sources = {}

    def get_doc_and_sources(
        self, doc: Document
    ) -> Tuple[Document, dict[str, ColumnDataSource]]:
        """Retrieve or create a unique set of data sources for the given document.
        This ensures that each document has its own copy of the data sources to prevent
        cross-document interference.

        Parameters
        ----------
        doc : Document
            The Bokeh document for which to retrieve or create data sources.
            Returns
            -------
            tuple[Document, dict[str, ColumnDataSource]]
                The document and its associated data sources.
        """
        session_id = doc.session_context.id if doc.session_context else id(doc)
        if session_id not in self._sources:
            self._sources[session_id] = {
                name: ColumnDataSource(data=copy.deepcopy(source.data))
                for name, source in self._base_sources.items()
            }
            self._docs[session_id] = doc
        return self._docs[session_id], self._sources[session_id]

    def all_sessions(self):
        """Get all managed sessions."""
        return self._docs.items()

    def get_sources(self, identifier: int | ID) -> dict[str, ColumnDataSource]:
        """Get sources for a specific session identifier."""
        return self._sources[identifier]

    def delete_session(self, session_id: None|int|ID) -> None:
        """Delete the document and sources associated with the given session ID."""
        if session_id is None:
            logging.warning("Session ID is None, cannot delete session.")
            return

        if session_id in self._docs:
            del self._docs[session_id]
        if session_id in self._sources:
            del self._sources[session_id]
    
    def add_base_source(self, name: str, source: ColumnDataSource) -> None:
        """Add a base source to be copied for new sessions."""
        self._base_sources[name] = source
