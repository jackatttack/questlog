"""Quest Log's New and Edit page: one page for writing a quest down.

Role: present, contracts · Part of: quest_log/edit_pages · Pure

render_form draws the page from a Form (what is open on it) and the Quest,
or None before a new quest has its title. Nothing here has a Save button:
every change is sent as it is made.

The page is cut into parts with ids, so quest_log.app can redraw one part
while the keyboard is up. A part never holds a field that could be in use
when it is redrawn:

    #ql-lines #ql-steps #ql-every #ql-extras #ql-tag-chips #ql-end

Text fields are named by field_key: 'title:n:2' is the title of the second
new quest this session, 'step:q:tax:p60' a step of the saved quest tax. The
name says which quest it belongs to because a field can send its last
words after the page has moved on.

Taps, on top of those in pages.py (all but line act on the open quest):

    line value · step_open step · step_shut · move step value · remove_step step
    join step · all_any · kind step value · every step value · every_next value
    fold value · tag_toggle value · deadline value · deadline_move value
    lead value · shuffle · delete · habit value · rest value · weight value step
"""
import calendar
import datetime
from dataclasses import dataclass
from urllib.parse import quote, unquote

from quest_log import model, pages
from quest_log.pages import esc

# ---- Settings (editable) ---------------------------------------------

LINE_CHOICES = (         # the first question: (line, name, what it is for)
    ('main', 'Main', 'A big one, with steps'),
    ('side', 'Side', 'A small one, or just an idea'),
    ('recurring', 'Recurring', 'Comes round again, like cleaning'))
KIND_NAMES = {'phone': 'Phone', 'online': 'Online', 'home': 'Home',
              'purchase': 'Buy', 'errand': 'Errand', 'other': 'Other'}
WEIGHTS = ((1, 'Normal'), (2, 'More'), (3, 'Most'))     # how much a chore fills of its quest's bar
LEADS = ((0, 'On the day'), (3, '3 days before'), (7, 'A week before'),   # when a deadline shows on Active
         (14, '2 weeks before'), (30, 'A month before'))


# ---- Shapes ----------------------------------------------------------

@dataclass
class Form:
    draft: int = None           # number of this new quest, or None when editing a saved one
    quest_id: str = None        # the quest it writes to; None until a new quest has a title
    line: str = None            # the line picked for a new quest; None while still asking
    step_id: str = None         # the step whose options are open
    fold: str = None            # the extra that is open: 'tags', 'deadline' or 'shuffle'
    armed: bool = False         # Delete has been tapped once
    every: int = model.DEFAULT_EVERY_DAYS  # how often the next recurring step repeats


# ---- Field names -----------------------------------------------------------

def pack(text):
    """An id in the letters a field name may use (a quest id could hold any)."""
    return quote(str(text), safe='').replace('.', '%2E').replace('~', '%7E').replace('%', '.')


def field_key(kind, form, step_id=None):
    """The name of a field: 'title', 'add', 'tag' or 'step', and whose it is."""
    owner = 'q:' + pack(form.quest_id) if form.draft is None else 'n:%d' % form.draft
    return ':'.join([kind, owner] + ([pack(step_id)] if step_id is not None else []))


def split_key(key):
    """(kind, draft number or None, quest id or None, step id or None)."""
    parts = key.split(':')
    if len(parts) not in (3, 4) or parts[1] not in ('n', 'q', 's'):
        raise ValueError('Quest Log does not know the field %r' % (key,))
    step_id = unquote(parts[3].replace('.', '%')) if len(parts) == 4 else None
    if parts[1] == 'n':
        return parts[0], int(parts[2]), None, step_id
    return parts[0], None, unquote(parts[2].replace('.', '%')), step_id


# ---- Friendly dates ---------------------------------------------------------

def deadline_choices(today):
    """[(words, ISO date)]. This weekend ends on Sunday, so nothing is late
    on the Saturday. On a month's last day, End of month is the next one."""
    day = model.parse_day(today)
    after = lambda days: (day + datetime.timedelta(days=days)).isoformat()
    ends = month_end(day)
    if ends == day:
        ends = month_end(day + datetime.timedelta(days=1))
    return [('Today', today), ('Tomorrow', after(1)), ('This weekend', after(6 - day.weekday())),
            ('In a week', after(7)), ('End of month', ends.isoformat())]


def month_end(day):
    return day.replace(day=calendar.monthrange(day.year, day.month)[1])


def move_day(iso, how, today):
    """A deadline moved by 'day', '-day', 'month' or '-month'. A month from
    31 January is the end of February. It never moves back past today."""
    day = model.parse_day(iso)
    by = -1 if how.startswith('-') else 1
    if how.endswith('month'):
        months = day.year * 12 + day.month - 1 + by
        year, month = divmod(months, 12)
        last = calendar.monthrange(year, month + 1)[1]
        moved = datetime.date(year, month + 1, min(day.day, last))
    else:
        moved = day + datetime.timedelta(days=by)
    if by < 0 and moved.isoformat() < today:
        moved = model.parse_day(today)
    return moved.isoformat()


def lead_words(days):
    known = dict(LEADS)
    return known.get(days) or '%d days before' % days


# ---- Small pieces -----------------------------------------------------------

def chip(words, what, value='', on=False, step_id='', extra=''):
    """A choice to tap. extra is more HTML attributes."""
    return ('<span class="ql-chip%s" data-ql="%s" data-value="%s" data-step="%s"%s>%s</span>'
            % (' ql-on' if on else '', what, esc(value), esc(step_id), extra, esc(words)))


def chips(items):
    return '<div class="ql-chips">%s</div>' % ''.join(items)


def label(words):
    return '<div class="ql-label">%s</div>' % esc(words)


def stepper(buttons_before, words, buttons_after):
    """Small steps either side of a value: [(words, message, value, step)]."""
    draw = lambda items: ''.join(chip(name, what, value, step_id=step) for name, what, value, step in items)
    return ('<div class="ql-stepper">%s<span class="ql-stepper-words">%s</span>%s</div>'
            % (draw(buttons_before), esc(words), draw(buttons_after)))


# editorkit is imported late: the rest of this file needs none of it.

def words_field(kind, form, value, placeholder, step_id=None):
    """A title or a step's words. It grows, so a long one is seen whole, and
    a pause in typing saves it."""
    from editorkit.web import fields
    return fields.area(field_key(kind, form, step_id), value, placeholder, enter='commit', live=True)


def add_field(kind, form, placeholder):
    """A field for one more: Return sends it, empties it and keeps the keyboard."""
    from editorkit.web import fields
    return fields.text(field_key(kind, form), placeholder=placeholder, again=True)


# ---- Parts of the page -------------------------------------------------------

def render_lines(form, quest):
    """Main, side or recurring? Large while it is the only question, then a
    small row. Everything after it stays hidden until one is picked."""
    now = quest.line if quest is not None else form.line
    items = ''.join(
        '<span class="ql-line-pick%s" data-ql="line" data-value="%s"><b>%s</b><i>%s</i></span>'
        % (' ql-on' if key == now else '', key, esc(name), esc(about))
        for key, name, about in LINE_CHOICES)
    items = '<div class="ql-question">Main, side or recurring?</div>' + items
    return '<div id="ql-lines" class="ql-lines%s">%s</div>' % (' ql-picked' if now else '', items)


def render_steps(form, quest):
    """The steps written so far; one of them may be open for changes."""
    if quest is None:
        return ''
    if quest.habit:
        return render_habit_choice(quest) + render_habit_options(quest)
    if not quest.steps:
        return render_habit_choice(quest)
    recurring = quest.line == 'recurring'
    # By layer, as the model edits them, in case a file lists them out of order.
    steps = quest.steps if recurring else sorted(quest.steps, key=lambda step: step.layer)
    rows = []
    for index, step in enumerate(steps):
        if step.id == form.step_id:
            rows.append(render_step_options(form, quest, index, step))
        else:
            rows.append(render_step_line(quest, index, step))
    hint = ''
    if len(quest.steps) > 1 and not recurring:
        hint = ('<div class="ql-hint ql-hint-flat">Tap “then” to make it “any time”: '
                'steps you can do in either order.</div>')
    return '<div class="ql-group">%s</div>%s' % (''.join(rows), hint)


def render_habit_choice(quest):
    """A recurring quest is a list of chores, or one thing to keep up."""
    if quest.line != 'recurring':
        return ''
    return '<div class="ql-kinds">%s</div>' % chips([
        chip('A few chores', 'habit', 'off', not quest.habit), chip('One habit', 'habit', 'on', quest.habit)])


def render_habit_options(quest):
    """How fast a habit's bar runs down, and the days that do not count."""
    step = quest.steps[0]
    days = model.interval(step)
    return '<div class="ql-group ql-options">%s</div>' % ''.join([
        label('Its bar runs down over'),
        stepper([('−1', 'every', max(1, days - 1), step.id)], '%d day%s' % (days, '' if days == 1 else 's'),
                [('+1', 'every', days + 1, step.id)]),
        label('Rest days, which do not count'),
        chips(chip(name, 'rest', day, day in quest.rest_days) for day, name in enumerate(pages.WEEKDAYS))])


def render_step_line(quest, index, step):
    if quest.line == 'recurring':
        lead, joined = '', False
        under = '<span class="ql-under">%s</span>' % esc(pages.interval_words(model.interval(step)))
    else:
        joined = index > 0 and model.joined(quest, step.id)
        under = ''
        if index:
            lead = ('<span class="ql-join%s" data-ql="join" data-step="%s"><b>%s</b></span>'
                    % (' ql-on' if joined else '', esc(step.id), 'any time' if joined else 'then'))
        else:
            lead = '<span class="ql-join ql-join-first">first</span>'
    icon = pages.KIND_ICONS[step.kind] if step.kind != 'other' else ''
    return ('<div class="ql-edit-step%s%s">%s'
            '<span class="ql-edit-open" data-ql="step_open" data-step="%s">'
            '<span class="ql-text">%s%s</span><span class="ql-kind">%s</span>'
            '<span class="ql-more">•••</span></span></div>'
            % (' ql-joined' if joined else '', ' ql-done-text' if step.done_on else '',
               lead, esc(step.id), ('✓ ' if step.done_on else '') + esc(step.text), under, icon))


def render_step_options(form, quest, index, step):
    """One step, open: its words, how often or what kind, its place, remove."""
    parts = ['<div class="ql-options-head"><span class="ql-label">Step %d of %d</span>'
             '<span class="ql-button" data-ql="step_shut">Close</span></div>' % (index + 1, len(quest.steps)),
             words_field('step', form, step.text, 'What to do', step.id)]
    if quest.line == 'recurring':
        days = model.interval(step)
        parts += [label('Repeats every'),
                  chips(chip(words, 'every', every, every == days, step.id)
                        for every, words in pages.INTERVALS),
                  stepper([('−7', 'every', max(1, days - 7), step.id), ('−1', 'every', max(1, days - 1), step.id)],
                          '%d day%s' % (days, '' if days == 1 else 's'),
                          [('+1', 'every', days + 1, step.id), ('+7', 'every', days + 7, step.id)])]
        if len(quest.steps) > 1:
            parts += [label('How much does it matter?'),
                      chips(chip(words, 'weight', weight, weight == step.weight, step.id)
                            for weight, words in WEIGHTS)]
    parts += [label('What sort of thing is it?'),
              chips(chip('%s %s' % (pages.KIND_ICONS[kind], KIND_NAMES[kind]), 'kind', kind,
                         kind == step.kind, step.id) for kind in model.STEP_KINDS)]
    moves = [chip('↑ Up', 'move', -1, step_id=step.id) if index else '',
             chip('↓ Down', 'move', 1, step_id=step.id) if index < len(quest.steps) - 1 else '',
             chip('Remove', 'remove_step', step_id=step.id)]
    parts.append('<div class="ql-chips ql-moves">%s</div>' % ''.join(moves))
    return '<div class="ql-options">%s</div>' % ''.join(parts)


def render_every(form, quest):
    """How often the next recurring step repeats; nothing for other quests.
    data-ql-keep leaves the keyboard up."""
    if (quest.line if quest is not None else form.line) != 'recurring':
        return ''
    return label('It repeats every') + chips(
        chip(words, 'every_next', days, days == form.every, extra=' data-ql-keep')
        for days, words in pages.INTERVALS)


def render_extras(form, quest, tags, today):
    """What can wait: tags, deadline and shuffle, folded, each saying where it stands."""
    if quest is None:
        return ''
    folds = [render_fold(form, 'tags', 'Tags', ', '.join(quest.tags) or 'none',
                         lambda: render_tag_fold(form, quest, tags))]
    if quest.line != 'recurring':
        folds += [render_fold(form, 'deadline', 'Deadline', deadline_words(quest),
                              lambda: render_deadline_fold(quest, today)),
                  render_fold(form, 'shuffle', 'Shuffle', 'on' if quest.shuffle else 'off',
                              lambda: render_shuffle_fold(quest))]
    return '<div class="ql-section">If you like</div><div class="ql-group">%s</div>' % ''.join(folds)


def render_fold(form, key, name, value, inside):
    is_open = form.fold == key
    return ('<div class="ql-fold"><div class="ql-fold-head" data-ql="fold" data-value="%s">'
            '<b>%s</b><span class="ql-fold-value" id="ql-fold-%s">%s</span><span class="ql-turn">%s</span></div>%s</div>'
            % (key, esc(name), key, esc(value), '−' if is_open else '+',
               '<div class="ql-fold-inside">%s</div>' % inside() if is_open else ''))


def render_tag_chips(quest, tags):
    """Every tag known, on or off for this quest."""
    names = list(tags) + [tag for tag in quest.tags if tag not in tags]
    if not names:
        return '<div class="ql-hint ql-hint-flat">No tags yet. Try House, Work or Dog.</div>'
    return chips('<span class="ql-chip ql-chip-tag%s" data-ql="tag_toggle" data-value="%s" style="--tag:%s">'
                 '<i></i>%s</span>' % (' ql-on' if name in quest.tags else '', esc(name),
                                       esc(tags.get(name, pages.DEFAULT_TAG_COLOUR)), esc(name))
                 for name in names)


def render_tag_fold(form, quest, tags):
    return ('<div id="ql-tag-chips">%s</div>' % render_tag_chips(quest, tags)
            + add_field('tag', form, 'New tag'))


def deadline_words(quest):
    if quest.deadline is None:
        return 'none'
    lead = model.DEFAULT_LEAD_DAYS if quest.lead_days is None else quest.lead_days
    return '%s, shown %s' % (pages.short_day(quest.deadline), lead_words(lead).lower())


def render_deadline_fold(quest, today):
    parts = [chips([chip('None', 'deadline', '', quest.deadline is None)]
                   + [chip(words, 'deadline', iso, iso == quest.deadline)
                      for words, iso in deadline_choices(today)])]
    if quest.deadline is None:
        return ''.join(parts)
    day = model.parse_day(quest.deadline)
    parts += [stepper([('−', 'deadline_move', '-day', '')], pages.day_label(day), [('+', 'deadline_move', 'day', '')]),
              stepper([('−', 'deadline_move', '-month', '')], day.strftime('%B %Y'), [('+', 'deadline_move', 'month', '')]),
              label('Show it on Active')]
    lead = model.DEFAULT_LEAD_DAYS if quest.lead_days is None else quest.lead_days
    leads = LEADS if lead in dict(LEADS) else tuple(sorted(LEADS + ((lead, lead_words(lead)),)))
    parts.append(chips(chip(words, 'lead', days, days == lead) for days, words in leads))
    return ''.join(parts)


def render_shuffle_fold(quest):
    parts = [chips([chip('Off', 'shuffle', 'off', not quest.shuffle), chip('On', 'shuffle', 'on', quest.shuffle)]),
             '<div class="ql-hint ql-hint-flat">Shows one step at a time, picked for you, '
             'so there is no deciding what to do first. It picks from steps marked “any time”.</div>']
    if quest.shuffle and can_join_all(quest):
        parts.append(chips([chip('Make every step any time', 'all_any')]))
    return ''.join(parts)


def can_join_all(quest):
    return any(not model.joined(quest, step.id) for step in quest.steps[1:])


def render_end(form, quest):
    """Done, a word that it is saved, and Delete, which asks by a second tap."""
    if quest is None:
        return '<div class="ql-hint ql-hint-flat ql-end-words">A title is enough. Steps can wait.</div>'
    words = 'Tap again to delete' if form.armed else 'Delete this quest'
    return ('<div class="ql-end"><span class="ql-button ql-on ql-done-button" data-ql="back">Done</span>'
            '<span class="ql-saved">Saved as you go</span></div>'
            '<div class="ql-delete"><span class="ql-button%s" data-ql="delete">%s</span></div>'
            % (' ql-armed' if form.armed else '', words))


def render_form(form, quest, tags, today, back_label):
    """The whole New or Edit page. The field for a new step stands aside
    while another step is open, so only one of them is ever being typed in."""
    title = words_field('title', form, quest.title if quest is not None else '', 'What is the quest?')
    # Return on a new quest's title goes straight on to its first step.
    onward = ' data-ql-next="%s"' % field_key('add', form) if form.draft is not None else ''
    add = ''
    if form.step_id is None and not (quest is not None and quest.habit):
        add = '<div class="ql-add">%s<div id="ql-every">%s</div></div>' % (
            add_field('add', form, 'Add a step'), render_every(form, quest))
    return ''.join([
        pages.render_back(back_label),
        '<div class="ql-page-title">%s</div>' % ('Edit quest' if form.draft is None else 'New quest'),
        render_lines(form, quest),
        '<div class="ql-form"><div class="ql-title-field"%s>%s</div>' % (onward, title),
        '<div class="ql-section">%s</div>' % ('Habit' if quest is not None and quest.habit else 'Steps'),
        '<div id="ql-steps">%s</div>%s' % (render_steps(form, quest), add),
        '<div id="ql-extras">%s</div>' % render_extras(form, quest, tags, today),
        '<div id="ql-end">%s</div></div>' % render_end(form, quest)])
