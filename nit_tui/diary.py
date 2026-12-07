# SPDX-License-Identifier: Apache-2.0
"""A browser-style daily diary inside the terminal workspace."""
from datetime import timedelta
from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, Input, Static


def monday(day):
    return day - timedelta(days=day.weekday())


def grade_badge(point):
    """A compact high-contrast badge; non-numeric marks stay neutral."""
    foreground, background = "#e4e2dd", "#414446"
    try:
        value = float(point)
    except (ValueError, TypeError):
        value = None
    if value is not None:
        if 10 <= value <= 12:
            foreground, background = "#ffffff", "#245bb3"
        elif 7 <= value < 10:
            foreground, background = "#ffffff", "#7046a6"
        elif 4 <= value < 7:
            foreground, background = "#201b12", "#e4ba4f"
        elif 1 <= value < 4:
            foreground, background = "#ffffff", "#aa3439"
    return Text(f" {str(point):>2} ", style=f"bold {foreground} on {background}")


def lesson_text(day, lesson):
    text = Text()
    text.append(f"{lesson.number:02}  ", style="#8d908c")
    text.append(lesson.subject, style="bold #e4e2dd")
    text.append("   ")
    if not lesson.marks:
        text.append("No marks", style="#8d908c")
    for index, mark in enumerate(lesson.marks):
        if index:
            text.append(" ")
        if mark.point not in (None, ""):
            text.append(grade_badge(mark.point))
        elif mark.absence is not None:
            text.append(f"Attendance ({mark.absence})", style="#a6aaa7")
        else:
            text.append("No mark", style="#8d908c")
    text.append("\n")
    for label, value in (("Topic", lesson.content or "No topic provided"),
                         ("Homework", lesson.homework or "No homework assigned")):
        text.append(f"{label}: ", style="#8d908c")
        text.append(value + "\n", style="#bfc1bb")
    homework_updated = getattr(lesson, "homework_updated_at", None)
    if homework_updated is not None:
        text.append("Homework added: ", style="#8d908c")
        text.append(f"{homework_updated:%d %b %H:%M:%S}\n", style="#bfc1bb")
    if lesson.attachments:
        text.append("Attachments: ", style="#8d908c")
        text.append(", ".join(item.name for item in lesson.attachments) + "\n")
    if lesson.is_required_to_submit:
        text.append("Submission required", style="#d8bd86")
    elif lesson.is_checked:
        text.append("Homework checked", style="#98b8a3")
    return text


class LessonDetails(ModalScreen):
    BINDINGS = [Binding('escape', 'dismiss', 'Close')]

    def __init__(self, day, lesson):
        super().__init__()
        self.day, self.lesson = day, lesson

    def compose(self) -> ComposeResult:
        with VerticalScroll(id='lesson-dialog'):
            yield Static(self.day.strftime('%A, %d %B %Y'), id='lesson-dialog-date')
            yield Static(lesson_text(self.day, self.lesson), markup=False)
            yield Button('Close · Esc', id='close-lesson')

    def on_button_pressed(self, event):
        if event.button.id == 'close-lesson':
            self.dismiss()


class LessonCard(Static, can_focus=True):
    BINDINGS = [Binding('enter', 'open', 'Lesson details'),
                Binding('down', 'next', show=False), Binding('up', 'previous', show=False)]

    def __init__(self, day, lesson):
        super().__init__(lesson_text(day, lesson), markup=False, classes='lesson-card')
        self.day, self.lesson = day, lesson

    def action_open(self):
        self.app.push_screen(LessonDetails(self.day, self.lesson))

    def on_click(self):
        self.focus()

    def action_next(self):
        self.screen.focus_next('.lesson-card')

    def action_previous(self):
        self.screen.focus_previous('.lesson-card')


class WeekDiary(VerticalScroll):
    BINDINGS = [Binding('left', 'previous_day', 'Previous day', show=False),
                Binding('right', 'next_day', 'Next day', show=False)]

    class DayChosen(Message):
        def __init__(self, day):
            super().__init__()
            self.day = day

    def __init__(self, selected):
        super().__init__(id='diary')
        self.selected = selected

    def compose(self) -> ComposeResult:
        with Horizontal(id='week-controls'):
            yield Input(self.selected.isoformat(), placeholder='YYYY-MM-DD', id='week-date')
            yield Button('Go', id='week-go')
            yield Button('Today', id='week-today')
        with Horizontal(id='week-days'):
            for index in range(6):
                yield Button('', id=f'weekday-{index}')
        yield Static('', id='diary-day-heading', markup=False)
        with VerticalScroll(id='day-lessons'):
            yield Static('Loading this week…', id='diary-empty', markup=False)

    def update_week(self, selected):
        self.selected = selected
        start = monday(selected)
        self.query_one('#week-date', Input).value = selected.isoformat()
        for index in range(6):
            day = start + timedelta(days=index)
            button = self.query_one(f'#weekday-{index}', Button)
            button.label = day.strftime('%a\n%d %b')
            button.set_class(day == selected, 'selected-day')

    async def show_day(self, days, query='', loading=False, last_updated=None):
        self.update_week(self.selected)
        container = self.query_one('#day-lessons', VerticalScroll)
        await container.remove_children()
        day = next((item for item in days if item.date == self.selected), None)
        heading = self.selected.strftime('%A, %d %B %Y')
        if day is not None and day.lessons:
            heading += f'  ·  {len(day.lessons)} lessons'
        self.query_one('#diary-day-heading', Static).update(heading)
        if loading:
            await container.mount(Static('Loading this week…', classes='diary-message'))
            return
        if day is None:
            await container.mount(Static('No diary data returned for this day.', classes='diary-message'))
            return
        if not day.lessons:
            text = 'Day off · No lessons scheduled' if day.is_day_off else 'No lessons scheduled'
            await container.mount(Static(text, classes='diary-message'))
            return
        lessons = [lesson for lesson in day.lessons if query.casefold() in
                   f'{lesson.subject} {lesson.content or ""} {lesson.homework or ""}'.casefold()]
        if not lessons:
            await container.mount(Static('No lessons match your search.', classes='diary-message'))
        else:
            await container.mount(*(LessonCard(self.selected, lesson) for lesson in lessons))

    def on_button_pressed(self, event):
        button = event.button.id or ''
        if button.startswith('weekday-'):
            event.stop()
            self.post_message(self.DayChosen(monday(self.selected) + timedelta(days=int(button.rsplit('-', 1)[1]))))

    def action_previous_day(self):
        step = 2 if self.selected.weekday() == 0 else 1
        self.post_message(self.DayChosen(self.selected - timedelta(days=step)))

    def action_next_day(self):
        step = 2 if self.selected.weekday() == 5 else 1
        self.post_message(self.DayChosen(self.selected + timedelta(days=step)))
