# SPDX-License-Identifier: Apache-2.0
import asyncio
import calendar
from rich.text import Text
from datetime import date, timedelta
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.theme import Theme
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import (Button, Checkbox, DataTable, Footer, Input, Label,
                             ListItem, ListView, LoadingIndicator, Select, Static)
from .data import DemoSource, LiveSource, ROOT, friendly_error, period, school_start
from .cache import CachedSource
from .vault import CredentialVault
from .settings import LoginSettings
from .diary import WeekDiary, monday
from .people import ContactTable, person_details

VIEWS = ["Diary", "Grades", "Homework", "Schedule", "My Class", "Teachers", "Reports", "Login"]


class DiaryApp(App):
    TITLE = "NIT Diary"
    CSS_PATH = "app.tcss"
    BINDINGS = [Binding("slash", "search", "Search"), Binding("r", "refresh", "Refresh"),
                Binding("e", "export", "Export"), Binding("q", "quit", "Quit"),
                Binding("enter", "details", "Details", show=True),
                Binding("1", "view_diary", "Diary"), Binding("2", "view_grades", "Grades"),
                Binding("3", "view_homework", "Homework"), Binding("tab", "focus_next", "Next focus"),
                Binding("escape", "close_search", "Back", show=False)]

    def __init__(self, login=False, auto_connect=False):
        super().__init__()
        self.source = CachedSource(DemoSource())
        self.days = []
        self.selected_day = date.today()
        self._loaded_days_period = None
        self._login_started = None
        self._login_stage = ""
        self.people_by_view = {}
        self._diary_period = None
        self._report_period = None
        self.view = "Diary"
        self.initial_login = login or auto_connect
        self.auto_connect = auto_connect
        self.live_requested = login or auto_connect
        self.busy = False
        self.vault = CredentialVault(ROOT)
        self.login_settings = LoginSettings(ROOT)
        self.cells = {}
        self.person_rows = {}
        self.person_profiles = {}
        self._selected_person = None
        self._saved_email = None
        self.register_theme(Theme(
            name="nit-night", primary="#d4a17d", secondary="#d4a17d",
            accent="#d4a17d", foreground="#e4e2dd", background="#171819",
            surface="#1d1f20", panel="#252729", warning="#d8bd86",
            error="#d68e89", success="#98b8a3", dark=True,
        ))
        self.theme = "nit-night"

    def compose(self) -> ComposeResult:
        yield Static("", id="heading", markup=False)
        with Horizontal(id="shell"):
            with Vertical(id="sidebar"):
                yield Static("Workspace", id="nav-title")
                yield ListView(*(ListItem(Label(name)) for name in VIEWS), id="nav")
                yield Static("Tab  next pane\n↑ ↓  navigate\n↵    select", id="nav-help")
            with Vertical(id="main"):
                with Horizontal(id="section-bar"):
                    yield Static("Grade journal", id="section-title")
                    yield Button("‹", id="previous-month")
                    yield Button("›", id="next-month")
                with Horizontal(id="period"):
                    yield Input((date.today() - timedelta(days=6)).isoformat(), placeholder="Start YYYY-MM-DD", id="start")
                    yield Input(date.today().isoformat(), placeholder="End YYYY-MM-DD", id="end")
                    yield Button("Apply", id="apply", variant="primary")
                    yield Button("Today", id="today")
                yield LoadingIndicator(id="loading")
                yield WeekDiary(self.selected_day)
                yield ContactTable(id="table", cursor_type="cell", fixed_columns=1)
                with VerticalScroll(id="detail-pane"):
                    yield Static("Select a lesson with the arrow keys. Enter opens its details.", id="details", markup=False)
                with VerticalScroll(id="reports"):
                    yield Label("Grade report · inclusive period")
                    yield Select([(s.title(), s) for s in ("detailed", "summary", "combo")], value="combo", allow_blank=False, id="report-type")
                    yield Select([(s.title(), s) for s in ("simple", "styled")], value="styled", allow_blank=False, id="report-style")
                    yield Button("Create Excel report", id="create-report", variant="primary")
                    yield Static("Reports are saved in reports/. Demo exports contain synthetic data.", markup=False)
                    yield Static("", id="report-path", markup=False)
                with VerticalScroll(id="login"):
                    yield Static("Sign in to open your diary. Remembered credentials are encrypted with a key in the OS secure vault. Remembering also enables automatic sign-in on restart.", id="login-note", markup=False)
                    with Horizontal(id="login-progress"):
                        yield LoadingIndicator(id="login-spinner")
                        yield Static("", id="login-stage", markup=False)
                    yield Input(placeholder="Email", id="email")
                    yield Input(placeholder="Password", password=True, id="password")
                    yield Checkbox("Remember encrypted credentials and sign in on restart", value=True, id="remember")
                    with Horizontal(classes="action-row"):
                        yield Button("Sign in", id="sign-in", variant="primary")
                        yield Button("Use demo", id="demo")
                    with Horizontal(classes="action-row"):
                        yield Button("Load saved credentials", id="load-credentials")
                        yield Button("Forget saved credentials", id="forget")
        with Horizontal(id="status-row"):
            yield Static("Ready · Demo makes no API requests", id="status", markup=False)
            yield Static("Last updated: —", id="last-updated", markup=False)
        yield Static(Text.assemble(("› ", "bold #d4a17d"), ("/ Search", "#b5b5af"),
                                  ("   ·   ctrl+p Commands", "#8d908c")), id="command-hint")
        yield Input(placeholder="Search subjects, homework or people · Esc to close", id="search")
        yield Footer()

    def on_mount(self):
        self.query_one("#start", Input).border_title = "From"
        self.query_one("#end", Input).border_title = "To"
        self.query_one("#week-date", Input).border_title = "Date"
        self.query_one("#email", Input).border_title = "Email"
        self.query_one("#password", Input).border_title = "Password"
        self.query_one("#detail-pane").border_title = "Selected lesson"
        self.query_one("#reports").border_title = "Export settings"
        self.query_one("#login").border_title = "Account"
        self.update_heading()
        self.query_one("#loading").display = False
        self.query_one("#search").display = False
        self.query_one("#login-progress").display = False
        self.set_interval(0.25, self.update_login_progress)
        self.show_view("Login" if self.initial_login else "Diary")
        if self.initial_login:
            self.restore_login()
        else:
            self.load_data()

    def on_resize(self, event):
        self.set_class(event.size.height < 30, "compact")
        self.set_class(event.size.width < 100, "narrow")

    def update_heading(self):
        mode = "connected · NIT" if not self.source.demo else (
            "not connected · sign in" if self.live_requested else "demo · synthetic data")
        self.query_one("#heading", Static).update(Text.assemble(
            ("NIT", "bold #e4e2dd"), ("  /  school diary", "#b5b5af"),
            ("\n" + ROOT.name + "  ·  " + mode, "#8d908c")))

    def status(self, message):
        self.query_one("#status", Static).update(message)
        updated = self.source.last_updated
        label = updated.strftime("%d %b %H:%M:%S") if updated else "—"
        self.query_one("#last-updated", Static).update(f"Last updated: {label}")

    def dates(self):
        if self.view in ("My Class", "Teachers"):
            return None, None
        if self.view == "Diary":
            start = monday(self.selected_day)
            return start, start + timedelta(days=5)
        return period(self.query_one("#start", Input).value, self.query_one("#end", Input).value)

    def show_view(self, name):
        previous = self.view
        self.view = name
        self.set_class(name in ("My Class", "Teachers"), "people-view")
        self.query_one("#detail-pane").border_title = "Person details" if name in ("My Class", "Teachers") else "Selected lesson"
        for item, label in zip(self.query_one("#nav", ListView).children, VIEWS):
            item.set_class(label == name, "active")
            item.query_one(Label).update(("› " if label == name else "  ") + label)
        self.query_one("#command-hint").display = True
        for selector in ("#table", "#detail-pane"):
            self.query_one(selector).display = name not in ("Diary", "Reports", "Login")
        self.query_one("#period").display = name not in ("Diary", "Login", "My Class", "Teachers")
        self.query_one("#diary").display = name == "Diary"
        self.query_one("#search").display = False
        self.query_one("#section-title", Static).update({"Diary": "School diary", "Grades": "Grade journal"}.get(name, name))
        for selector, direction in (("#previous-month", "Previous"), ("#next-month", "Next")):
            self.query_one(selector).display = name not in ("Login", "Reports", "Teachers", "My Class")
            self.query_one(selector).tooltip = direction + (" week" if name == "Diary" else " month")
        self.query_one("#reports").display = name == "Reports"
        self.query_one("#login").display = name == "Login"
        if previous == "Reports" and name != "Reports":
            self._report_period = (self.query_one("#start", Input).value, self.query_one("#end", Input).value)
            if self._diary_period:
                for selector, value in zip(("#start", "#end"), self._diary_period):
                    self.query_one(selector, Input).value = value
        if name == "Reports" and previous != "Reports":
            self._diary_period = (self.query_one("#start", Input).value, self.query_one("#end", Input).value)
            values = self._report_period or (school_start().isoformat(), date.today().isoformat())
            for selector, value in zip(("#start", "#end"), values):
                self.query_one(selector, Input).value = value
        if name not in ("Reports", "Login"):
            self.render_table()
            self.load_data()
        self.call_after_refresh(self.focus_view)

    def focus_view(self):
        selector = "#diary" if self.view == "Diary" else "#login" if self.view == "Login" and self.busy else "#email" if self.view == "Login" else "#report-type" if self.view == "Reports" else "#table"
        self.query_one(selector).focus()

    def on_list_view_selected(self, event):
        self.show_view(VIEWS[event.list_view.index])

    def set_busy(self, busy):
        self.busy = busy
        self.query_one("#loading").display = busy and self.view != "Login"
        for button in self.query(Button):
            button.disabled = busy

    @work(group="data")
    async def load_data(self, refresh=False):
        if self.busy:
            return
        if self.live_requested and self.source.demo:
            self.status("Sign in from Login to load your real diary.")
            return
        try:
            start, end = self.dates()
        except ValueError as error:
            self.status(str(error))
            return
        requested_view = self.view
        if requested_view in ("Login", "Reports"):
            return
        self.set_busy(True)
        self.status("Loading… You can still navigate or quit.")
        try:
            if requested_view in ("My Class", "Teachers"):
                if refresh:
                    self.person_profiles.clear()
                self.people_by_view[requested_view] = await self.source.people(
                    requested_view == "Teachers", refresh=refresh)
            else:
                self.days = await self.source.days(start, end, refresh)
                self._loaded_days_period = (start, end)
            if self.view == "Diary":
                await self.render_diary().wait()
            else:
                self.render_table()
            if self.view not in ("Login", "Reports", "My Class", "Teachers"):
                title = "Grade journal" if self.view == "Grades" else self.view
                shown_period = f"{start:%B %Y}" if (start.year, start.month) == (end.year, end.month) else f"{start:%d %b} – {end:%d %b %Y}"
                self.query_one("#section-title", Static).update(f"{title}   ·   {shown_period}")
            self.status("Ready · Synthetic demo" if self.source.demo else "Ready · NIT connected")
            self.update_heading()
        except Exception as error:
            self.status(friendly_error(error))
        finally:
            self.set_busy(False)
            # A view opened while a request was in flight gets its own cached data.
            if self.view not in ("Login", "Reports"):
                try:
                    period_changed = self.dates() != (start, end)
                except ValueError:
                    period_changed = False
                if self.view != requested_view or period_changed:
                    self.load_data()

    def render_table(self):
        table = self.query_one("#table", DataTable)
        table.clear(columns=True)
        self.cells = {}
        self.person_rows = {}
        table.cursor_type = "row" if self.view in ("My Class", "Teachers") else "cell"
        query = self.query_one("#search", Input).value.casefold()
        if self.view == "Diary":
            self.render_diary()
            return
        if self.view in ("Reports", "Login"):
            return
        if self.view in ("My Class", "Teachers"):
            table.add_columns("Name", "Subjects" if self.view == "Teachers" else "Class")
            for person in self.people_by_view.get(self.view, []):
                values = (person.full_name, ", ".join(person.subjects) if self.view == "Teachers" else person.class_name or "—")
                searchable = " ".join(values) + " " + str(getattr(person, "email", "") or "") + " " + str(getattr(person, "phone", "") or "")
                if query in searchable.casefold():
                    key = table.add_row(*values)
                    self.person_rows[key] = person
            if table.row_count:
                self.update_details(table.cursor_row, 0)
            else:
                self._selected_person = None
                self.query_one("#details", Static).update("No people match this search." if query else "No contacts available.")
            return
        if self.view in ("Homework", "Schedule"):
            table.add_columns("Subject", "Date", "Lesson", "Homework" if self.view == "Homework" else "Topic")
            for day in self.days:
                for lesson in day.lessons:
                    if self.view == "Homework" and not lesson.has_homework:
                        continue
                    text = lesson.homework if self.view == "Homework" else lesson.content
                    if query not in f"{lesson.subject} {text}".casefold():
                        continue
                    row = table.add_row(lesson.subject, str(day.date), str(lesson.number), text or "—")
                    for col in range(4):
                        self.cells[(row, col)] = (day.date, [lesson])
        else:
            dates = sorted({day.date for day in self.days})
            subjects = sorted({lesson.subject for day in self.days for lesson in day.lessons if query in lesson.subject.casefold()})
            table.add_column("Subject", width=21)
            for day in dates:
                table.add_column(day.strftime("%d %b"), key=str(day), width=8)
            table.add_column("Avg.", width=7)
            for subject in subjects:
                values = [subject]
                entries = []
                for day in dates:
                    lessons = [lesson for item in self.days if item.date == day for lesson in item.lessons if lesson.subject == subject]
                    points = [str(m.point) for lesson in lessons for m in lesson.marks if m.point not in (None, "")]
                    cell = Text()
                    for i, point in enumerate(points):
                        if i:
                            cell.append(", ", style="#748391")
                        try:
                            numeric = float(point)
                            color = "#98b8a3" if numeric >= 10 else "#d8bd86" if numeric >= 7 else "#d68e89"
                        except ValueError:
                            color = "#b5c6d6"
                        cell.append(point, style=color)
                    if not points:
                        cell.append("·" if lessons else "", style="#586574")
                    values.append(cell)
                    entries.append((day, lessons))
                numeric_marks = []
                for _, lessons in entries:
                    for lesson in lessons:
                        for mark in lesson.marks:
                            try:
                                numeric_marks.append(float(mark.point))
                            except (ValueError, TypeError):
                                pass
                values.append(Text(f"{sum(numeric_marks) / len(numeric_marks):.1f}" if numeric_marks else "—", style="bold #cfcac0"))
                row = table.add_row(*values)
                for column, entry in enumerate(entries, 1):
                    self.cells[(row, column)] = entry
            if self.view == "Grades":
                self.status("Grades · Unweighted marks; not official semester grades")
        if table.row_count == 0:
            self.query_one("#details", Static).update("No records for this period or search. Try another period.")

    @work(group="diary-render", exclusive=True)
    async def render_diary(self):
        diary = self.query_one("#diary", WeekDiary)
        diary.selected = self.selected_day
        covered = self._loaded_days_period and self._loaded_days_period[0] <= self.selected_day <= self._loaded_days_period[1]
        await diary.show_day(self.days, self.query_one("#search", Input).value,
                             loading=self.busy and not covered, last_updated=self.source.last_updated)
        focused = self.focused
        if self.view == "Diary" and (focused is None or (focused.id == "search" and not focused.display)):
            diary.focus()

    def select_day(self, selected):
        previous_week = monday(self.selected_day)
        self.selected_day = selected
        self.render_diary()
        if monday(selected) != previous_week:
            self.load_data()
        self.query_one("#section-title", Static).update(
            f"Diary   ·   {monday(selected):%d %b} – {monday(selected) + timedelta(days=5):%d %b %Y}")

    def on_week_diary_day_chosen(self, event):
        self.select_day(event.day)

    def on_input_submitted(self, event):
        if event.input.id == "week-date":
            self.open_diary_date()
        elif event.input.id == "email":
            self.query_one("#password", Input).focus()
        elif event.input.id == "password":
            self.login_action("sign-in")

    def open_diary_date(self):
        try:
            selected = date.fromisoformat(self.query_one("#week-date", Input).value)
        except ValueError:
            self.status("Enter a valid date in YYYY-MM-DD format.")
            return
        self.select_day(selected)

    def on_data_table_row_highlighted(self, event):
        self.update_details(event.cursor_row, 0)

    def on_data_table_row_selected(self, event):
        if self.view in ("My Class", "Teachers"):
            self.update_details(event.cursor_row, 0)
            person = self.person_rows.get(event.row_key)
            if person is not None:
                self.load_person_details(person)

    @work(group="person-details", exclusive=True)
    async def load_person_details(self, person):
        person_id = getattr(person, "id", None)
        if not person_id:
            return
        source = self.source
        view = self.view
        self.query_one("#details", Static).update(person_details(person, self.person_profiles.get(person_id), loading=True))
        try:
            profile = await source.profile(person_id)
            if source is not self.source:
                return
            self.person_profiles[person_id] = profile
            if self.view == view and self._selected_person == person_id:
                self.query_one("#details", Static).update(person_details(person, profile))
                self.status("Contact details loaded")
        except Exception:
            if source is self.source and self.view == view and self._selected_person == person_id:
                self.query_one("#details", Static).update(person_details(person, unavailable=True))

    def on_data_table_cell_highlighted(self, event):
        self.update_details(event.coordinate.row, event.coordinate.column)

    def update_details(self, row, column):
        table = self.query_one("#table", DataTable)
        if not table.row_count or not table.columns:
            return
        key = table.ordered_rows[row].key if row < table.row_count else None
        if self.view in ("My Class", "Teachers"):
            person = self.person_rows.get(key)
            if person is not None:
                person_id = getattr(person, "id", None)
                self._selected_person = person_id
                self.query_one("#details", Static).update(person_details(person, self.person_profiles.get(person_id)))
            return
        entry = self.cells.get((key, column))
        if not entry:
            self.query_one("#details", Static).update("Select a dated lesson cell to see details.")
            return
        day, lessons = entry
        details = Text()
        for i, lesson in enumerate(lessons):
            if i:
                details.append("\n")
            details.append(lesson.subject, style="bold #e4e2dd")
            details.append(f"  ·  {day:%d %b}  ·  lesson {lesson.number}\n", style="#8d908c")
            marks = ", ".join(str(m.point) if m.point else f"Attendance ({m.absence})" for m in lesson.marks)
            for label, value in (("Marks", marks or "—"), ("Topic", lesson.content or "—"),
                                 ("Homework", lesson.homework or "—")):
                details.append(f"{label}: ", style="#8d908c")
                details.append(value + "\n", style="#bfc1bb")
            homework_updated = getattr(lesson, "homework_updated_at", None)
            if homework_updated is not None:
                details.append("Homework added: ", style="#8d908c")
                details.append(f"{homework_updated:%d %b %H:%M:%S}\n", style="#bfc1bb")
            if lesson.attachments:
                details.append("Attachments: ", style="#8d908c")
                details.append(", ".join(a.name for a in lesson.attachments) + "\n")
        self.query_one("#details", Static).update(details if lessons else f"{day} · No lesson recorded")

    def on_input_changed(self, event):
        if event.input.id == "search":
            self.render_table()

    def action_search(self):
        if self.view not in ("Login", "Reports"):
            self.query_one("#command-hint").display = False
            self.query_one("#search").display = True
            self.query_one("#search").focus()

    def action_close_search(self):
        search = self.query_one("#search", Input)
        search.value = ""
        search.display = False
        self.query_one("#command-hint").display = True
        self.query_one("#diary" if self.view == "Diary" else "#table" if self.view not in ("Login", "Reports") else "#nav").focus()

    def action_details(self):
        table = self.query_one("#table", DataTable)
        self.update_details(table.cursor_row, table.cursor_column)

    def action_view_diary(self):
        self.show_view("Diary")

    def action_view_grades(self):
        self.show_view("Grades")

    def action_view_homework(self):
        self.show_view("Homework")

    def action_refresh(self):
        if not self.busy:
            self.load_data(refresh=True)

    def action_export(self):
        self.show_view("Reports")

    def on_button_pressed(self, event):
        action = event.button.id
        if action in ("week-go", "week-today"):
            if action == "week-today":
                self.select_day(date.today())
            else:
                self.open_diary_date()
        elif action in ("previous-month", "next-month"):
            if self.view == "Diary":
                self.select_day(self.selected_day + timedelta(days=7 if action == "next-month" else -7))
                return
            try:
                start, _ = self.dates()
                month_index = start.year * 12 + start.month - 1 + (1 if action == "next-month" else -1)
                year, month = divmod(month_index, 12)
                month += 1
                self.query_one("#start", Input).value = date(year, month, 1).isoformat()
                self.query_one("#end", Input).value = date(year, month, calendar.monthrange(year, month)[1]).isoformat()
                self.load_data()
            except ValueError as error:
                self.status(str(error))
        elif action == "apply":
            if self.view == "Reports":
                try:
                    self.dates()
                    self.status("Report period updated")
                except ValueError as error:
                    self.status(str(error))
            else:
                self.load_data()
        elif action == "today":
            for name in ("start", "end"):
                self.query_one(f"#{name}", Input).value = date.today().isoformat()
            if self.view != "Reports":
                self.load_data()
        elif action == "create-report":
            self.export_report()
        elif action in ("sign-in", "load-credentials", "forget", "demo"):
            self.login_action(action)

    @work(group="export", exclusive=True)
    async def export_report(self):
        if self.busy:
            return
        if self.live_requested and self.source.demo:
            self.status("Sign in from Login before exporting your diary.")
            return
        try:
            start, end = self.dates()
        except ValueError as error:
            self.status(str(error))
            return
        self.set_busy(True)
        self.status("Creating report…")
        try:
            kind = self.query_one("#report-type", Select).value
            style = self.query_one("#report-style", Select).value
            prefix = "demo" if self.source.demo else "nit"
            path = ROOT / "reports" / f"{prefix}_{kind}_{start}_{end}_{date.today()}.xlsx"
            result = await self.source.export(start, end, path, kind, style)
            self.query_one("#report-path", Static).update(f"Saved: {result}")
            self.status(f"Report saved: {result}")
        except Exception as error:
            self.status(friendly_error(error))
        finally:
            self.set_busy(False)

    @work(group="startup")
    async def restore_login(self):
        self.set_busy(True)
        self.begin_login_progress("Unlocking encrypted saved login")
        self.status("Checking saved login…")
        connect = False
        try:
            saved = await asyncio.to_thread(self.vault.load)
            if saved:
                self._saved_email = saved["email"]
                self.query_one("#email", Input).value = saved["email"]
                self.query_one("#password", Input).value = saved["password"]
                connect = self.auto_connect and await asyncio.to_thread(self.login_settings.reconnect_enabled)
                self.status("Restoring your NIT session…" if connect else "Saved credentials loaded. Press Sign in.")
            else:
                self.status("Enter your NIT credentials to open your real diary.")
        except Exception:
            self.status("Saved login could not be unlocked. Unlock the OS vault or enter your credentials.")
        finally:
            self.end_login_progress()
            self.set_busy(False)
        if connect:
            self.login_action("sign-in")
        else:
            self.focus_view()

    @work(group="login", exclusive=True)
    async def login_action(self, action):
        if self.busy:
            return
        self.set_busy(True)
        try:
            if action == "load-credentials":
                saved = await asyncio.to_thread(self.vault.load)
                if saved:
                    self._saved_email = saved["email"]
                    self.query_one("#email", Input).value = saved["email"]
                    self.query_one("#password", Input).value = saved["password"]
                    self.status("Credentials loaded. Press Sign in to connect.")
                else:
                    self.status("No saved credentials.")
            elif action == "forget":
                await asyncio.to_thread(self.login_settings.set_reconnect, False)
                await asyncio.to_thread(self.vault.forget)
                self.query_one("#password", Input).value = ""
                self.status("Saved credentials removed; automatic sign-in disabled. NIT session remains in .nit-auth.json.")
            elif action == "demo":
                await asyncio.to_thread(self.login_settings.set_reconnect, False)
                self.live_requested = False
                await self.source.close()
                self.source = CachedSource(DemoSource())
                self.days = []
                self._loaded_days_period = None
                self.people_by_view.clear()
                self.person_profiles.clear()
                self._selected_person = None
                self.update_heading()
                self.set_busy(False)
                self.show_view("Diary")
                self.status("Demo enabled · Synthetic data")
            else:
                email = self.query_one("#email", Input).value.strip()
                password = self.query_one("#password", Input).value
                if not email or not password:
                    self.status("Enter your email and password, or load saved credentials.")
                    return
                self.show_view("Login")
                self.begin_login_progress("Connecting to NIT in headless mode")
                self.status("Signing in headlessly… This may take up to two minutes.")
                source = await LiveSource.connect(email, password, force=email != self._saved_email)
                self._login_stage = "Session ready · preparing your diary"
                await self.source.close()
                self.source = CachedSource(source)
                self.status("Signed in · Loading fresh data…")
                self.days = []
                self._loaded_days_period = None
                self.people_by_view.clear()
                self.person_profiles.clear()
                self._selected_person = None
                note = ""
                self._login_stage = "Saving encrypted login"
                await asyncio.to_thread(self.login_settings.set_reconnect, False)
                if self.query_one("#remember", Checkbox).value:
                    try:
                        await asyncio.to_thread(self.vault.save, email, password)
                        await asyncio.to_thread(self.login_settings.set_reconnect, True)
                    except Exception:
                        note = " Sign-in succeeded, but login could not be remembered. Check OS vault access."
                else:
                    await asyncio.to_thread(self.login_settings.set_reconnect, False)
                    await asyncio.to_thread(self.vault.forget)
                self.query_one("#password", Input).value = ""
                self.update_heading()
                self.live_requested = True
                self.set_busy(False)
                self.show_view("Diary")
                if note:
                    self.notify(note.strip(), severity="warning", timeout=12)
        except Exception as error:
            message = "Secure vault unavailable or saved data cannot be decrypted." if action in ("load-credentials", "forget") else friendly_error(error)
            self.status(message)
            if action == "sign-in":
                self.notify(message, title="Sign-in failed", severity="error", timeout=12)
        finally:
            self.end_login_progress()
            self.set_busy(False)

    def begin_login_progress(self, stage):
        import time
        self._login_started = time.monotonic()
        self._login_stage = stage
        self.query_one("#login-progress").display = True
        self.query_one("#login", VerticalScroll).scroll_home(animate=False)
        for selector in ("#email", "#password", "#remember"):
            self.query_one(selector).disabled = True
        self.update_login_progress()

    def update_login_progress(self):
        if self._login_started is None:
            return
        import time
        elapsed = int(time.monotonic() - self._login_started)
        note = "Restoring a saved session or authenticating in the background"
        if elapsed >= 30:
            note = "Still waiting for NIT · the interface remains responsive"
        self.query_one("#login-stage", Static).update(f"{self._login_stage} · {elapsed}s\n{note}")

    def end_login_progress(self):
        self._login_started = None
        self.query_one("#login-progress").display = False
        for selector in ("#email", "#password", "#remember"):
            self.query_one(selector).disabled = False

    async def on_unmount(self):
        await self.source.close()
