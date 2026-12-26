"""Quest Log's pages as HTML: the four tabs, a tag, and one whole quest.

Role: present · Part of: quest_log/pages · Pure

Each render_ function takes model data and returns one HTML string.
render_shell wraps a page body with the tabs. The New and Edit page is
edit_pages.py and the shopping list shop_pages.py, both built from the
pieces here. The title bar, the + button and the note are not on the page:
they belong to the window (frame.py).
Taps are marked with data-ql and carry ids:

    data-ql="tick"   data-quest data-step   tick an open step
    data-ql="untick" data-quest data-step   undo a tick (quest page)
    data-ql="finish" data-quest             tick a quest that is only a title
    data-ql="look"   data-quest             open the whole quest
    data-ql="tag"    data-value             everything under one tag
    data-ql="tab"    data-tab               switch tab
    data-ql="back"                          back to the page before
    data-ql="pin"    data-quest             pin or unpin
    data-ql="new"                           the New quest page
    data-ql="edit"   data-quest             the Edit page
    data-ql="shop"                          the shopping list
    data-ql="fresh"                         clear the first open's examples

web/page.js turns those taps into ekSend('ql', {...}) messages. A card
itself does nothing when tapped: only its box, tags and magnifier do.
"""
import html

from quest_log import model

# ---- Settings (editable) ---------------------------------------------

THEMES = ('hearth', 'lantern', 'meadow')    # the looks, in the order the 🎨 button cycles
WEEKDAYS = ('Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun')
TABS = (('active', 'Active'), ('main', 'Main'), ('side', 'Side'), ('recurring', 'Recurring'))
KIND_ICONS = {'phone': '☎', 'online': '⌨', 'home': '⌂',
              'purchase': '🛒', 'errand': '➜', 'other': '•'}
LINE_NAMES = {'main': 'Main quest', 'side': 'Side quest', 'recurring': 'Recurring'}
LINE_TITLES = {'main': 'Main quests', 'side': 'Side quests', 'recurring': 'Recurring quests'}
EMPTY_LINES = {                             # what an empty tab says, and to whom
    'main': 'Main quests are the big ones, like sorting the spare room or renewing a passport.',
    'side': 'Side quests are the small ones, like buying a kettle or returning a library book.',
    'recurring': 'Recurring quests come round again. Clean house might hold the bathroom '
                 'every 2 weeks and the fridge every month. Each quest shows as one bar.'}
CARD_STEPS = 5                              # most steps one card shows; the magnifier shows the rest
INTERVALS = ((1, 'day'), (7, 'week'), (14, '2 weeks'),    # how often a recurring step comes round,
             (30, 'month'), (90, '3 months'))             # as (days, words after "Every")
DEFAULT_TAG_COLOUR = '#9a9a9a'              # for tags with no colour set
LOOK_ICON = ('<svg viewBox="0 0 24 24" width="20" height="20">'
             '<circle cx="10" cy="10" r="6" fill="none" stroke="currentColor" stroke-width="2.4"/>'
             '<line x1="14.6" y1="14.6" x2="20" y2="20" stroke="currentColor" '
             'stroke-width="2.4" stroke-linecap="round"/></svg>')


# ---- Small pieces ---------------------------------------------------------

def esc(text):
    return html.escape(str(text), quote=True)


def day_label(day):
    return '%s %d %s' % (day.strftime('%a'), day.day, day.strftime('%b'))


def due_label(quest, today):
    """'Due 31 Jan · 18 days', 'Due today', 'Overdue by 2 days', or ''."""
    left = model.days_left(quest, today)
    if left is None:
        return ''
    when = model.parse_day(quest.deadline)
    if left > 1:
        return 'Due %d %s · %d days' % (when.day, when.strftime('%b'), left)
    if left == 1:
        return 'Due tomorrow'
    if left == 0:
        return 'Due today'
    return 'Overdue by %d day%s' % (-left, '' if left == -1 else 's')


def short_day(iso):
    return day_label(model.parse_day(iso))


def interval_words(days):
    """'Every week', 'Every 3 weeks', 'Every 10 days'."""
    known = dict(INTERVALS)
    if days in known:
        return 'Every ' + known[days]
    if days and days % 7 == 0:
        return 'Every %d weeks' % (days // 7)
    return 'Every %s days' % days


def tag_colour(quest, tags):
    for tag in quest.tags:
        if tag in tags:
            return tags[tag]
    return DEFAULT_TAG_COLOUR


def render_tags(quest, tags):
    return ''.join('<span class="ql-tag" data-ql="tag" data-value="%s" style="--tag:%s"><i></i>%s</span>'
                   % (esc(tag), esc(tags.get(tag, DEFAULT_TAG_COLOUR)), esc(tag)) for tag in quest.tags)


def render_foot(quest, tags, today):
    due = '' if quest.line == 'recurring' else due_label(quest, today)
    due_html = '<span class="ql-due">%s</span>' % esc(due) if due else ''
    inner = render_tags(quest, tags) + due_html
    return '<div class="ql-foot">%s</div>' % inner if inner else ''


def section(title, body):
    return '<div class="ql-section">%s</div>%s' % (esc(title), body)


def empty(text, button=''):
    return '<div class="ql-empty">%s%s</div>' % (esc(text), button)


def new_button(words):
    return '<div><span class="ql-button ql-on" data-ql="new">%s</span></div>' % esc(words)


def render_back(label):
    return '<div class="ql-back"><span data-ql="back">◀ <b>%s</b></span></div>' % esc(label)


def render_row(box, icon, text, extra='', under=''):
    """One line of a card: a box, a kind icon, the words, and small words under."""
    under_html = '<span class="ql-under">%s</span>' % esc(under) if under else ''
    return ('<div class="ql-step%s">%s<span class="ql-kind">%s</span>'
            '<span class="ql-text">%s%s</span></div>'
            % (extra, box, esc(icon), esc(text), under_html))


def render_step(quest, step, state, under=''):
    """One step row. state: 'open' (tick), 'done' (untick), 'locked' (later stage)."""
    ids = 'data-quest="%s" data-step="%s"' % (esc(quest.id), esc(step.id))
    if state == 'open':
        box, extra = '<span class="ql-box" data-ql="tick" %s></span>' % ids, ''
    elif state == 'done':
        box, extra = '<span class="ql-box" data-ql="untick" %s></span>' % ids, ' ql-done'
    else:
        box, extra = '<span class="ql-box ql-box-locked"></span>', ' ql-locked'
    return render_row(box, KIND_ICONS.get(step.kind, '•'), step.text, extra, under)


def render_whole(quest):
    """The row of a quest that is only a title: tick it and the quest is done."""
    box = '<span class="ql-box" data-ql="finish" data-quest="%s"></span>' % esc(quest.id)
    return render_row(box, '•', 'Do it')


# ---- Cards ------------------------------------------------------------------

def stage_words(quest):
    """' · 2 of 3' once a quest has more than one stage: how far along it is."""
    now, stages = model.stage(quest)
    return ' · %d of %d' % (now, stages) if stages > 1 else ''


def render_card(quest, tags, today, arrived=False):
    """A quest as a card: its open steps, tickable, and the magnifier."""
    steps = model.open_steps(quest)
    rows = ''.join(render_step(quest, step, 'open') for step in steps[:CARD_STEPS])
    if len(steps) > CARD_STEPS:
        rows += ('<div class="ql-hint">and %d more, in any order</div>' % (len(steps) - CARD_STEPS))
    choices = len(model.layer_steps(quest))
    if quest.shuffle and choices > 1:
        rows += '<div class="ql-hint">🎲 one of %d, picked for you</div>' % choices
    if not quest.steps:
        rows = render_whole(quest)
    pin = ' 📌' if quest.pinned else ''
    return (
        '<article class="ql-card%s" style="--tag:%s">'
        '<div class="ql-card-head"><div class="ql-card-names">'
        '<span class="ql-line">%s%s</span><span class="ql-quest">%s</span></div>'
        '<span class="ql-look" data-ql="look" data-quest="%s">%s</span></div>'
        '<div class="ql-steps">%s</div>%s</article>'
    ) % (' ql-arrive' if arrived else '', esc(tag_colour(quest, tags)),
         esc(LINE_NAMES.get(quest.line, '')) + stage_words(quest), pin, esc(quest.title),
         esc(quest.id), LOOK_ICON, rows, render_foot(quest, tags, today))


def bar_words(bar):
    """(words, state) for a recurring quest's bar."""
    if not bar.total:
        return 'No steps yet', 'none'
    if bar.overdue:
        words = '%d overdue' % bar.overdue
        return (words + ', %d pending' % bar.pending if bar.pending else words), 'overdue'
    if bar.pending:
        return '%d pending' % bar.pending, 'pending'
    return 'All done', 'fresh'


def render_track(bar):
    """The bar itself: full means every step has been done lately enough."""
    share = bar.share if bar.total else 0
    return ('<div class="ql-bar-track"><div class="ql-bar-fill" style="width:%d%%"></div></div>'
            % round(share * 100))


def render_bar(quest, today):
    """A recurring quest as one bar, with the magnifier; never its steps."""
    if quest.habit:
        return render_habit(quest, today)
    bar = model.quest_bar(quest, today)
    words, state = bar_words(bar)
    return ('<div class="ql-bar ql-bar-%s"><div class="ql-bar-main"><div class="ql-bar-top">'
            '<span class="ql-bar-name">%s</span><span class="ql-bar-note">%s</span></div>%s</div>'
            '<span class="ql-look" data-ql="look" data-quest="%s">%s</span></div>'
            % (state, esc(quest.title), esc(words), render_track(bar), esc(quest.id), LOOK_ICON))


def habit_words(quest, today):
    """(words, state) for a habit's bar."""
    left, last = model.habit_days_left(quest, today), quest.steps[0].last_done
    if last == today:
        return 'Done today', 'fresh'
    if not left:
        return ('Time to go again' if last else 'Not started yet'), 'pending'
    words = 'Last day' if left == 1 else '%d days left' % left
    return ('Rest day · ' + words if model.is_rest_day(quest, today) else words), 'fresh'


def habit_box(quest, today):
    step = quest.steps[0]
    return ('<span class="ql-box" data-ql="%s" data-quest="%s" data-step="%s"></span>'
            % ('untick' if step.last_done == today else 'tick', esc(quest.id), esc(step.id)))


def render_habit(quest, today):
    """A habit: its box, so keeping it up is one tap, and the bar running down."""
    words, state = habit_words(quest, today)
    done = ' ql-habit-done' if quest.steps[0].last_done == today else ''
    return ('<div class="ql-bar ql-habit%s ql-bar-%s">%s<div class="ql-bar-main"><div class="ql-bar-top">'
            '<span class="ql-bar-name">%s</span><span class="ql-bar-note">%s</span></div>%s</div>'
            '<span class="ql-look" data-ql="look" data-quest="%s">%s</span></div>'
            % (done, state, habit_box(quest, today), esc(quest.title), esc(words),
               render_track(model.quest_bar(quest, today)), esc(quest.id), LOOK_ICON))


def days_words(days):
    """'Sunday', 'Saturday and Sunday' from weekday numbers."""
    names = [('Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday')[day] for day in days]
    return ' and '.join([', '.join(names[:-1])] * (len(names) > 1) + names[-1:])


def habit_under(quest):
    days = model.interval(quest.steps[0])
    words = 'The bar runs down over %d day%s' % (days, '' if days == 1 else 's')
    return words + (', not counting ' + days_words(quest.rest_days) if quest.rest_days else '')


def render_any(quest, tags, today, arrived=None):
    """A quest as it looks in a list: a bar when recurring, else a card."""
    if quest.line == 'recurring':
        return render_bar(quest, today)
    return render_card(quest, tags, today, quest.id == arrived)


def render_finished(quests):
    """Finished quests as short lines under one heading, or nothing."""
    if not quests:
        return ''
    return section('Completed', ''.join(
        '<div class="ql-done-row" data-ql="look" data-quest="%s">✓ %s</div>'
        % (esc(quest.id), esc(quest.title)) for quest in quests))


def render_celebrate(quest, tags):
    """A finished quest's card, shown once; CSS words it per theme and fades it."""
    return ('<article class="ql-card ql-celebrate" style="--tag:%s">'
            '<span class="ql-line">%s</span><span class="ql-quest">%s</span>'
            '<div class="ql-complete"></div></article>'
            % (esc(tag_colour(quest, tags)), esc(LINE_NAMES.get(quest.line, '')), esc(quest.title)))


# ---- Pages ------------------------------------------------------------------

def render_today(today, done):
    """The date, and how much has been ticked today once there is something."""
    words = '%d done today' % done if done else ''
    return ('<div class="ql-today"><span>%s</span><b>%s</b></div>'
            % (esc(day_label(model.parse_day(today))), words))


def render_examples():
    """The first thing a new person sees: what this is, and a way to start afresh."""
    return empty('These quests are examples. Tick a box, open one with the magnifier, '
                 'and see how it goes. Then clear them and write down your own.',
                 '<div><span class="ql-button ql-on" data-ql="fresh">Clear the examples</span></div>')


def render_to_buy(count):
    """The shopping list on Active: one line, never the list itself."""
    return ('<div class="ql-bar"><div class="ql-bar-main"><div class="ql-bar-top">'
            '<span class="ql-bar-name">🛒 Shopping</span><span class="ql-bar-note">%d to buy</span></div></div>'
            '<span class="ql-look" data-ql="shop">%s</span></div>' % (count, LOOK_ICON))


def render_active(view, tags, today, arrived=None, celebrate=None, any_quests=True, to_buy=0):
    """Active: pinned quests, quests whose deadline is near, one bar for
    each recurring quest, and one line for the shopping."""
    shop = render_to_buy(to_buy) if to_buy else ''
    if not any_quests and celebrate is None:
        return section('Active', empty(
            'Nothing to do yet. Write down one thing that is on your mind, big or small. '
            'You will only ever be shown the next step.', new_button('Write down a quest'))) + shop
    cards = ''.join(render_card(quest, tags, today, quest.id == arrived) for quest in view.pinned)
    if celebrate is not None:
        cards = render_celebrate(celebrate, tags) + cards
    parts = [section('Pinned', cards or empty(
        'Nothing pinned. Open a quest from Main or Side with the magnifier '
        'and pin it here (up to %d).' % model.MAX_PINNED))]
    if view.due:
        parts.append(section('Due soon', ''.join(
            render_card(quest, tags, today, quest.id == arrived) for quest in view.due)))
    if view.recurring:
        parts.append(section('Recurring', ''.join(
            render_bar(quest, today) for quest in view.recurring)))
    if shop:
        parts.append(section('Errands', shop))
    return ''.join(parts)


def render_line(quests, line, tags, today, arrived=None, celebrate=None):
    """A Main, Side or Recurring tab: open quests, then finished ones as a short list."""
    mine = [quest for quest in quests if quest.line == line]
    cards = ''.join(render_any(quest, tags, today, arrived)
                    for quest in mine if not model.is_complete(quest))
    if celebrate is not None and celebrate.line == line:
        cards = render_celebrate(celebrate, tags) + cards
    finished = [quest for quest in mine if model.is_complete(quest)
                and (celebrate is None or quest.id != celebrate.id)]
    if not cards:
        words = 'Nothing left to do here.' if finished else EMPTY_LINES.get(line, 'No quests here yet.')
        cards = empty(words, new_button('Write down a quest'))
    return section(LINE_TITLES.get(line, line), cards) + render_finished(finished)


def render_tag_page(name, quests, tags, today, back_label, arrived=None, celebrate=None):
    """Everything under one tag, whichever tab it lives on."""
    cards = ''.join(render_any(quest, tags, today, arrived)
                    for quest in quests if not model.is_complete(quest))
    if celebrate is not None and name in celebrate.tags:
        cards = render_celebrate(celebrate, tags) + cards
    finished = [quest for quest in quests if model.is_complete(quest)
                and (celebrate is None or quest.id != celebrate.id)]
    title = ('<div class="ql-tag-title" style="--tag:%s"><i></i>%s</div>'
             % (esc(tags.get(name, DEFAULT_TAG_COLOUR)), esc(name)))
    return (render_back(back_label) + title
            + (cards or empty('Nothing left to do under this tag.')) + render_finished(finished))


def render_quest_head(quest, tags, today, inner, buttons):
    """The top card of a quest's page: name, tags, inner, then the buttons."""
    return (
        '<div class="ql-card ql-quest-head" style="--tag:%s">'
        '<span class="ql-line">%s</span><div class="ql-quest-title">%s</div>%s%s'
        '<div class="ql-buttons">%s<span class="ql-button" data-ql="edit" data-quest="%s">✎ Edit</span></div>'
        '</div>'
    ) % (esc(tag_colour(quest, tags)), esc(LINE_NAMES.get(quest.line, '')), esc(quest.title),
         render_foot(quest, tags, today), inner, buttons, esc(quest.id))


def recurring_under(step, state, today):
    """The small words under a recurring step: how often, and where it stands."""
    often = interval_words(model.interval(step))
    if step.last_done is None:
        return often + ' · not done yet'
    if step.last_done == today:
        return often + ' · done today'
    if state == 'fresh':
        return '%s · next %s' % (often, short_day(model.next_due(step)))
    return '%s · last done %s' % (often, short_day(step.last_done))


def render_recurring_quest(quest, tags, today, back_label):
    """A recurring quest's own page: its bar, then what wants doing, worst first."""
    bar = model.quest_bar(quest, today)
    words, look = habit_words(quest, today) if quest.habit else bar_words(bar)
    inner = ('<div class="ql-bar-flat ql-bar-%s"><div class="ql-bar-note">%s</div>%s</div>'
             % (look, esc(words), render_track(bar)))
    if quest.habit:
        done = quest.steps[0].last_done == today
        row = render_row(habit_box(quest, today), '•', 'Done today' if done else 'Do it today',
                         ' ql-done' if done else '', habit_under(quest))
        return (render_back(back_label) + render_quest_head(quest, tags, today, inner, '')
                + '<div class="ql-group ql-alone">%s</div>' % row)
    groups = {'overdue': [], 'pending': [], 'fresh': []}
    for step in model.recurring_steps(quest, today):
        state = model.step_state(step, today)
        row = 'done' if step.last_done == today else 'open'
        groups[state].append(render_step(quest, step, row, recurring_under(step, state, today)))
    body = ''.join(section(title, '<div class="ql-group">%s</div>' % ''.join(groups[state]))
                   for state, title in (('overdue', 'Overdue'), ('pending', 'To do'), ('fresh', 'Not due yet'))
                   if groups[state])
    return (render_back(back_label) + render_quest_head(quest, tags, today, inner, '')
            + (body or empty('Tap Edit and add the things that come round again, '
                             'each with how often.')))


def render_quest(quest, tags, today, back_label):
    """One whole quest: every stage, done, open or still locked."""
    if quest.line == 'recurring':
        return render_recurring_quest(quest, tags, today, back_label)
    open_layer = model.open_layer(quest)
    stages = []
    for number, layer in enumerate(sorted({step.layer for step in quest.steps}), 1):
        steps = [step for step in quest.steps if step.layer == layer]

        def state(step):
            if step.done_on:
                return 'done'
            return 'open' if layer == open_layer else 'locked'

        label = 'Stage %d' % number + (' · any order' if len(steps) > 1 else '')
        stages.append('<div class="ql-section ql-stage">%s</div><div class="ql-group">%s</div>'
                      % (esc(label), ''.join(render_step(quest, step, state(step)) for step in steps)))
    if model.is_complete(quest):
        pin_button = '<span class="ql-button ql-on">✓ Complete</span>'
    else:
        pin_button = ('<span class="ql-button%s" data-ql="pin" data-quest="%s">📌 %s</span>'
                      % (' ql-on' if quest.pinned else '', esc(quest.id),
                         'Pinned · Unpin' if quest.pinned else 'Pin to Active'))
    shuffle = ('<div class="ql-hint ql-hint-flat">🎲 Shuffled: Active shows one step at a time</div>'
               if quest.shuffle else '')
    if not quest.steps:
        stages.append('<div class="ql-group ql-alone">%s</div>' % render_whole(quest))
        stages.append(empty('More to it than that? Tap Edit and add some steps.'))
    return (render_back(back_label)
            + render_quest_head(quest, tags, today, shuffle, pin_button) + ''.join(stages))


def render_shell(theme, tab, body, show_tabs=True):
    """The whole page: the tabs, then body."""
    tabs = ''.join('<span class="ql-tab%s" data-ql="tab" data-tab="%s">%s</span>'
                   % (' ql-on' if key == tab else '', key, esc(name)) for key, name in TABS)
    return '<div id="ql-root" class="ql" data-theme="%s">%s%s</div>' % (
        esc(theme), '<div class="ql-tabs">%s</div>' % tabs if show_tabs else '', body)


def render_problem(words):
    """The page shown when the save file cannot be opened."""
    return ('<div id="ql-root" class="ql" data-theme="%s">%s</div>'
            % (THEMES[0], section('Your quests are safe', empty(words))))
