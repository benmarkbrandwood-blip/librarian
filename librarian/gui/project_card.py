"""ProjectCard — a single project row in the left panel."""

from __future__ import annotations

from typing import Callable

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label


class ProjectCard(BoxLayout):
    """Displays project name, stale count, and doc count as a pressable row."""

    def __init__(self, summary: dict, on_select: Callable[[str], None], **kwargs):
        super().__init__(orientation="horizontal", size_hint=(1, None),
                         height=52, padding=(4, 4), spacing=6, **kwargs)
        self._name = summary["name"]
        self._on_select = on_select

        stale = summary["stale"]
        docs = summary["docs"]
        watching = "👁" if summary["watching"] else " "

        stale_color = "ff4444" if stale > 0 else "88bb88"
        stale_text = f"[color={stale_color}]{stale} stale[/color]"

        last = summary["last_indexed"]
        last_str = last[:10] if last else "not indexed"

        btn = Button(
            text=f"[b]{self._name}[/b]  {watching}",
            markup=True,
            size_hint=(0.5, 1),
            halign="left",
            background_color=(0.15, 0.15, 0.2, 1),
        )
        btn.bind(on_release=self._pressed)
        self.add_widget(btn)

        info = Label(
            text=f"{stale_text}\n[color=aaaaaa]{docs} docs  {last_str}[/color]",
            markup=True,
            size_hint=(0.5, 1),
            halign="left",
            font_size="11sp",
        )
        self.add_widget(info)

    def _pressed(self, *_):
        self._on_select(self._name)
