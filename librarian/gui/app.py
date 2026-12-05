"""Librarian dashboard — Kivy application entry point."""

from __future__ import annotations

from pathlib import Path

# Suppress Kivy startup banner
import os
os.environ.setdefault("KIVY_NO_ENV_CONFIG", "1")
os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")

from kivy.app import App
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from librarian.gui.data import activity_feed, project_summary
from librarian.gui.project_card import ProjectCard
from librarian.gui.detail_pane import DetailPane
from librarian.registry import Registry


_POLL_INTERVAL = 30  # seconds


class DashboardLayout(BoxLayout):
    def __init__(self, registry: Registry, **kwargs):
        super().__init__(orientation="horizontal", **kwargs)
        self.registry = registry

        # Left panel — project cards
        left = BoxLayout(orientation="vertical", size_hint=(0.35, 1), padding=8, spacing=6)
        left.add_widget(Label(
            text="[b]Projects[/b]",
            markup=True,
            size_hint=(1, None),
            height=32,
            halign="left",
        ))

        self._card_scroll = ScrollView(size_hint=(1, 1))
        self._card_box = BoxLayout(orientation="vertical", spacing=4,
                                   size_hint_y=None, padding=(0, 0, 0, 8))
        self._card_box.bind(minimum_height=self._card_box.setter("height"))
        self._card_scroll.add_widget(self._card_box)
        left.add_widget(self._card_scroll)
        self.add_widget(left)

        # Right panel — detail + activity feed
        right = BoxLayout(orientation="vertical", size_hint=(0.65, 1))
        self._detail = DetailPane(size_hint=(1, 0.65))
        right.add_widget(self._detail)

        right.add_widget(Label(
            text="[b]Recent activity[/b]",
            markup=True,
            size_hint=(1, None),
            height=28,
            halign="left",
        ))

        self._feed_scroll = ScrollView(size_hint=(1, 0.35))
        self._feed_box = BoxLayout(orientation="vertical", spacing=2,
                                   size_hint_y=None, padding=(8, 4))
        self._feed_box.bind(minimum_height=self._feed_box.setter("height"))
        self._feed_scroll.add_widget(self._feed_box)
        right.add_widget(self._feed_scroll)

        self.add_widget(right)

        self._selected_project = None
        self.refresh()

    def refresh(self, *_):
        self._refresh_cards()
        self._refresh_feed()

    def _refresh_cards(self):
        self._card_box.clear_widgets()
        for proj in self.registry.projects:
            summary = project_summary(proj)
            card = ProjectCard(summary=summary, on_select=self._on_project_select)
            self._card_box.add_widget(card)
        if not self.registry.projects:
            self._card_box.add_widget(Label(
                text="No projects registered.\nRun: librarian add-project <path>",
                size_hint=(1, None),
                height=60,
                halign="center",
            ))

    def _refresh_feed(self):
        self._feed_box.clear_widgets()
        entries = activity_feed(self.registry, limit=20)
        if not entries:
            self._feed_box.add_widget(Label(
                text="No activity recorded yet.",
                size_hint=(1, None),
                height=28,
            ))
            return
        for entry in entries:
            ts = entry.get("timestamp", "")[:16].replace("T", " ")
            proj_name = entry.get("project", "")
            commit = entry.get("commit", "")[:7]
            stale = entry.get("stale_docs", {})
            stale_str = f"  ⚠ {', '.join(stale)}" if stale else ""
            text = f"[color=888888]{ts}[/color]  {proj_name}  [{commit}]{stale_str}"
            self._feed_box.add_widget(Label(
                text=text,
                markup=True,
                size_hint=(1, None),
                height=24,
                halign="left",
                font_size="12sp",
            ))

    def _on_project_select(self, proj_name: str):
        self._selected_project = proj_name
        for proj in self.registry.projects:
            if proj.name == proj_name:
                self._detail.show_project(proj)
                break


class LibrarianApp(App):
    def __init__(self, registry: Registry, **kwargs):
        super().__init__(**kwargs)
        self._registry = registry

    def build(self):
        self.title = "Librarian Dashboard"
        self._layout = DashboardLayout(registry=self._registry)
        Clock.schedule_interval(self._layout.refresh, _POLL_INTERVAL)
        return self._layout


def run_dashboard(registry: Registry) -> None:
    LibrarianApp(registry=registry).run()
