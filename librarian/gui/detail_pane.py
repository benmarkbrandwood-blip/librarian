"""DetailPane — structured project detail view."""

from __future__ import annotations

from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from librarian.registry import ProjectConfig
from librarian.staleness import is_active_flag, load_flagged_docs


_STATUS_COLORS = {
    "⚠⚠ Likely stale": "ff4444",
    "⚠ Review":        "ffaa33",
    "reviewed_ok":     "ffaa33",
}
_SECTION_BG = (0.12, 0.12, 0.16, 1)


class DetailPane(BoxLayout):
    def __init__(self, **kwargs):
        super().__init__(orientation="vertical", padding=(8, 4), spacing=6, **kwargs)
        self._header = Label(
            text="[b]Select a project[/b]  [color=666666]← click a project name[/color]",
            markup=True,
            size_hint=(1, None),
            height=28,
            halign="left",
        )
        self._header.bind(size=lambda lbl, v: setattr(lbl, "text_size", v))
        self.add_widget(self._header)

        # Stale-docs section (fixed height, rebuilt on each project selection)
        self._stale_box = BoxLayout(
            orientation="vertical",
            size_hint=(1, None),
            spacing=2,
        )
        self._stale_box.bind(minimum_height=self._stale_box.setter("height"))
        self.add_widget(self._stale_box)

        # Scrollable lower section: open tasks + recent commits from STATUS.md
        scroll = ScrollView(size_hint=(1, 1))
        self._status_text = Label(
            text="",
            markup=False,
            size_hint=(1, None),
            halign="left",
            valign="top",
            font_size="11sp",
            font_name="RobotoMono-Regular",
            padding=(4, 4),
        )
        self._status_text.bind(texture_size=self._status_text.setter("size"))
        scroll.add_widget(self._status_text)
        self.add_widget(scroll)

    def show_project(self, proj: ProjectConfig) -> None:
        all_flagged = load_flagged_docs(proj)
        active = {k: v for k, v in all_flagged.items() if is_active_flag(v)}
        reviewed = {k: v for k, v in all_flagged.items() if v.get("status") == "reviewed_ok"}

        stale_count = len(active)
        self._header.text = (
            f"[b]{proj.name}[/b]  —  "
            + (f"[color=ff4444]{stale_count} stale[/color]" if stale_count
               else "[color=44cc44]no stale docs[/color]")
        )

        self._stale_box.clear_widgets()
        if active:
            self._stale_box.add_widget(Label(
                text="[b]Stale docs[/b]",
                markup=True,
                size_hint=(1, None),
                height=22,
                halign="left",
                font_size="11sp",
            ))
            for doc_name, data in active.items():
                self._stale_box.add_widget(self._make_stale_row(doc_name, data))

        if reviewed:
            self._stale_box.add_widget(Label(
                text="[color=ffaa33][b]⚑ Reviewed OK[/b][/color]",
                markup=True,
                size_hint=(1, None),
                height=22,
                halign="left",
                font_size="11sp",
            ))
            for doc_name, data in reviewed.items():
                self._stale_box.add_widget(self._make_reviewed_row(doc_name, data))

        # Strip the flagged-docs table from STATUS.md — we render that above.
        # Keep open tasks and recent commits.
        status_path = proj.status_md_path
        if status_path.exists():
            text = _strip_flagged_section(status_path.read_text(encoding="utf-8"))
        else:
            text = f"No STATUS.md yet — run: librarian index {proj.name}"
        self._status_text.text = text

    def _make_stale_row(self, doc_name: str, data: dict) -> BoxLayout:
        status = data.get("status", "⚠ Review")
        reason = (data.get("reason") or "").strip()
        section = (data.get("affected_section") or "").strip()
        color = _STATUS_COLORS.get(status, "ffaa33")

        row = BoxLayout(
            orientation="vertical",
            size_hint=(1, None),
            padding=(6, 2),
            spacing=1,
        )

        name_text = f"[color={color}]{status}[/color]  [b]{doc_name}[/b]"
        if section and section not in ("unknown", "—"):
            name_text += f"  [color=888888]({section})[/color]"

        name_lbl = Label(
            text=name_text,
            markup=True,
            size_hint=(1, None),
            height=22,
            halign="left",
            font_size="12sp",
        )
        row.add_widget(name_lbl)

        if reason:
            reason_lbl = Label(
                text=f"[color=aaaaaa]{reason[:120]}[/color]",
                markup=True,
                size_hint=(1, None),
                height=18,
                halign="left",
                font_size="10sp",
            )
            row.add_widget(reason_lbl)

        row.height = 24 + (20 if reason else 0)
        return row

    def _make_reviewed_row(self, doc_name: str, data: dict) -> BoxLayout:
        section = (data.get("affected_section") or "").strip()

        row = BoxLayout(orientation="vertical", size_hint=(1, None), padding=(6, 2), spacing=1)

        name_text = f"[color=ffaa33]⚑[/color]  [b]{doc_name}[/b]"
        if section and section not in ("unknown", "—"):
            name_text += f"  [color=888888]({section})[/color]"

        name_lbl = Label(
            text=name_text, markup=True,
            size_hint=(1, None), height=22,
            halign="left", font_size="12sp",
        )
        name_lbl.bind(size=lambda lbl, v: setattr(lbl, "text_size", v))
        row.add_widget(name_lbl)
        row.height = 24
        return row


def _strip_flagged_section(text: str) -> str:
    """Remove the '## Flagged docs' table — rendered separately above."""
    lines = text.splitlines()
    out, skip = [], False
    for line in lines:
        if line.startswith("## Flagged docs"):
            skip = True
            continue
        if skip and line.startswith("## "):
            skip = False
        if not skip:
            out.append(line)
    return "\n".join(out).strip()
