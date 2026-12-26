"""Making and changing quests: every edit the New quest and Edit pages can make.

Role: clean · Part of: quest_log/core · Pure

Import quest_log.model and call these from there (model.add_step). Each
one checks everything first, so a refused edit changes nothing and raises
ValueError with a sentence to show the person.

A chain is edited as a plain list. Each step after the first is either
"then" (it waits for the steps above) or "any time with the one above".
Layers are worked out again from that list after every edit: 1, 2, 3 with
no gaps, never going down the list.

Changing a quest to recurring and back loses no text and no ticks: each
kind of quest leaves the other kind's step fields alone.
"""
import re
import unicodedata

from quest_log import model


# ---- Checking what was typed -----------------------------------------

def clean_text(text, problem):
    """Typed text on one line with tidy spaces; ValueError(problem) when blank."""
    if not isinstance(text, str):
        raise ValueError(problem)
    whole = text.encode('utf-8', 'ignore').decode('utf-8')    # half an emoji cannot be saved to a file
    tidy = ' '.join(whole.split())
    if not tidy:
        raise ValueError(problem)
    return tidy


def clean_days(value, least, problem):
    """A whole number of days from a number or typed digits; ValueError(problem) if not."""
    if isinstance(value, str) and re.fullmatch(r'\s*[0-9]{1,6}\s*', value):
        value = int(value)
    if not model.is_whole(value, least) or value > 999999:
        raise ValueError(problem)
    return value


def clean_every(value):
    return clean_days(value, 1, 'How often is a whole number of days, 1 or more')


def check_kind(kind):
    if kind not in model.STEP_KINDS:
        raise ValueError('A step is one of these: %s' % ', '.join(model.STEP_KINDS))


def check_line(line):
    if line not in model.QUEST_LINES:
        raise ValueError('Choose main, side or recurring for this quest')


def make_id(text, taken, fallback):
    """A short id from the words, with -2, -3 added until nothing in `taken` has it."""
    plain = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode().lower()
    base = re.sub(r"[^a-z0-9]+", '-', plain.replace("'", ''))[:40].strip('-') or fallback
    name, number = base, 1
    while name in taken:
        number += 1
        name = '%s-%d' % (base, number)
    return name


# ---- Quests ----------------------------------------------------------

def new_quest(quests, title, line):
    """Add an empty quest at the end of the log and return it."""
    title = clean_text(title, 'A quest needs a title')
    check_line(line)
    quest = model.Quest(make_id(title, {other.id for other in quests}, 'quest'), title, line)
    quests.append(quest)
    return quest


def rename_quest(quest, title):
    """Change the title. The id stays, so nothing pointing at the quest breaks."""
    quest.title = clean_text(title, 'A quest needs a title')
    if quest.habit:
        quest.steps[0].text = quest.title


def set_line(quest, line):
    """Move a quest to main, side or recurring.

    Becoming recurring clears the pin, shuffle and deadline, which mean
    nothing there, and a step already done counts as last done that day.
    Going back, a step stays done unless it was ticked again meanwhile.
    """
    check_line(line)
    was_recurring = quest.line == 'recurring'
    if line == 'recurring' and not was_recurring:
        quest.pinned = quest.shuffle = False
        quest.deadline = quest.lead_days = None
        for step in quest.steps:
            step.every_days = model.interval(step)
            if step.done_on not in (None, step.last_done):
                step.previous_done, step.last_done = step.last_done, step.done_on
    if was_recurring and line != 'recurring':
        quest.habit, quest.rest_days = False, []
        for step in quest.steps:
            if step.done_on != step.last_done:
                step.done_on = None
    quest.line = line


def set_habit(quest, on):
    """Make a recurring quest one thing to keep up, or a list of chores again."""
    if quest.line != 'recurring':
        raise ValueError('Only a recurring quest can be a habit')
    if on and len(quest.steps) > 1:
        raise ValueError('A habit is one thing to do, and “%s” has %d' % (quest.title, len(quest.steps)))
    if on and not quest.habit:
        if quest.steps:
            quest.steps[0].text = quest.title
        else:
            add_step(quest, quest.title, every_days=model.HABIT_DAYS)
    if not on:
        quest.rest_days = []
    quest.habit = bool(on)


def set_rest_day(quest, weekday, on):
    """Let a day of the week not count against a habit. 0 is Monday."""
    if not quest.habit:
        raise ValueError('Only a habit has rest days')
    days = set(quest.rest_days) | {weekday} if on else set(quest.rest_days) - {weekday}
    if len(days) > 6:
        raise ValueError('Leave at least one day that is not a rest day')
    quest.rest_days = sorted(days)


def set_deadline(quest, iso_or_None, lead_days=None):
    """Set the deadline and its days of notice (None: the usual), or clear both with None."""
    if iso_or_None is None:
        quest.deadline = quest.lead_days = None
        return
    if quest.line == 'recurring':
        raise ValueError('A recurring quest has no deadline; each step has its own number of days')
    model.parse_day(iso_or_None)
    if lead_days is not None:
        lead_days = clean_days(lead_days, 0, 'Days of notice is a whole number, 0 or more')
    quest.deadline, quest.lead_days = iso_or_None, lead_days


def set_shuffle(quest, on):
    if on and quest.line == 'recurring':
        raise ValueError('A recurring quest cannot be shuffled')
    quest.shuffle = bool(on)


def set_tags(quest, names):
    """Replace the tags: trimmed, no blanks, no repeats ("House" and "house" are one tag)."""
    tags = {}
    for name in names:
        if isinstance(name, str) and name.strip():
            name = clean_text(name, 'A tag needs a name')
            tags.setdefault(model.tag_key(name), name)
    quest.tags = list(tags.values())


def remove_quest(quests, quest_id):
    """Take a quest out; return (index, quest), which restore_quest puts back."""
    quest = model.find_quest(quests, quest_id)
    index = next(place for place, other in enumerate(quests) if other is quest)
    return index, quests.pop(index)


def restore_quest(quests, index, quest):
    """Put a removed quest back where it was; return it.

    Things may have changed since: a new quest with the same id gives this
    one a fresh id, and a full set of pins brings it back unpinned.
    """
    if any(other is quest for other in quests):
        raise ValueError('“%s” is already back' % (quest.title,))
    taken = {other.id for other in quests}
    if quest.id in taken:
        quest.id = make_id(quest.id, taken, 'quest')
    if quest.pinned and len(model.pinned_quests(quests)) >= model.MAX_PINNED:
        quest.pinned = False
    quests.insert(max(0, min(index, len(quests))), quest)
    return quest


# ---- Steps -----------------------------------------------------------

def read_chain(quest):
    """The steps in order, and beside each whether it goes with the one above.

    Sorting by layer changes nothing for a quest edited here; it puts right
    a file whose steps were written out of order.
    """
    steps = sorted(quest.steps, key=lambda step: step.layer)
    with_above = [place > 0 and step.layer == steps[place - 1].layer
                  for place, step in enumerate(steps)]
    return steps, with_above


def write_chain(quest, steps, with_above):
    """Give the quest this list of steps, numbering the layers from the top."""
    layer = 0
    for place, step in enumerate(steps):
        if place == 0 or not with_above[place]:
            layer += 1
        step.layer = layer
    quest.steps = steps


def find_place(quest, steps, step_id):
    step = model.find_step(quest, step_id)
    return next(place for place, other in enumerate(steps) if other is step)


def add_step(quest, text, kind='other', together=False, every_days=None):
    """Add a step at the end: after everything, or `together` with the last one."""
    text = clean_text(text, 'A step needs some words')
    check_kind(kind)
    recurring = quest.line == 'recurring'
    if quest.habit:
        raise ValueError('A habit is one thing. Make it a list of chores to add more')
    if every_days is not None:
        every_days = clean_every(every_days)
    elif recurring:
        every_days = model.DEFAULT_EVERY_DAYS
    step = model.Step(make_id(text, {other.id for other in quest.steps}, 'step'), text,
                      kind=kind, every_days=every_days)
    steps, with_above = read_chain(quest)
    write_chain(quest, steps + [step], with_above + [bool(together or recurring)])
    return step


def edit_step(quest, step_id, text=None, kind=None, every_days=None, weight=None):
    """Change what is given and leave the rest; return the step."""
    step = model.find_step(quest, step_id)
    if text is not None:
        text = clean_text(text, 'A step needs some words')
    if kind is not None:
        check_kind(kind)
    if every_days is not None:
        every_days = clean_every(every_days)
    if weight is not None and weight not in model.STEP_WEIGHTS:
        raise ValueError('How much a chore matters is 1, 2 or 3')
    step.weight = step.weight if weight is None else weight
    step.text = step.text if text is None else text
    step.kind = step.kind if kind is None else kind
    step.every_days = step.every_days if every_days is None else every_days
    return step


def remove_step(quest, step_id):
    """Take a step out; return (index, step). The other steps keep their layers' order."""
    if quest.habit:
        raise ValueError('A habit is one thing to do, so there is no step to remove')
    steps, with_above = read_chain(quest)
    place = find_place(quest, steps, step_id)
    step = steps.pop(place)
    starts_layer = not with_above.pop(place)
    if starts_layer and place < len(steps):
        with_above[place] = False    # the next step now starts the layer, not the one above it
    write_chain(quest, steps, with_above)
    return place, step


def move_step(quest, step_id, by):
    """Swap a step with its neighbour: by is -1 (up) or 1 (down).

    The shape of the chain stays and the two steps trade places in it, so
    moving inside an "any time" group never breaks the group.
    """
    if by not in (-1, 1):
        raise ValueError('A step moves up or down one place at a time')
    steps, with_above = read_chain(quest)
    place = find_place(quest, steps, step_id)
    other = place + by
    if not 0 <= other < len(steps):
        raise ValueError('“%s” is already %s' % (steps[place].text, 'first' if by < 0 else 'last'))
    steps[place], steps[other] = steps[other], steps[place]
    write_chain(quest, steps, with_above)


def joined(quest, step_id):
    """True when the step can be done in any order with the one above it."""
    steps, with_above = read_chain(quest)
    place = find_place(quest, steps, step_id)
    return place > 0 if quest.line == 'recurring' else with_above[place]


def set_joined(quest, step_id, on):
    """Make a step "any time with the one above" (on) or "then" (off)."""
    steps, with_above = read_chain(quest)
    place = find_place(quest, steps, step_id)
    if quest.line == 'recurring':
        raise ValueError('The steps of a recurring quest can always be done in any order')
    if on and place == 0:
        raise ValueError('“%s” is the first step, so there is nothing above it to go with'
                         % (steps[0].text,))
    with_above[place] = bool(on)
    write_chain(quest, steps, with_above)
