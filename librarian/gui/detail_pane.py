"""DetailPane — shows the STATUS.md for the selected project."""

from __future__ import annotations

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from librarian.registry import ProjectConfig


class DetailPane(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        self._header = Label(
            text="[b]Select a project[/b]",
            markup=True,
            size_hint=(1, None),
            height=32,
            halign="left",
        )
        self.add_widget(self._header)

        scroll = ScrollView(size_hint=(1, 1))
        self._content = Label(
            text="",
            markup=False,
            size_hint=(1, None),
            halign="left",
            valign="top",
            font_size="12sp",
            font_name="RobotoMono-Regular",
            padding=(8, 4),
        )
        self._content.bind(texture_size=self._content.setter("size"))
        scroll.add_widget(self._content)
        self.add_widget(scroll)

    def show_project(self, proj: ProjectConfig) -> None:
        self._header.text = f"[b]{proj.name}[/b] — STATUS.md"
        status_path = proj.status_md_path
        if status_path.exists():
            text = status_path.read_text(encoding="utf-8")
        else:
            text = "_No STATUS.md yet. Run: librarian index " + proj.name + "_"
        self._content.text = text
