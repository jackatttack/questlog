"""Quest Log's shopping list: things to buy, and meals that add their own.

Role: contracts, clean · Part of: quest_log/core · Pure

    basket = Basket()
    add_typed(basket, '500g mince')        one more thing to buy
    meal = new_meal(basket, 'Chilli')
    add_ingredient(meal, '2 onions')
    add_meal(basket, meal.id)              all of its quantities join the list

Quantities add up: 2 onions and 1 onion make 3, 500g and 1kg make 1.5 kg.
Things only join when they are the same thing in the same sort of unit, and
only while the first is still to buy.

Errors are ValueError with a sentence that can be shown to the person.
"""
import re
from dataclasses import asdict, dataclass, field

# ---- Settings (editable) ---------------------------------------------

# Every spelling of a unit: (what it is kept in, how many of those it is worth).
UNITS = {'g': ('g', 1), 'gram': ('g', 1), 'grams': ('g', 1), 'kg': ('g', 1000), 'kilo': ('g', 1000), 'kilos': ('g', 1000),
         'ml': ('ml', 1), 'l': ('ml', 1000), 'litre': ('ml', 1000), 'litres': ('ml', 1000),
         'tin': ('tin', 1), 'tins': ('tin', 1), 'can': ('tin', 1), 'cans': ('tin', 1),
         'pack': ('pack', 1), 'packs': ('pack', 1), 'packet': ('pack', 1), 'packets': ('pack', 1),
         'bag': ('bag', 1), 'bags': ('bag', 1), 'bottle': ('bottle', 1), 'bottles': ('bottle', 1),
         'jar': ('jar', 1), 'jars': ('jar', 1), 'box': ('box', 1), 'boxes': ('box', 1),
         'bunch': ('bunch', 1), 'bunches': ('bunch', 1), 'clove': ('clove', 1), 'cloves': ('clove', 1),
         'tsp': ('tsp', 1), 'tbsp': ('tbsp', 1)}
BIG = {'g': 'kg', 'ml': 'litre'}                         # shown once there are 1000 or more
PLURALS = {'box': 'boxes', 'bunch': 'bunches', 'tsp': 'tsp', 'tbsp': 'tbsp'}    # the rest add an s
FRACTIONS = {'½': 0.5, '¼': 0.25, '¾': 0.75}

AMOUNT = re.compile(r'^(\d{1,3}/\d{1,3}|\d{1,6}(?:\.\d{1,3})?|[½¼¾])(\s*)(?:[x×]\s+)?(.+)$', re.IGNORECASE)


# ---- Shapes ----------------------------------------------------------

@dataclass
class Item:
    id: str                 # unique in its list
    name: str               # 'onions'
    amount: float = None    # how many, or how much of unit; None when nobody said
    unit: str = ''          # a unit from UNITS, or '' for plain numbers
    bought: bool = False    # ticked, on the shopping list


@dataclass
class Meal:
    id: str                                      # unique among the meals
    name: str                                    # 'Chilli'
    items: list = field(default_factory=list)    # what it takes, as Items


@dataclass
class Basket:
    items: list = field(default_factory=list)    # Items, in the order added
    meals: list = field(default_factory=list)    # Meals, in the order made


# ---- Words and amounts -----------------------------------------------

def tidy(text, problem):
    whole = str(text).encode('utf-8', 'ignore').decode('utf-8')    # half an emoji cannot be saved to a file
    whole = ' '.join(whole.split())
    if not whole:
        raise ValueError(problem)
    return whole


def read_number(text):
    if text in FRACTIONS:
        return FRACTIONS[text]
    if '/' in text:
        top, bottom = text.split('/')
        return float(top) / float(bottom) if float(bottom) else None
    return float(text)


def parse(text):
    """(name, amount, unit): '500g mince', '2 tins of beans', '3 onions', 'milk'."""
    text = tidy(text, 'Write what to buy')
    found = AMOUNT.match(text)
    amount = read_number(found.group(1)) if found else None
    if not amount:
        return text, None, ''
    first, _, rest = found.group(3).partition(' ')
    kept, worth = UNITS.get(first.lower(), ('', 1))
    if not kept or not rest.strip():
        # A number run into a word that is no unit is part of the name, as in 7up.
        return (found.group(3), amount, '') if found.group(2) else (text, None, '')
    name = re.sub(r'^of\s+', '', rest.strip(), flags=re.IGNORECASE)
    return name or rest.strip(), amount * worth, kept


def number_words(number):
    return ('%.2f' % number).rstrip('0').rstrip('.')


def amount_words(item):
    """'3', '1.5 kg', '2 tins', or '' when there is no amount."""
    if item.amount is None:
        return ''
    if not item.unit:
        return number_words(item.amount)
    if item.unit in BIG:
        if item.amount < 1000:
            return '%s %s' % (number_words(item.amount), item.unit)
        big, number = BIG[item.unit], item.amount / 1000.0
        return '%s %s%s' % (number_words(number), big, 's' if big == 'litre' and number != 1 else '')
    many = item.unit if item.amount <= 1 else PLURALS.get(item.unit, item.unit + 's')
    return '%s %s' % (number_words(item.amount), many)


def same_thing(name):
    """What two spellings share: onion and Onions, potato and potatoes."""
    word = name.casefold()
    if word.endswith('oes'):
        return word[:-2]
    return word[:-1] if word.endswith('s') and not word.endswith('ss') else word


# ---- Lists of things ---------------------------------------------------

def next_id(taken, start):
    number = 1
    while '%s%d' % (start, number) in taken:
        number += 1
    return '%s%d' % (start, number)


def put(items, name, amount, unit):
    """Add to a list, or to the line already there for the same thing."""
    for item in items:
        if (not item.bought and same_thing(item.name) == same_thing(name) and item.unit == unit
                and (item.amount is None) == (amount is None)):
            if amount is not None:
                item.amount += amount
            return item
    item = Item(next_id({item.id for item in items}, 'i'), name, amount, unit)
    items.append(item)
    return item


def find(items, item_id, words='That is no longer on the list'):
    for item in items:
        if item.id == item_id:
            return item
    raise ValueError(words)


def add_typed(basket, text):
    return put(basket.items, *parse(text))


def tick(basket, item_id):
    """Bought, or not after all."""
    item = find(basket.items, item_id)
    item.bought = not item.bought
    return item


def to_buy(basket):
    return [item for item in basket.items if not item.bought]


def bought(basket):
    return [item for item in basket.items if item.bought]


def clear_bought(basket):
    basket.items = to_buy(basket)


# ---- Meals -------------------------------------------------------------

def new_meal(basket, name):
    name = tidy(name, 'A meal needs a name')
    meal = Meal(next_id({meal.id for meal in basket.meals}, 'm'), name)
    basket.meals.append(meal)
    return meal


def find_meal(basket, meal_id):
    return find(basket.meals, meal_id, 'That meal is no longer in the log')


def rename_meal(meal, name):
    meal.name = tidy(name, 'A meal needs a name')


def add_ingredient(meal, text):
    return put(meal.items, *parse(text))


def remove_ingredient(meal, item_id):
    meal.items.remove(find(meal.items, item_id))


def remove_meal(basket, meal_id):
    basket.meals.remove(find_meal(basket, meal_id))


def add_meal(basket, meal_id):
    """Put everything a meal takes on the list; return the meal."""
    meal = find_meal(basket, meal_id)
    if not meal.items:
        raise ValueError('“%s” has nothing in it yet. Open it and add what it takes' % meal.name)
    for item in meal.items:
        put(basket.items, item.name, item.amount, item.unit)
    return meal


# ---- JSON shapes ---------------------------------------------------------

def to_dict(basket):
    return asdict(basket)


def read_items(rows):
    items = [Item(**row) for row in rows]
    for item in items:
        if not isinstance(item.name, str) or not item.name.strip() or not isinstance(item.unit, str):
            raise ValueError('something on the shopping list has no name')
        if item.amount is not None and (isinstance(item.amount, bool) or not isinstance(item.amount, (int, float))
                                        or not 0 < item.amount < 1e12):
            raise ValueError('the amount of “%s” is not a number' % item.name)
    if len({item.id for item in items}) != len(items):
        raise ValueError('two things on the shopping list share an id')
    return items


def from_dict(data):
    """A checked Basket from plain data; ValueError says what does not fit."""
    try:
        meals = [Meal(row['id'], row['name'], read_items(row.get('items', []))) for row in data.get('meals', [])]
        basket = Basket(read_items(data.get('items', [])), meals)
    except (TypeError, KeyError, AttributeError) as error:
        raise ValueError('the shopping list does not fit its shape: %s' % error)
    if any(not isinstance(meal.name, str) or not meal.name.strip() for meal in meals):
        raise ValueError('a meal has no name')
    if len({meal.id for meal in meals}) != len(meals):
        raise ValueError('two meals share an id')
    return basket
