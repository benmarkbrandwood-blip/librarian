"""ProjectCard — a single project row in the left panel."""

from __future__ import annotations

from typing import Callable

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label


class ProjectCard(BoxLayout):
    """Displays project name, stale count, doc count, Index and Remove buttons."""

    def __init__(
        self,
        summary: dict,
        on_select: Callable[[str], None],
        on_index: Callable[[str, Callable], None],
        on_remove: Callable[[str], None],
        **kwargs,
    ):
        super().__init__(orientation="horizontal", size_hint=(1, None),
                         height=52, padding=(4, 4), spacing=4, **kwargs)
        self._name = summary["name"]
        self._on_select = on_select
        self._on_index = on_index
        self._on_remove = on_remove

        stale = summary["stale"]
        reviewed = summary.get("reviewed_ok", 0)
        docs = summary["docs"]
        watching = "👁" if summary["watching"] else " "

        stale_color = "ff4444" if stale > 0 else "44cc44"
        stale_text = f"[color={stale_color}]{stale} stale[/color]"
        if stale == 0 and reviewed > 0:
            stale_text += f"  [color=ffaa33]⚑{reviewed}[/color]"

        last = summary["last_indexed"]
        last_str = last[:10] if last else "not indexed"

        name_btn = Button(
            text=f"[b]{self._name}[/b]  {watching}",
            markup=True,
            size_hint=(0.42, 1),
            halign="left",
            background_color=(0.15, 0.15, 0.22, 1),
            font_size="12sp",
        )
        name_btn.bind(on_release=self._pressed)
        # Bind text_size so halign actually clips/aligns within the button
        name_btn.bind(size=lambda btn, v: setattr(btn, "text_size", (v[0] - 8, v[1])))
        self.add_widget(name_btn)

        info = Label(
            text=f"{stale_text}\n[color=888888]{docs} docs  {last_str}[/color]",
            markup=True,
            size_hint=(0.34, 1),
            halign="left",
            font_size="10sp",
        )
        info.bind(size=lambda lbl, v: setattr(lbl, "text_size", v))
        self.add_widget(info)

        self._index_btn = Button(
            text="Index",
            size_hint=(0.13, 1),
            font_size="10sp",
            background_color=(0.2, 0.35, 0.55, 1),
        )
        self._index_btn.bind(on_release=self._index_pressed)
        self.add_widget(self._index_btn)

        remove_btn = Button(
            text="✕",
            size_hint=(0.11, 1),
            font_size="11sp",
            background_color=(0.45, 0.12, 0.12, 1),
        )
        remove_btn.bind(on_release=self._remove_pressed)
        self.add_widget(remove_btn)

    def _pressed(self, *_):
        self._on_select(self._name)

    def _index_pressed(self, *_):
        self._index_btn.disabled = True
        self._index_btn.text = "…"
        self._on_index(self._name, self._index_done)

    def _index_done(self):
        self._index_btn.disabled = False
        self._index_btn.text = "Index"

    def _remove_pressed(self, *_):
        self._on_remove(self._name)
