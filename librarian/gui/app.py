"""Librarian dashboard — Kivy application entry point."""

from __future__ import annotations

import json
import threading
from pathlib import Path

# Suppress Kivy startup banner
import os
os.environ.setdefault("KIVY_NO_ENV_CONFIG", "1")
os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")

from kivy.app import App
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from librarian.gui.data import activity_feed, project_summary
from librarian.gui.project_card import ProjectCard
from librarian.gui.detail_pane import DetailPane
from librarian.registry import Registry
from librarian.client import OllamaClient


_POLL_INTERVAL = 30  # seconds

_TIMER_FILE = Path.home() / ".config" / "systemd" / "user" / "librarian-watch.timer"
_SETTINGS_FILE = Path.home() / ".config" / "librarian" / "settings.json"


def _read_settings() -> dict:
    try:
        return json.loads(_SETTINGS_FILE.read_text())
    except Exception:
        return {}


def _write_settings(data: dict) -> None:
    _SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    try:
        existing = json.loads(_SETTINGS_FILE.read_text()) if _SETTINGS_FILE.exists() else {}
    except Exception:
        existing = {}
    existing.update(data)
    _SETTINGS_FILE.write_text(json.dumps(existing, indent=2))


def _timer_state() -> str:
    """Return current schedule as a human label, or 'Off'."""
    import subprocess
    r = subprocess.run(
        ["systemctl", "--user", "is-active", "librarian-watch.timer"],
        capture_output=True, text=True,
    )
    if r.stdout.strip() != "active":
        return "Off"
    if not _TIMER_FILE.exists():
        return "On"
    content = _TIMER_FILE.read_text()
    if "OnUnitActiveSec=15min" in content:
        return "15 min"
    if "OnUnitActiveSec=60min" in content:
        return "60 min"
    if "OnCalendar" in content:
        return "Nightly"
    return "On"


def _apply_schedule(choice: str) -> None:
    """Install or remove the watch timer based on the user's choice."""
    import shutil
    import subprocess
    librarian = shutil.which("librarian") or "librarian"
    if choice == "Off":
        subprocess.run([librarian, "uninstall-watch"], capture_output=True)
    elif choice == "15 min":
        subprocess.run([librarian, "install-watch", "--interval", "15"], capture_output=True)
    elif choice == "60 min":
        subprocess.run([librarian, "install-watch", "--interval", "60"], capture_output=True)
    else:  # Nightly
        subprocess.run([librarian, "install-watch"], capture_output=True)


class DashboardLayout(BoxLayout):
    def __init__(self, registry: Registry, ollama_client: OllamaClient,
                 on_remove=None, **kwargs):
        super().__init__(orientation="vertical", **kwargs)
        self.registry = registry
        self._ollama = ollama_client
        self._on_remove_project = on_remove or (lambda name: None)

        # Apply saved workers setting at startup
        workers_on = _read_settings().get("use_free_workers", False)
        if workers_on:
            os.environ["USE_FREE_WORKERS"] = "1"
        else:
            os.environ.pop("USE_FREE_WORKERS", None)

        # Header bar
        header = BoxLayout(orientation="horizontal", size_hint=(1, None), height=36,
                           padding=(8, 4), spacing=6)
        title_lbl = Label(
            text="[b]Librarian[/b]",
            markup=True,
            size_hint=(0.26, 1),
            halign="left",
        )
        title_lbl.bind(size=lambda lbl, v: setattr(lbl, "text_size", v))
        header.add_widget(title_lbl)

        self._schedule_btn = Button(
            text=f"⏱ {_timer_state()}",
            size_hint=(0.22, 0.85),
            font_size="12sp",
            background_color=(0.2, 0.3, 0.5, 1),
        )
        self._schedule_btn.bind(on_press=self._show_schedule_dialog)
        header.add_widget(self._schedule_btn)

        self._workers_btn = Button(
            text="⚡ Workers On" if workers_on else "⚡ Workers Off",
            size_hint=(0.22, 0.85),
            font_size="12sp",
            background_color=(0.15, 0.4, 0.2, 1) if workers_on else (0.25, 0.2, 0.2, 1),
        )
        self._workers_btn.bind(on_press=self._toggle_workers)
        header.add_widget(self._workers_btn)

        self._ollama_label = Label(
            text="",
            markup=True,
            size_hint=(0.30, 1),
            halign="right",
        )
        self._ollama_label.bind(size=lambda lbl, v: setattr(lbl, "text_size", v))
        header.add_widget(self._ollama_label)
        self.add_widget(header)

        # Main body
        body = BoxLayout(orientation="horizontal", size_hint=(1, 1))

        # Left panel — project cards + drop hint
        left = BoxLayout(orientation="vertical", size_hint=(0.35, 1), padding=8, spacing=6)
        projects_lbl = Label(
            text="[b]Projects[/b]",
            markup=True,
            size_hint=(1, None),
            height=28,
            halign="left",
        )
        projects_lbl.bind(size=lambda lbl, v: setattr(lbl, "text_size", v))
        left.add_widget(projects_lbl)

        self._card_scroll = ScrollView(size_hint=(1, 1))
        self._card_box = BoxLayout(orientation="vertical", spacing=4,
                                   size_hint_y=None, padding=(0, 0, 0, 8))
        self._card_box.bind(minimum_height=self._card_box.setter("height"))
        self._card_scroll.add_widget(self._card_box)
        left.add_widget(self._card_scroll)

        left.add_widget(Label(
            text="[color=666666]Drop a folder here to add a project[/color]",
            markup=True,
            size_hint=(1, None),
            height=24,
            halign="center",
            font_size="11sp",
        ))
        body.add_widget(left)

        # Right panel — detail + activity feed
        right = BoxLayout(orientation="vertical", size_hint=(0.65, 1))
        self._detail = DetailPane(size_hint=(1, 0.65))
        right.add_widget(self._detail)

        activity_lbl = Label(
            text="[b]Recent activity[/b]",
            markup=True,
            size_hint=(1, None),
            height=28,
            halign="left",
        )
        activity_lbl.bind(size=lambda lbl, v: setattr(lbl, "text_size", v))
        right.add_widget(activity_lbl)

        self._feed_scroll = ScrollView(size_hint=(1, 0.35))
        self._feed_box = BoxLayout(orientation="vertical", spacing=2,
                                   size_hint_y=None, padding=(8, 4))
        self._feed_box.bind(minimum_height=self._feed_box.setter("height"))
        self._feed_scroll.add_widget(self._feed_box)
        right.add_widget(self._feed_scroll)

        body.add_widget(right)
        self.add_widget(body)

        self._selected_project = None
        self.refresh()

    def _show_schedule_dialog(self, *_) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        content.add_widget(Label(
            text="[b]Auto-index schedule[/b]",
            markup=True,
            size_hint=(1, None),
            height=28,
        ))
        content.add_widget(Label(
            text="Idle runs cost nothing — unchanged files\nhit the cache with no Ollama calls.",
            size_hint=(1, None),
            height=40,
            font_size="11sp",
            halign="center",
            color=(0.7, 0.7, 0.7, 1),
        ))
        popup = Popup(title="", content=content, size_hint=(None, None), size=(300, 280),
                      separator_height=0)
        for choice in ("15 min", "60 min", "Nightly", "Off"):
            btn = Button(text=choice, size_hint=(1, None), height=40)
            def _on_choice(_, c=choice, p=popup):
                threading.Thread(target=_apply_schedule, args=(c,), daemon=True).start()
                p.dismiss()
                Clock.schedule_once(lambda _dt: self._update_schedule_btn(), 1.5)
            btn.bind(on_press=_on_choice)
            content.add_widget(btn)
        popup.open()

    def _update_schedule_btn(self) -> None:
        self._schedule_btn.text = f"⏱ {_timer_state()}"

    def _toggle_workers(self, *_) -> None:
        enabled = not bool(os.environ.get("USE_FREE_WORKERS"))
        if enabled:
            os.environ["USE_FREE_WORKERS"] = "1"
        else:
            os.environ.pop("USE_FREE_WORKERS", None)
        _write_settings({"use_free_workers": enabled})
        self._workers_btn.text = "⚡ Workers On" if enabled else "⚡ Workers Off"
        self._workers_btn.background_color = (0.15, 0.4, 0.2, 1) if enabled else (0.25, 0.2, 0.2, 1)

    def refresh(self, *_):
        self._refresh_ollama_status()
        self._refresh_cards()
        self._refresh_feed()

    def _refresh_ollama_status(self):
        ok = self._ollama.is_available()
        if ok:
            self._ollama_label.text = "[color=44cc44]● Ollama OK[/color]"
        else:
            self._ollama_label.text = "[color=ff4444]● Ollama unavailable[/color]"

    def _refresh_cards(self):
        self._card_box.clear_widgets()
        for proj in self.registry.projects:
            summary = project_summary(proj)
            card = ProjectCard(
                summary=summary,
                on_select=self._on_project_select,
                on_index=self._on_project_index,
                on_remove=self._on_remove_project,
            )
            self._card_box.add_widget(card)
        if not self.registry.projects:
            self._card_box.add_widget(Label(
                text="No projects yet.\nDrop a folder to get started.",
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

    def _on_project_index(self, proj_name: str, done_cb: callable) -> None:
        """Run build_index in a background thread; call done_cb on the main thread when finished."""
        proj = next((p for p in self.registry.projects if p.name == proj_name), None)
        if proj is None:
            done_cb()
            return

        def _run():
            try:
                from librarian.indexer import build_index
                build_index(proj, self._ollama)
            finally:
                Clock.schedule_once(lambda dt: self._index_finished(done_cb))

        threading.Thread(target=_run, daemon=True).start()

    def _index_finished(self, done_cb: callable) -> None:
        done_cb()
        self.refresh()


class LibrarianApp(App):
    def __init__(self, registry: Registry, projects_toml: Path,
                 ollama_client: OllamaClient, **kwargs):
        super().__init__(**kwargs)
        self._registry = registry
        self._projects_toml = projects_toml
        self._ollama_client = ollama_client

    def build(self):
        self.title = "Librarian Dashboard"
        self._layout = DashboardLayout(
            registry=self._registry,
            ollama_client=self._ollama_client,
            on_remove=self._show_remove_dialog,
        )
        Clock.schedule_interval(self._layout.refresh, _POLL_INTERVAL)
        Window.bind(on_dropfile=self._on_drop)
        return self._layout

    # ------------------------------------------------------------------
    # Drag-and-drop
    # ------------------------------------------------------------------

    def _on_drop(self, _window, raw_path):
        path_str = raw_path.decode("utf-8", errors="replace") if isinstance(raw_path, bytes) else raw_path
        folder = Path(path_str)
        if folder.is_dir():
            self._show_add_dialog(folder)

    def _show_add_dialog(self, folder: Path) -> None:
        from librarian.scaffolding import scaffold_plan

        plan = scaffold_plan(folder)

        content = BoxLayout(orientation="vertical", padding=12, spacing=8)

        content.add_widget(Label(
            text=f"[b]Add project[/b]\n{folder}",
            markup=True,
            size_hint=(1, None),
            height=48,
            halign="left",
            font_size="12sp",
        ))

        # Editable project name
        name_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=36, spacing=6)
        name_row.add_widget(Label(text="Name:", size_hint=(0.2, 1)))
        name_input = TextInput(
            text=folder.name,
            multiline=False,
            size_hint=(0.8, 1),
        )
        name_row.add_widget(name_input)
        content.add_widget(name_row)

        # Plan summary
        plan_lines = []
        for dest, _ in plan["to_create"]:
            plan_lines.append(f"  + {dest.relative_to(folder)}")
        for dest, reason in plan["to_skip"]:
            plan_lines.append(f"  skip {dest.relative_to(folder)}  ({reason})")
        plan_text = "\n".join(plan_lines) if plan_lines else "  (nothing to create)"

        content.add_widget(Label(
            text=plan_text,
            size_hint=(1, None),
            height=max(60, len(plan_lines) * 22 + 8),
            halign="left",
            font_size="11sp",
            font_name="RobotoMono-Regular",
        ))

        self._status_label = Label(
            text="",
            size_hint=(1, None),
            height=24,
            halign="left",
            font_size="11sp",
            markup=True,
        )
        content.add_widget(self._status_label)

        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=40, spacing=8)
        popup = Popup(
            title="Add Project",
            content=content,
            size_hint=(0.65, None),
            height=320 + max(60, len(plan_lines) * 22),
        )

        def on_add(_):
            name = name_input.text.strip()
            if not name:
                self._status_label.text = "[color=ff4444]Name cannot be empty.[/color]"
                return
            try:
                self._do_add_project(folder, name)
                popup.dismiss()
            except ValueError as e:
                self._status_label.text = f"[color=ff4444]{e}[/color]"

        add_btn = Button(text="Add Project", background_color=(0.2, 0.6, 0.3, 1))
        add_btn.bind(on_release=on_add)
        cancel_btn = Button(text="Cancel")
        cancel_btn.bind(on_release=lambda _: popup.dismiss())

        btn_row.add_widget(add_btn)
        btn_row.add_widget(cancel_btn)
        content.add_widget(btn_row)

        popup.open()

    def _do_add_project(self, folder: Path, name: str) -> None:
        from librarian.scaffolding import apply_scaffold
        from librarian.registry import register_project, load_registry

        apply_scaffold(folder, name)
        register_project(self._projects_toml, name, folder)

        self._registry = load_registry(self._projects_toml)
        self._layout.registry = self._registry
        self._layout.refresh()

    # ------------------------------------------------------------------
    # Remove project
    # ------------------------------------------------------------------

    def _show_remove_dialog(self, proj_name: str) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=10)
        content.add_widget(Label(
            text=(
                f"Remove [b]{proj_name}[/b] from Librarian?\n\n"
                "This only removes it from the registry.\n"
                "No files will be deleted."
            ),
            markup=True,
            size_hint=(1, 1),
            halign="center",
            valign="middle",
        ))

        popup = Popup(
            title="Remove Project",
            content=content,
            size_hint=(0.5, None),
            height=220,
        )

        btn_row = BoxLayout(orientation="horizontal", size_hint=(1, None), height=40, spacing=8)

        def on_confirm(_):
            popup.dismiss()
            self._do_remove_project(proj_name)

        remove_btn = Button(text="Remove", background_color=(0.6, 0.15, 0.15, 1))
        remove_btn.bind(on_release=on_confirm)
        cancel_btn = Button(text="Cancel")
        cancel_btn.bind(on_release=lambda _: popup.dismiss())

        btn_row.add_widget(remove_btn)
        btn_row.add_widget(cancel_btn)
        content.add_widget(btn_row)

        popup.open()

    def _do_remove_project(self, proj_name: str) -> None:
        from librarian.registry import unregister_project, load_registry

        unregister_project(self._projects_toml, proj_name)

        self._registry = load_registry(self._projects_toml)
        self._layout.registry = self._registry
        self._layout.refresh()


def run_dashboard(registry: Registry, projects_toml: Path,
                  ollama_client: OllamaClient) -> None:
    LibrarianApp(
        registry=registry,
        projects_toml=projects_toml,
        ollama_client=ollama_client,
    ).run()
