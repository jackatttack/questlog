"""Quest Log's core: quests, their steps, and what the Active page shows.

Role: contracts, clean · Part of: quest_log/core · Pure

A main or side quest is a list of steps grouped in layers. Every step in a
layer can be done in any order; all of them must be done before the next
layer opens. A recurring quest is a list of chores, each repeating on its
own interval; it has no layers and is never finished. A habit is a recurring
quest that is one thing to keep up, such as exercise: its bar runs down a
little every day until it is done again, and rest days do not count.

The Active page shows only the open steps of pinned quests, the quests
whose deadline is near, and one bar for each recurring quest, so the full
list never has to be looked at.

Shapes (JSON-friendly through to_dict and from_dict):

    Step        one thing to do
    Quest       a titled list of steps on one quest line
    Bar         how a recurring quest is doing: share done, pending, overdue
    ActiveView  what the Active page shows: pinned, due and recurring quests

Entry functions: open_steps, tick_step, untick_step, step_state, next_due,
quest_bar, habit_days_left, recurring_steps, days_left, deadline_is_near, build_active,
pin_quest, unpin_quest, quests_with_tag, all_tags, to_dict, from_dict.
Making and changing quests lives in quest_log/editing.py; its functions
are offered here too (model.new_quest and the rest).

Errors are ValueError with a sentence that can be shown to the person.
Dates are ISO strings (YYYY-MM-DD); "today" is always passed in, so the
rules never read the clock.
"""
import datetime
import random
import unicodedata
from collections import namedtuple
from dataclasses import asdict, dataclass, field

# ---- Settings (editable) ---------------------------------------------

MAX_PINNED = 5            # how many open quests can be pinned to Active at once
DEFAULT_LEAD_DAYS = 7     # days before a deadline a quest appears on Active, when not set
DEFAULT_EVERY_DAYS = 7    # how often a chore repeats when nobody has said
HABIT_DAYS = 3            # how long a new habit's bar takes to run down
OVERDUE_AFTER = 0.75      # a chore is overdue once this much more of its interval has gone by undone
QUEST_LINES = ('main', 'side', 'recurring')                       # the tabs a quest lives on
STEP_WEIGHTS = (1, 2, 3)  # how much a chore counts in its quest's bar
STEP_KINDS = ('phone', 'online', 'home', 'purchase', 'errand', 'other')  # step types, shown as icons


# ---- Shapes ----------------------------------------------------------

@dataclass
class Step:
    id: str                  # unique within its quest
    text: str                # what to do, in the user's words
    layer: int = 1           # steps in the same layer can be done in any order
    kind: str = 'other'      # one of STEP_KINDS
    done_on: str = None      # main and side: ISO date it was ticked, or None while open
    every_days: int = None   # recurring: how often, in days; None means DEFAULT_EVERY_DAYS
    last_done: str = None    # recurring: ISO date last ticked, or None if never
    previous_done: str = None  # recurring: what last_done was before the last tick, for undo
    weight: int = 1          # recurring: one of STEP_WEIGHTS; a 3 fills three times as much of the bar


@dataclass
class Quest:
    id: str                                      # unique across the log
    title: str                                   # the quest's name
    line: str = 'main'                           # one of QUEST_LINES: the tab it lives on
    steps: list = field(default_factory=list)    # Step objects, in the order written
    tags: list = field(default_factory=list)     # tag names, for colour and tag views
    pinned: bool = False                         # pinned to the Active page by hand
    deadline: str = None                         # ISO date it must be done by, or None
    lead_days: int = None                        # days before the deadline it surfaces; None means DEFAULT_LEAD_DAYS
    shuffle: bool = False                        # show one open step at a time, picked at random
    habit: bool = False                          # recurring: one thing to keep up, with a bar that runs down
    rest_days: list = field(default_factory=list)    # habit: weekdays that do not count, 0 Monday to 6 Sunday


@dataclass
class ActiveView:
    pinned: list    # pinned quests still open, in stored order
    due: list       # unpinned open quests whose deadline is near, soonest first
    recurring: list = field(default_factory=list)    # recurring quests with steps, worst bar first


# How a recurring quest is doing. share: 0..1, the part neither pending nor
# overdue, counted by weight; for a habit, how much of its time is left.
# total: all steps. pending and overdue: how many of each.
Bar = namedtuple('Bar', 'share total pending overdue')


# ---- Checking --------------------------------------------------------

def parse_day(text):
    """An ISO date string as a date; ValueError names the bad value."""
    try:
        day = datetime.date.fromisoformat(text)
    except (TypeError, ValueError):
        day = None
    if day is None or day.isoformat() != text:    # newer Pythons also read 20270131; the file must not
        raise ValueError('Dates are written like 2027-01-31, not “%s”' % (text,))
    return day


def is_whole(number, least):
    """True for a whole number from `least` up. True and False do not count."""
    return isinstance(number, int) and not isinstance(number, bool) and number >= least


def check_quest(quest):
    """Raise ValueError if the quest breaks a rule; return it unchanged if not."""
    if not str(quest.title).strip():
        raise ValueError('A quest needs a title')
    if quest.line not in QUEST_LINES:
        raise ValueError('A quest is %s, not “%s”' % (' or '.join(QUEST_LINES), quest.line))
    if not isinstance(quest.tags, list) or not all(isinstance(tag, str) for tag in quest.tags):
        raise ValueError('The tags of “%s” are not a list of names' % (quest.title,))
    seen = set()
    for step in quest.steps:
        check_step(step)
        if step.id in seen:
            raise ValueError('“%s” has two steps with the id “%s”' % (quest.title, step.id))
        seen.add(step.id)
    if quest.deadline is not None:
        parse_day(quest.deadline)
    if quest.lead_days is not None and not is_whole(quest.lead_days, 0):
        raise ValueError('Days of notice for “%s” is a whole number from 0' % (quest.title,))
    if quest.habit and (quest.line != 'recurring' or len(quest.steps) != 1):
        raise ValueError('“%s” is a habit, so it recurs and is one thing to do' % (quest.title,))
    if (not isinstance(quest.rest_days, list) or len(set(quest.rest_days)) > 6
            or not all(is_whole(day, 0) and day <= 6 for day in quest.rest_days)):
        raise ValueError('The rest days of “%s” are at most six days of the week' % (quest.title,))
    return quest


def check_step(step):
    if step.kind not in STEP_KINDS:
        raise ValueError('“%s” is one of %s, not “%s”' % (step.text, ', '.join(STEP_KINDS), step.kind))
    if not is_whole(step.layer, 1):
        raise ValueError('The layer of “%s” is a whole number from 1' % (step.text,))
    if isinstance(step.weight, bool) or step.weight not in STEP_WEIGHTS:
        raise ValueError('How much “%s” matters is 1, 2 or 3' % (step.text,))
    if step.every_days is not None and not is_whole(step.every_days, 1):
        raise ValueError('How often “%s” repeats is a whole number of days from 1' % (step.text,))
    for day in (step.done_on, step.last_done, step.previous_done):
        if day is not None:
            parse_day(day)


# ---- Layers and ticking ----------------------------------------------

def open_layer(quest):
    """The lowest layer that still has an open step, or None when all are done."""
    layers = sorted({step.layer for step in quest.steps if step.done_on is None})
    return layers[0] if layers else None


def layer_steps(quest):
    """The steps that may be ticked now: every open step in the open layer.

    Layers mean nothing in a recurring quest, so there it is every step.
    """
    if quest.line == 'recurring':
        return list(quest.steps)
    layer = open_layer(quest)
    return [step for step in quest.steps if step.layer == layer and step.done_on is None]


def is_complete(quest):
    """True when the quest has steps and every one is done. Recurring quests never are."""
    if quest.line == 'recurring':
        return False
    return bool(quest.steps) and open_layer(quest) is None


def open_steps(quest):
    """The steps to show now: the open layer, or one of it when shuffling.

    The shuffled pick is seeded by the quest and how many steps are done,
    so it stays the same between redraws and changes only after a tick.
    """
    steps = layer_steps(quest)
    if quest.shuffle and quest.line != 'recurring' and len(steps) > 1:
        done_count = sum(1 for step in quest.steps if step.done_on)
        picker = random.Random('%s:%d' % (quest.id, done_count))
        return [picker.choice(steps)]
    return steps


def find_step(quest, step_id):
    for step in quest.steps:
        if step.id == step_id:
            return step
    raise ValueError('That step is no longer in “%s”' % (quest.title,))


def tick_step(quest, step_id, today):
    """Mark one step done; return the steps to show next.

    Only steps in the open layer can be ticked: finish a layer first. A
    recurring step can be ticked any day, but only once a day.
    """
    parse_day(today)
    step = find_step(quest, step_id)
    if quest.line == 'recurring':
        return tick_chore(quest, step, today)
    if step.done_on is not None:
        raise ValueError('“%s” is already done' % (step.text,))
    if step.layer != open_layer(quest):
        raise ValueError('“%s” comes later: finish layer %d first' % (step.text, open_layer(quest)))
    step.done_on = today
    return open_steps(quest)


def untick_step(quest, step_id):
    """Undo a tick; return the steps to show next."""
    step = find_step(quest, step_id)
    if quest.line == 'recurring':
        if step.last_done is None:
            raise ValueError('“%s” is not done yet' % (step.text,))
        step.last_done, step.previous_done = step.previous_done, None
        return open_steps(quest)
    if step.done_on is None:
        raise ValueError('“%s” is not done yet' % (step.text,))
    step.done_on = None
    return open_steps(quest)


# ---- Recurring quests ------------------------------------------------

def tick_chore(quest, step, today):
    """Tick a recurring step; the next interval counts from today, however late it was."""
    if step.last_done is not None and today <= step.last_done:
        # A later date than today means the clock or time zone went back.
        when = 'today' if today == step.last_done else 'for %s' % step.last_done
        raise ValueError('“%s” is already ticked %s' % (step.text, when))
    step.previous_done, step.last_done = step.last_done, today
    return recurring_steps(quest, today)


def interval(step):
    """How often a recurring step repeats, in days."""
    return step.every_days or DEFAULT_EVERY_DAYS


def step_state(step, today):
    """How a recurring step stands today: 'fresh', 'pending' or 'overdue'.

    A step never done waits as 'pending': nobody has fallen behind on it.
    """
    now = parse_day(today)
    if step.last_done is None:
        return 'pending'
    days_since = (now - parse_day(step.last_done)).days
    if days_since < interval(step):
        return 'fresh'
    return 'overdue' if days_since >= interval(step) * (1 + OVERDUE_AFTER) else 'pending'


def next_due(step):
    """The ISO date a recurring step becomes pending, or None if it was never done."""
    if step.last_done is None:
        return None
    try:
        day = parse_day(step.last_done) + datetime.timedelta(days=interval(step))
    except OverflowError:    # past the year 9999: the last day there is
        day = datetime.date.max
    return day.isoformat()


def quest_bar(quest, today):
    """The Bar for a recurring quest. With no steps the bar is full."""
    if quest.habit:
        left = habit_days_left(quest, today)
        return Bar(left / interval(quest.steps[0]), 1, 0 if left else 1, 0)
    states = [step_state(step, today) for step in quest.steps]
    total = len(states)
    weights = [step.weight for step in quest.steps]
    fresh = sum(weight for weight, state in zip(weights, states) if state == 'fresh')
    share = fresh / sum(weights) if total else 1.0
    return Bar(share, total, states.count('pending'), states.count('overdue'))


def habit_days_left(quest, today):
    """How many days a habit's bar has left, leaving out its rest days.

    The day it was done counts as full. 0 means the bar is empty.
    """
    step = quest.steps[0]
    if step.last_done is None:
        return 0
    gone, day, now = 0, parse_day(step.last_done), parse_day(today)
    # The bar is empty after `interval` counted days, so there is no need to look past that.
    while day < now and gone < interval(step):
        day += datetime.timedelta(days=1)
        gone += day.weekday() not in quest.rest_days
    return interval(step) - gone


def is_rest_day(quest, today):
    return quest.habit and parse_day(today).weekday() in quest.rest_days


def done_today(quests, today):
    """How many steps have been ticked today."""
    return sum(today in ((step.last_done,) if quest.line == 'recurring' else (step.done_on,))
               for quest in quests for step in quest.steps)


def stage(quest):
    """(stage now, stages) of a main or side quest, counting from 1."""
    layers = sorted({step.layer for step in quest.steps})
    now = open_layer(quest)
    return (layers.index(now) + 1 if now in layers else len(layers)), len(layers)


def recurring_steps(quest, today):
    """The steps in the order to do them: overdue, then pending, then fresh.

    Within each, the longest waiting comes first and never-done steps last.
    """
    order = ('overdue', 'pending', 'fresh')
    return sorted(quest.steps, key=lambda step: (order.index(step_state(step, today)),
                                                 next_due(step) or '9999-12-31'))


def worst_first(quest, today):
    """Sort key for bars: the largest overdue share, then the emptiest bar."""
    bar = quest_bar(quest, today)
    return (-bar.overdue / bar.total if bar.total else 0, bar.share)


# ---- Deadlines and the Active page -----------------------------------

def days_left(quest, today):
    """Whole days from today to the deadline (negative when past), or None."""
    if quest.deadline is None:
        return None
    return (parse_day(quest.deadline) - parse_day(today)).days


def deadline_is_near(quest, today):
    """True once today is within the quest's lead time of an open deadline."""
    if quest.deadline is None or quest.line == 'recurring' or is_complete(quest):
        return False
    lead = DEFAULT_LEAD_DAYS if quest.lead_days is None else quest.lead_days
    return days_left(quest, today) <= lead


def pinned_quests(quests):
    """The pinned quests that show on Active: still open, and not recurring."""
    return [quest for quest in quests
            if quest.pinned and quest.line != 'recurring' and not is_complete(quest)]


def build_active(quests, today):
    """What the Active page shows today."""
    parse_day(today)
    pinned = pinned_quests(quests)
    due = [quest for quest in quests
           if not quest.pinned and deadline_is_near(quest, today)]
    due.sort(key=lambda quest: quest.deadline)
    recurring = [quest for quest in quests if quest.line == 'recurring' and quest.steps]
    recurring.sort(key=lambda quest: worst_first(quest, today))
    return ActiveView(pinned=pinned, due=due, recurring=recurring)


def find_quest(quests, quest_id):
    for quest in quests:
        if quest.id == quest_id:
            return quest
    raise ValueError('That quest is no longer in the log')


def pin_quest(quests, quest_id):
    """Pin a quest to Active; refuse past MAX_PINNED open pinned quests."""
    quest = find_quest(quests, quest_id)
    if quest.pinned:
        return quest
    if quest.line == 'recurring':
        raise ValueError('“%s” is always on Active, so it needs no pin' % (quest.title,))
    if len(pinned_quests(quests)) >= MAX_PINNED:
        raise ValueError('Already %d quests pinned; unpin one first' % MAX_PINNED)
    quest.pinned = True
    return quest


def unpin_quest(quests, quest_id):
    quest = find_quest(quests, quest_id)
    quest.pinned = False
    return quest


# ---- Tags ------------------------------------------------------------

def tag_key(name):
    """What two spellings of one tag share: 'House' and 'house' are the same tag."""
    return unicodedata.normalize('NFC', name).casefold()


def quests_with_tag(quests, tag):
    """Every quest under a tag: open ones first, then finished ones."""
    found = [quest for quest in quests if tag_key(tag) in map(tag_key, quest.tags)]
    return sorted(found, key=is_complete)


def all_tags(quests):
    """[(name, how many open quests)], most used first, then by name."""
    names, counts = {}, {}
    for quest in quests:
        for key, name in {tag_key(tag): tag for tag in quest.tags}.items():
            names.setdefault(key, name)
            counts[key] = counts.get(key, 0) + (not is_complete(quest))
    return [(names[key], counts[key]) for key in sorted(names, key=lambda key: (-counts[key], key))]


# ---- JSON shapes ------------------------------------------------------

def to_dict(quest):
    """A quest as plain JSON-ready data."""
    return asdict(quest)


def from_dict(data):
    """A checked Quest from plain data; ValueError says what does not fit."""
    try:
        fields = dict(data)
        fields['steps'] = [Step(**step) for step in data.get('steps', [])]
        quest = check_quest(Quest(**fields))
    except (TypeError, AttributeError) as error:
        raise ValueError('Quest data does not fit the Quest shape: %s' % error)
    quest.tags = list(quest.tags)    # its own lists, so editing the quest leaves `data` alone
    quest.rest_days = list(quest.rest_days)
    return quest


# ---- Editing ---------------------------------------------------------
# At the bottom on purpose: editing.py is built from everything above.

from quest_log.editing import (  # noqa: E402,F401
    add_step, edit_step, joined, move_step, new_quest, remove_quest, remove_step,
    rename_quest, restore_quest, set_deadline, set_habit, set_joined, set_rest_day, set_line, set_shuffle, set_tags)
