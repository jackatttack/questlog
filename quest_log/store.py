"""Quest Log's save file: load and save quests, tag colours and the theme.

Role: store · Part of: quest_log/store

One JSON file (DATA_FILE). load() returns Data; a missing file starts
from starter() quests so the pages have something to show. save() checks
that what it is about to write can be read back, writes a temp file, then
swaps it in with os.replace, so a crash never leaves half a file.

A file that cannot be read, or that a newer Quest Log wrote, is never
written over: load() and save() raise ValueError with a sentence for the
person. Two copies are kept beside the log:

    quests.v1.json       the version 1 file, copied once before a newer version replaces it
    quests.backup.json   the log as it was before today's first save

To undo a bad day by hand, close Quest Log and copy the backup over
quests.json.

File shape:

    {"version": 3, "theme": "hearth",
     "tags": {"House": "#5b8f41"},
     "quests": [model.to_dict(quest), ...],
     "shopping": shopping.to_dict(basket),
     "examples": false}

Version 1 had no recurring steps and version 2 no habits or shopping. Both
load as they are and are written as version 3 at the next save.
"""
import datetime
import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path

from quest_log import model, shopping

# ---- Settings (editable) ---------------------------------------------

DATA_FILE = Path('~/Documents/library/quest_log/quests.json').expanduser()  # the log on this device
PALETTE = (         # colours for new tags; each shows up on the cards of all three themes
    '#5b8f41',      # green
    '#b8702a',      # amber
    '#4783c5',      # blue
    '#b0608f',      # plum
    '#94801f',      # gold
    '#368f8b',      # teal
    '#8a72c8',      # violet
    '#c8604f',      # coral
    '#7a8290')      # slate
STARTER_TAGS = {'House': '#5b8f41', 'Purchases': '#b8702a', 'Dog': '#4783c5',
                'Admin': '#b0608f', 'Car': '#94801f'}                          # tag colours for a first open

# ---- Rules (do not tune) ---------------------------------------------

FILE_VERSION = 3    # the shape save() writes; raise it only when the shape changes, and keep load() reading old ones


# ---- Shapes -------------------------------------------------------------

@dataclass
class Data:
    quests: list            # model.Quest objects, in stored order
    tags: dict              # tag name -> colour (#rrggbb)
    theme: str = 'hearth'   # the look, a key in pages.THEMES
    path: Path = None       # the file it came from and saves to
    shopping: object = field(default_factory=shopping.Basket)    # the shopping list and the meals
    examples: bool = False  # True while the quests of a first open are still in the log


# ---- Starter quests -------------------------------------------------------

def starter(today):
    """Example quests for a first open: layers, a deadline, a shuffle, recurring."""
    soon = (model.parse_day(today) + datetime.timedelta(days=10)).isoformat()
    Step, Quest = model.Step, model.Quest
    quests = [
        Quest('spare-room', 'Sort the spare room', 'main', pinned=True, tags=['House'], steps=[
            Step('empty', 'Empty the shelves', 1, 'home'),
            Step('books', 'Sort the books', 2, 'home'),
            Step('charity', 'Bag up the charity pile', 2, 'home'),
            Step('drop', 'Drop the bags at the charity shop', 3, 'errand'),
            Step('hoover', 'Hoover', 3, 'home')]),
        Quest('kettle', 'Buy a new kettle', 'side', pinned=True, tags=['Purchases'], steps=[
            Step('order', 'Order the kettle', 1, 'purchase')]),
        Quest('dog-jab', "Dog's booster jab", 'main', pinned=True, tags=['Dog'], steps=[
            Step('call', 'Phone the vet', 1, 'phone'),
            Step('visit', 'Take the dog in', 2, 'errand')]),
        Quest('insurance', 'Renew car insurance', 'main', tags=['Car', 'Admin'],
              deadline=soon, lead_days=14, steps=[
            Step('quotes', 'Get three quotes', 1, 'online'),
            Step('mileage', 'Check the mileage', 1, 'other'),
            Step('renew', 'Renew the policy', 2, 'online')]),
        Quest('bedroom', 'Paint the bedroom', 'side', tags=['House'], steps=[
            Step('colour', 'Choose a colour', 1, 'other'),
            Step('paint', 'Buy paint and brushes', 2, 'purchase'),
            Step('walls', 'Paint the walls', 3, 'home')]),
        Quest('garage', 'Sort the garage', 'main', shuffle=True, tags=['House'], steps=[
            Step('sweep', 'Sweep the floor', 1, 'home'),
            Step('tools', 'Hang up the tools', 1, 'home'),
            Step('boxes', 'Flatten the old boxes', 1, 'home'),
            Step('shelf', 'Fix the wobbly shelf', 1, 'home')]),
        Quest('clean-house', 'Clean the house', 'recurring', tags=['House'], steps=[
            Step('bathroom', 'Clean the bathroom', 1, 'home', every_days=14),
            Step('fridge', 'Clean out the fridge', 1, 'home', every_days=30),
            Step('hoover', 'Hoover', 1, 'home', every_days=7)]),
        Quest('exercise', 'Get some exercise', 'recurring', habit=True, rest_days=[6], steps=[
            Step('exercise', 'Get some exercise', 1, every_days=3)]),
    ]
    basket = shopping.Basket()
    chilli = shopping.new_meal(basket, 'Chilli')
    for words in ('500g mince', '2 onions', '1 tin of kidney beans', '2 tins of tomatoes', '300g rice'):
        shopping.add_ingredient(chilli, words)
    return Data(quests=quests, tags=dict(STARTER_TAGS), shopping=basket, examples=True)


def clear_examples(data):
    """Take the first open's quests and meal out, and leave anything the person made."""
    first = starter('2027-01-01')
    ids, meals = {quest.id for quest in first.quests}, {meal.id for meal in first.shopping.meals}
    data.quests = [quest for quest in data.quests if quest.id not in ids]
    data.shopping.meals = [meal for meal in data.shopping.meals if meal.id not in meals]
    data.examples = False
    prune_tags(data)


# ---- Tag colours ------------------------------------------------------------

def tag_colour(data, name):
    """The tag's colour; a tag without one gets the least used of PALETTE, kept in data.tags."""
    if name not in data.tags:
        same = [colour for other, colour in data.tags.items()
                if model.tag_key(other) == model.tag_key(name)]
        data.tags[name] = same[0] if same else least_used_colour(data.tags.values())
    return data.tags[name]


def least_used_colour(colours):
    """The PALETTE colour fewest of `colours` look like; ties go to the first listed."""
    # Nearest, not equal: version 1's colours are close to these but not the same.
    used = [nearest_colour(colour) for colour in colours]
    return min(PALETTE, key=used.count)


def nearest_colour(colour):
    """The PALETTE colour closest to #rrggbb, or None when it is written another way."""
    if not re.fullmatch('#[0-9a-fA-F]{6}', str(colour)):
        return None

    def parts(text):
        return [int(text[at:at + 2], 16) for at in (1, 3, 5)]

    return min(PALETTE, key=lambda other: sum((a - b) ** 2 for a, b in zip(parts(colour), parts(other))))


def colour_tags(data):
    """Give every tag in use a colour."""
    for quest in data.quests:
        for tag in quest.tags:
            tag_colour(data, tag)


def prune_tags(data):
    """Forget the colours of tags no quest uses."""
    used = {model.tag_key(tag) for quest in data.quests for tag in quest.tags}
    for name in [name for name in data.tags if model.tag_key(name) not in used]:
        del data.tags[name]


# ---- Load ---------------------------------------------------------------------

def load(path=None, today=None):
    """The saved log, or the starter quests when there is no file yet."""
    path = Path(path) if path else DATA_FILE
    if not path.exists():
        data = starter(today or datetime.date.today().isoformat())
        data.path = path
        return data
    raw = read_file(path)
    try:
        data = read_raw(raw, path)
    except ValueError as error:
        raise unreadable(path, error)
    colour_tags(data)
    return data


def read_file(path):
    """The file as plain data, its version checked; ValueError if this app must not touch it."""
    try:
        raw = json.loads(path.read_bytes().decode('utf-8'))
        version = raw.get('version', 1)
    except (OSError, ValueError, AttributeError, RecursionError) as error:
        raise unreadable(path, error)
    if not model.is_whole(version, 1):
        raise unreadable(path, 'its version is %r' % (version,))
    if version > FILE_VERSION:
        raise ValueError('%s was saved by a newer Quest Log. Update Quest Log on this device, '
                         'then open it again. Nothing was changed.' % path.name)
    return raw


def read_raw(raw, path):
    """Plain file data as Data; ValueError if any part does not fit."""
    try:
        quests = [model.from_dict(quest) for quest in raw.get('quests', [])]
        return Data(quests=quests, tags=dict(raw.get('tags', {})),
                    theme=raw.get('theme', 'hearth'), path=path,
                    shopping=shopping.from_dict(raw.get('shopping') or {}), examples=raw.get('examples') is True)
    except (TypeError, ValueError) as error:
        raise ValueError('something in it does not fit: %s' % error)


def unreadable(path, error):
    backup = beside(path, 'backup')
    hint = ' An earlier copy is in %s beside it.' % backup.name if backup.exists() else ''
    return ValueError('Quest Log could not read %s (%s). Fix or move the file; '
                      'nothing was written.%s' % (path, error, hint))


# ---- Save ---------------------------------------------------------------------

def save(data):
    """Write the log safely, keeping the copies described at the top.

    ValueError means nothing was written and the last save is still there.
    """
    path = Path(data.path or DATA_FILE)
    colour_tags(data)
    try:
        content = to_bytes(data)
        read_raw(json.loads(content), path)    # never write a file that load() would refuse
    except (TypeError, ValueError) as error:
        raise ValueError('That change could not be saved (%s). The last save is safe.' % error)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            keep_copies(path)
        put_file(path, content)
    except OSError as error:
        raise ValueError('That change could not be saved (%s). The last save is safe.'
                         % (error.strerror or error))


def to_bytes(data):
    raw = {'version': FILE_VERSION, 'theme': data.theme, 'tags': data.tags,
           'quests': [model.to_dict(quest) for quest in data.quests],
           'shopping': shopping.to_dict(data.shopping), 'examples': data.examples}
    try:
        return (json.dumps(raw, indent=1, ensure_ascii=False) + '\n').encode('utf-8')
    except UnicodeEncodeError:    # half an emoji: written as \ud83d it still saves and loads
        return (json.dumps(raw, indent=1) + '\n').encode('utf-8')


def beside(path, word):
    """quests.json -> quests.<word>.json in the same folder."""
    return path.with_name('%s.%s%s' % (path.stem, word, path.suffix))


def keep_copies(path):
    """Copy the file about to be replaced, when a copy is due."""
    raw = read_file(path)    # refuses a damaged or newer file, so it is neither copied nor replaced
    old = beside(path, 'v1')
    if raw.get('version', 1) == 1 and not old.exists():
        put_file(old, path.read_bytes())
    backup = beside(path, 'backup')
    if backup_is_due(backup):
        put_file(backup, path.read_bytes())


def backup_is_due(backup):
    """True once a day. A date far ahead means the clock was wrong, so that copy counts as old."""
    if not backup.exists():
        return True
    kept = datetime.date.fromtimestamp(backup.stat().st_mtime)
    age = (datetime.date.today() - kept).days
    return age > 0 or age < -1


def put_file(path, content):
    """Write the whole file or nothing: temp file first, then swap it in."""
    temp = path.with_suffix('.tmp')
    with open(temp, 'wb') as out:
        out.write(content)
        out.flush()
        os.fsync(out.fileno())    # on the disk before the swap, in case the phone dies now
    os.replace(temp, path)
