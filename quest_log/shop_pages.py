"""Quest Log's shopping list and its meals, as HTML.

Role: present · Part of: quest_log/shop_pages · Pure

render_list draws what to buy, the meals and what is in the basket already;
render_meal draws one meal and what it takes. Taps, on top of pages.py's:

    buy value · shop_clear · meal value · meal_add value · meal_delete value
    ingredient_remove value

Fields: 'shop:s:list' one more thing to buy, 'meal:s:new' a new meal's name,
'mealname:s:ID' and 'ingredient:s:ID' on the page of the meal ID. The s says
they are the shopping list's; edit_pages.split_key reads them.
"""
from quest_log import pages, shopping
from quest_log.pages import esc


def field(kind, owner, placeholder, value='', again=False):
    from editorkit.web import fields    # late: the rest needs no editorkit
    return fields.text('%s:s:%s' % (kind, owner), value, placeholder, again=again)


def render_item(item):
    """One thing: its box, its name, how much."""
    return ('<div class="ql-step%s"><span class="ql-box" data-ql="buy" data-value="%s"></span>'
            '<span class="ql-text">%s</span><span class="ql-amount">%s</span></div>'
            % (' ql-done' if item.bought else '', esc(item.id), esc(item.name), esc(shopping.amount_words(item))))


def render_to_buy(basket):
    items = shopping.to_buy(basket)
    if not items:
        words = 'That is everything.' if basket.items else 'Nothing to buy. Try “500g mince” or “2 tins of beans”.'
        return pages.empty(words)
    return '<div class="ql-group">%s</div>' % ''.join(map(render_item, items))


def render_meals(basket):
    """Each meal: open it, or add all it takes."""
    rows = ''.join(
        '<div class="ql-meal"><span class="ql-meal-name" data-ql="meal" data-value="%s"><b>%s</b><i>%s</i></span>'
        '<span class="ql-button ql-on" data-ql="meal_add" data-value="%s">Add</span></div>'
        % (esc(meal.id), esc(meal.name), things(len(meal.items)), esc(meal.id)) for meal in basket.meals)
    return '<div class="ql-group">%s</div>' % rows if rows else ''


def things(count):
    return '%d thing%s' % (count, '' if count == 1 else 's')


def render_bought(basket):
    done = shopping.bought(basket)
    if not done:
        return ''
    return (pages.section('In the basket', '<div class="ql-group">%s</div>' % ''.join(map(render_item, done)))
            + '<div class="ql-buttons"><span class="ql-button" data-ql="shop_clear">Clear the basket</span></div>')


def render_list(basket, back_label):
    """The whole shopping page."""
    return ''.join([
        pages.render_back(back_label), '<div class="ql-page-title">Shopping</div>',
        '<div class="ql-add">%s</div>' % field('shop', 'list', 'Add something', again=True),
        '<div id="ql-to-buy">%s</div><div id="ql-bought">%s</div>' % (render_to_buy(basket), render_bought(basket)),
        pages.section('Meals', '<div id="ql-meals">%s</div>' % render_meals(basket)),
        '<div class="ql-add">%s</div>' % field('meal', 'new', 'New meal, then what it takes')])


def render_ingredients(meal):
    if not meal.items:
        return pages.empty('What does it take? Try “2 onions” or “500g mince”.')
    return '<div class="ql-group">%s</div>' % ''.join(
        '<div class="ql-step"><span class="ql-text">%s</span><span class="ql-amount">%s</span>'
        '<span class="ql-remove" data-ql="ingredient_remove" data-value="%s">✕</span></div>'
        % (esc(item.name), esc(shopping.amount_words(item)), esc(item.id)) for item in meal.items)


def render_meal(meal, back_label):
    return ''.join([
        pages.render_back(back_label), '<div class="ql-page-title">Meal</div>',
        '<div class="ql-form"><div class="ql-title-field">%s</div>' % field('mealname', meal.id, 'What is the meal?', meal.name),
        pages.section('What it takes', '<div id="ql-ingredients">%s</div>' % render_ingredients(meal)),
        '<div class="ql-add">%s</div></div>' % field('ingredient', meal.id, 'Add an ingredient', again=True),
        '<div class="ql-buttons"><span class="ql-button ql-on" data-ql="meal_add" data-value="%s">'
        'Add it all to the shopping</span></div>' % esc(meal.id),
        '<div class="ql-delete"><span class="ql-button" data-ql="meal_delete" data-value="%s">Delete this meal</span></div>'
        % esc(meal.id)])
