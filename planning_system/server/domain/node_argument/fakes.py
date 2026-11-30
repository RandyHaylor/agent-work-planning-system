"""Test support: the hand-added links in memory."""
from __future__ import annotations

from .ports import ArgumentLinkStoragePort


class InMemoryArgumentLinkStore(ArgumentLinkStoragePort):
    def __init__(self):
        self._links = []

    def add(self, link):
        if link not in self._links:
            self._links.append(link)

    def remove(self, link):
        if link not in self._links:
            return False
        self._links.remove(link)
        return True

    def for_project(self, project_id):
        return [link for link in self._links if link.project_id == project_id]
