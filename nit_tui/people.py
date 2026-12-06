# SPDX-License-Identifier: Apache-2.0
"""Contact-only rendering; never display or log raw user records."""
from rich.text import Text
from textual.widgets import DataTable


def address_text(value):
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, dict):
        return ', '.join(str(value[key]) for key in
                         ('country', 'region', 'city', 'street', 'building', 'apartment', 'postalCode')
                         if value.get(key) not in (None, ''))
    return ''


def person_details(person, profile=None, loading=False, unavailable=False):
    def field(name):
        return getattr(profile, name, None) or getattr(person, name, None)

    raw = getattr(person, 'raw', {}) or {}
    address = address_text(field('address')) or address_text(raw.get('address'))
    details = Text(str(field('full_name') or 'Contact'), style='bold #e4e2dd')
    details.append('\n')
    fields = [('Email', field('email')), ('Phone', field('phone')), ('Address', address),
              ('School', field('school_name') or getattr(getattr(profile, 'school', None), 'name', None))]
    subjects = getattr(person, 'subjects', None)
    if subjects:
        fields.append(('Subjects', ', '.join(subjects)))
    else:
        fields.append(('Class', field('class_name')))
    roles = field('roles')
    if roles:
        fields.append(('Roles', ', '.join(roles)))
    for label, value in fields:
        details.append(label + ': ', style='#8d908c')
        details.append(str(value or 'Not provided') + '\n', style='#bfc1bb')
    if loading:
        details.append('Loading additional contact details…', style='#d4a17d')
    elif unavailable:
        details.append('Additional profile unavailable. Showing class contacts.', style='#d8bd86')
    return details


class ContactTable(DataTable):
    """Activate people on a single click; retain normal journal cell behavior."""

    async def _on_click(self, event):
        previous = self.cursor_coordinate
        await super()._on_click(event)
        # Textual selects an already-highlighted row on click by default.
        # Also select a newly highlighted row so one click loads its details.
        if self.cursor_type == 'row' and self.cursor_coordinate != previous:
            self.action_select_cursor()
