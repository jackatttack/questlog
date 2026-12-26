"""Quest Log's window: shows the pages and acts on taps and typing.

Role: run · Part of: quest_log/app · Entry

main() opens one editorkit window holding a tiles.Cards page. Every tap
arrives as an ekSend('ql', {...}) message (web/page.js) and every piece of
typing as a field commit (editorkit.web.fields). App changes the quests
through quest_log.model, saves through quest_log.store, and says what to
draw. The page decides nothing.

App itself never imports editorkit, so tests drive it headless:

    receive(message)         act on a tap; True keeps the scroll position
    field(key, text, how)    keep what was typed
    take_updates()           small changes that leave the keyboard up, or None
                             when the whole page should be drawn from render()
    render()                 the whole page as HTML
    chrome()                 what shows round the page: the + button and the note

A page being typed in is never redrawn whole: field() only ever leaves
small updates. Before a tap is sent, page.js makes the field in use send
its text, so typing always arrives before the tap that leaves the page.
"""
import copy
import datetime
import traceback
from dataclasses import dataclass
from pathlib import Path

from quest_log import edit_pages, model, pages, shop_pages, shopping, store

HERE = Path(__file__).resolve().parent

# ---- Settings (editable) ---------------------------------------------

WINDOW_KEY = 'quest_log.app'      # the window's remembered place and size
TAB_NAMES = dict(pages.TABS)


# ---- Shapes ------------------------------------------------------------------

@dataclass
class Before:
    """The log as it was before a tick or a delete, for Undo."""
    quests: list      # copies of every quest
    tags: dict        # tag colours
    trail: list       # the pages open at the time
    basket: object    # the shopping list and the meals
    examples: bool    # whether the first open's examples were still there


# ---- State between taps -----------------------------------------------------

class App:
    """Which page shows, the loaded log, and one-shot effects for the next draw."""

    def __init__(self, data_path=None, today=None):
        self.fixed_today = today            # tests pass a date; None means the real clock
        self.data = store.load(data_path, self.today())
        if self.data.theme not in pages.THEMES:
            self.data.theme = pages.THEMES[0]
        self.tab = 'active'                 # the tab showing, a key of TAB_NAMES
        self.trail = []                     # pages opened over the tab: ('quest', id), ('tag', name), ('form', id or None), ('shop', None), ('meal', id)
        self.form = None                    # the New or Edit page's state while it is open
        self.drafts = {}                    # number of each new quest -> its quest id once it has a title
        self.before = None                  # what Undo would bring back
        self.arrived = None                 # quest whose next stage just appeared
        self.celebrate = None               # quest just finished, shown once
        self.note = None                    # words for the note, until the next tap
        self.note_action = None             # the note's button: (label, message, quest id)
        self.patches = {}                   # selector -> (HTML, whether to replace the element too)
        self.field_texts = {}               # field name -> text to put in it
        self.go_to = None                   # field to start on after a page was opened by typing

    def today(self):
        return self.fixed_today or datetime.date.today().isoformat()

    def quest(self, quest_id):
        return model.find_quest(self.data.quests, quest_id)

    def save(self):
        store.save(self.data)

    # ---- Undo --------------------------------------------------------------

    def look_back(self):
        """A copy of everything, taken before a change that Undo can take back."""
        return Before(copy.deepcopy(self.data.quests), dict(self.data.tags), list(self.trail),
                      copy.deepcopy(self.data.shopping), self.data.examples)

    def offer_undo(self, words, before):
        self.before = before
        self.note, self.note_action = words, ('Undo', 'undo', None)

    def undo(self, before):
        if before is None:
            raise ValueError('There is nothing to undo')
        self.data.quests, self.data.tags = before.quests, before.tags
        self.data.shopping, self.data.examples = before.basket, before.examples
        # After undoing a delete the page it was deleted from opens again.
        self.trail = before.trail
        self.save()
        return True

    # ---- Taps -------------------------------------------------------------

    def receive(self, message):
        """Act on one page message; return True to keep the scroll position.

        A broken rule (ValueError) becomes the note instead of a crash. Undo
        lasts until the next message, whatever it is.
        """
        self.patches, self.field_texts = {}, {}
        self.arrived = self.celebrate = self.note = self.note_action = None
        before, self.before = self.before, None
        armed = self.form.armed if self.form else False
        if self.form:
            self.form.armed = False
        try:
            if message.get('do') == 'undo':
                return self.undo(before)
            if message.get('do') == 'delete':
                return self.delete(armed)
            return self.handle(message)
        except ValueError as error:
            self.note, self.note_action = str(error), None
            return True

    def handle(self, message):
        what = message.get('do')
        quest_id = message.get('quest')
        if what in EDITS:
            return EDITS[what](self, self.form_quest(), message.get('step'), message.get('value'))
        if what in SHOPPING:
            return SHOPPING[what](self, message.get('value'))
        if what == 'fresh':
            return self.start_afresh()
        if what == 'tick':
            return self.tick(quest_id, message.get('step'))
        if what == 'finish':
            return self.finish(quest_id)
        if what == 'untick':
            model.untick_step(self.quest(quest_id), message.get('step'))
            self.save()
            return True
        if what == 'look':
            self.quest(quest_id)
            return self.open_page('quest', quest_id)
        if what == 'tag':
            return self.open_page('tag', message.get('value'))
        if what == 'new':
            return self.open_new()
        if what == 'edit':
            return self.open_edit(quest_id)
        if what == 'every_next':
            return self.every_next(message.get('value'))
        if what == 'line':
            return self.pick_line(message.get('value'))
        if what == 'back':
            return self.back()
        if what == 'tab':
            return self.show_tab(message.get('tab'))
        if what == 'pin':
            return self.toggle_pin(quest_id)
        if what == 'theme':
            index = pages.THEMES.index(self.data.theme)
            self.data.theme = pages.THEMES[(index + 1) % len(pages.THEMES)]
            self.save()
            return True
        raise ValueError('Quest Log does not know the message %r' % (what,))

    # ---- Moving between pages ------------------------------------------------

    def open_page(self, kind, name):
        """Open a page over this one. One already on the trail is gone back
        to, so quest, tag, quest never builds up a long way home."""
        page = (kind, name)
        self.trail = self.trail[:self.trail.index(page)] if page in self.trail else self.trail
        self.trail = self.trail + [page]
        return False

    def show_tab(self, tab):
        if tab not in TAB_NAMES:
            raise ValueError('There is no %r tab' % (tab,))
        self.tab, self.trail, self.form = tab, [], None
        return False

    def back(self):
        form, self.form = self.form, None
        self.trail = self.trail[:-1]
        if form is not None and form.quest_id:
            store.prune_tags(self.data)
            self.save()
            if form.draft is not None:
                self.say_where(self.quest(form.quest_id))
        return False

    def back_label(self):
        """The name of the page Back goes to."""
        if len(self.trail) < 2:
            return TAB_NAMES[self.tab]
        kind, name = self.trail[-2]
        if kind == 'quest':
            return self.quest(name).title
        return 'Shopping' if kind == 'shop' else name

    def start_afresh(self):
        before = self.look_back()
        store.clear_examples(self.data)
        self.save()
        self.offer_undo('The examples are gone', before)
        return False

    # ---- Shopping -----------------------------------------------------------

    def open_shop(self, value):
        return self.open_page('shop', None)

    def buy(self, item_id):
        shopping.tick(self.data.shopping, item_id)
        self.save()
        return True

    def clear_basket(self, value):
        before = self.look_back()
        shopping.clear_bought(self.data.shopping)
        self.save()
        self.offer_undo('Basket cleared', before)
        return True

    def open_meal(self, meal_id):
        shopping.find_meal(self.data.shopping, meal_id)
        return self.open_page('meal', meal_id)

    def add_meal(self, meal_id):
        before = self.look_back()
        meal = shopping.add_meal(self.data.shopping, meal_id)
        self.save()
        self.offer_undo('Added %s for “%s”' % (shop_pages.things(len(meal.items)), meal.name), before)
        return True

    def delete_meal(self, meal_id):
        before = self.look_back()
        meal = shopping.find_meal(self.data.shopping, meal_id)
        shopping.remove_meal(self.data.shopping, meal_id)
        self.trail = [page for page in self.trail if page != ('meal', meal_id)]
        self.save()
        self.offer_undo('Deleted “%s”' % meal.name, before)
        return False

    def remove_ingredient(self, item_id):
        meal = shopping.find_meal(self.data.shopping, self.trail[-1][1] if self.trail else None)
        before = self.look_back()
        shopping.remove_ingredient(meal, item_id)
        self.save()
        self.offer_undo('Removed from “%s”' % meal.name, before)
        return True

    def type_shopping(self, key, kind, owner, text, how):
        """A field on the shopping pages. owner is a meal's id, 'list' or 'new'."""
        basket = self.data.shopping
        if kind == 'mealname':
            meal = shopping.find_meal(basket, owner)
            if not text.strip():
                self.field_texts[key] = meal.name
            elif text != meal.name:
                shopping.rename_meal(meal, text)
                self.changed()
            return
        if not text.strip():
            return
        if kind == 'shop':
            shopping.add_typed(basket, text)
            self.patch('#ql-to-buy', shop_pages.render_to_buy(basket))
        elif kind == 'ingredient':
            meal = shopping.find_meal(basket, owner)
            shopping.add_ingredient(meal, text)
            self.patch('#ql-ingredients', shop_pages.render_ingredients(meal))
        elif kind == 'meal':
            meal = shopping.new_meal(basket, text)
            if how == 'return':     # on to what it takes; just leaving the field stays put
                self.open_page('meal', meal.id)
                self.go_to = 'ingredient:s:' + meal.id
            self.patch('#ql-meals', shop_pages.render_meals(basket))
        self.changed()
        if how == 'leave':
            self.field_texts[key] = ''

    def say_where(self, quest):
        """After writing a quest down: where it went, and a pin if there is room."""
        if quest.line == 'recurring':
            self.note = ('“%s” has its own bar on Active.' if quest.steps else
                         '“%s” is in Recurring. Its bar joins Active once it has a step.') % quest.title
            return
        self.note = '“%s” is in %s.' % (quest.title, TAB_NAMES[quest.line])
        if not quest.pinned and len(model.pinned_quests(self.data.quests)) < model.MAX_PINNED:
            self.note_action = ('Pin to Active', 'pin', quest.id)

    # ---- Ticking and pins ---------------------------------------------------

    def tick(self, quest_id, step_id):
        quest = self.quest(quest_id)
        before = self.look_back()
        text = model.find_step(quest, step_id).text
        model.tick_step(quest, step_id, self.today())
        return self.ticked(quest, text, before)

    def finish(self, quest_id):
        """Tick a quest that is only a title. It gets one step in the same
        words, because the model counts a quest as done by its steps."""
        quest = self.quest(quest_id)
        if quest.steps:
            raise ValueError('“%s” has steps now; tick those' % quest.title)
        before = self.look_back()
        step = model.add_step(quest, quest.title)
        model.tick_step(quest, step.id, self.today())
        return self.ticked(quest, quest.title, before)

    def ticked(self, quest, text, before):
        if model.is_complete(quest):
            quest.pinned = False    # a finished quest leaves Active (a design choice, 2026-12-13)
            self.celebrate = quest.id
        else:
            self.arrived = quest.id
        self.save()
        self.offer_undo('Ticked “%s”' % text, before)
        return True

    def toggle_pin(self, quest_id):
        if self.quest(quest_id).pinned:
            model.unpin_quest(self.data.quests, quest_id)
        else:
            model.pin_quest(self.data.quests, quest_id)
        self.save()
        return True

    # ---- Writing a quest down: taps ----------------------------------------

    def open_new(self):
        number = len(self.drafts) + 1
        self.drafts[number] = None
        self.form = edit_pages.Form(draft=number)
        return self.open_page('form', None)

    def open_edit(self, quest_id):
        self.quest(quest_id)
        self.form = edit_pages.Form(quest_id=quest_id)
        return self.open_page('form', quest_id)

    def form_quest(self):
        """The quest the open New or Edit page is about."""
        if self.form is None:
            raise ValueError('Open a quest and tap Edit first')
        if self.form.quest_id is None:
            raise ValueError('Give the quest a title first')
        return self.quest(self.form.quest_id)

    def pick_line(self, line):
        """Main, side or recurring. On a new quest the title field already has
        the keyboard by now, so only the parts around it change."""
        if self.form is None:
            raise ValueError('Open a quest and tap Edit first')
        if line not in model.QUEST_LINES:
            raise ValueError('Choose main, side or recurring for this quest')
        quest = self.quest(self.form.quest_id) if self.form.quest_id else None
        step_was_open = self.form.step_id is not None
        if quest is not None and quest.line != line:
            before = self.look_back()
            model.set_line(quest, line)
            self.form.fold = self.form.step_id = None
            self.save()
            if self.form.draft is None:
                self.offer_undo('Now in %s' % TAB_NAMES[line], before)
                return True
        self.form.line = line
        if step_was_open:
            return True     # the field for a new step is not on the page yet, so draw it
        self.patch('#ql-lines', edit_pages.render_lines(self.form, quest), outer=True)
        self.patch('#ql-steps', edit_pages.render_steps(self.form, quest))
        self.patch('#ql-every', edit_pages.render_every(self.form, quest))
        self.patch('#ql-extras', edit_pages.render_extras(self.form, quest, self.data.tags, self.today()))
        return True

    def delete(self, armed):
        quest = self.form_quest()
        if not armed:
            self.form.armed = True
            return True
        before = self.look_back()
        model.remove_quest(self.data.quests, quest.id)
        # Leave the edit page and the quest's own page behind it.
        self.trail = [page for page in self.trail if page[0] == 'tag']
        before.trail = [page for page in before.trail if page[0] != 'form']
        if ('quest', quest.id) not in before.trail:
            before.trail.append(('quest', quest.id))
        self.form = None
        store.prune_tags(self.data)
        self.save()
        self.offer_undo('Deleted “%s”' % quest.title, before)
        return False

    def step_open(self, quest, step_id, value):
        self.form.step_id = model.find_step(quest, step_id).id
        return True

    def step_shut(self, quest, step_id, value):
        self.form.step_id = None
        return True

    def step_remove(self, quest, step_id, value):
        before = self.look_back()
        _, step = model.remove_step(quest, step_id)
        self.form.step_id = None
        self.save()
        self.offer_undo('Removed “%s”' % step.text, before)
        return True

    def step_move(self, quest, step_id, value):
        model.move_step(quest, step_id, int(value))
        self.save()
        return True

    def step_join(self, quest, step_id, value):
        model.set_joined(quest, step_id, not model.joined(quest, step_id))
        self.save()
        return True

    def join_all(self, quest, step_id, value):
        for step in quest.steps[1:]:
            model.set_joined(quest, step.id, True)
        self.save()
        return True

    def step_kind(self, quest, step_id, value):
        model.edit_step(quest, step_id, kind=value)
        self.save()
        return True

    def step_every(self, quest, step_id, value):
        model.edit_step(quest, step_id, every_days=int(value))
        self.save()
        return True

    def toggle_fold(self, quest, step_id, value):
        self.form.fold = None if self.form.fold == value else value
        return True

    def toggle_tag(self, quest, step_id, value):
        if value in quest.tags:
            model.set_tags(quest, [tag for tag in quest.tags if tag != value])
        else:
            self.give_tag(quest, value)
        self.save()
        return True

    def give_tag(self, quest, name):
        """Add a tag, in the spelling already used if there is one."""
        known = {model.tag_key(tag): tag for tag in self.data.tags}
        name = known.get(model.tag_key(' '.join(name.split())), name)
        model.set_tags(quest, quest.tags + [name])
        for tag in quest.tags:
            store.tag_colour(self.data, tag)

    def choose_habit(self, quest, step_id, value):
        model.set_habit(quest, value == 'on')
        self.form.step_id = None
        self.save()
        return True

    def choose_rest(self, quest, step_id, value):
        model.set_rest_day(quest, int(value), int(value) not in quest.rest_days)
        self.save()
        return True

    def step_weight(self, quest, step_id, value):
        model.edit_step(quest, step_id, weight=int(value))
        self.save()
        return True

    def choose_deadline(self, quest, step_id, value):
        model.set_deadline(quest, value or None, quest.lead_days)
        self.save()
        return True

    def move_deadline(self, quest, step_id, value):
        moved = edit_pages.move_day(quest.deadline or self.today(), value, self.today())
        model.set_deadline(quest, moved, quest.lead_days)
        self.save()
        return True

    def choose_lead(self, quest, step_id, value):
        model.set_deadline(quest, quest.deadline, int(value))
        self.save()
        return True

    def choose_shuffle(self, quest, step_id, value):
        model.set_shuffle(quest, value == 'on')
        self.save()
        return True

    def every_next(self, value):
        """How often the next recurring step repeats; the keyboard stays up."""
        if self.form is None:
            raise ValueError('Open a quest and tap Edit first')
        quest = self.quest(self.form.quest_id) if self.form.quest_id else None
        self.form.every = int(value)
        self.patch('#ql-every', edit_pages.render_every(self.form, quest))
        return True

    # ---- Writing a quest down: typing ----------------------------------------

    def field(self, key, text, how):
        """Keep what was typed. how is 'return', 'leave' or 'typing' (a pause).

        Never asks for a redraw: that would take the keyboard away. A field
        may still send its last words after its page has gone, so the key,
        not the page showing, says which quest they belong to.
        """
        self.patches, self.field_texts = {}, {}
        try:
            kind, draft, quest_id, step_id = edit_pages.split_key(key)
            if kind in SHOP_FIELDS:
                self.type_shopping(key, kind, quest_id, text, how)
                return
            if draft is not None:
                quest_id = self.drafts.get(draft)
            quest = self.quest(quest_id) if quest_id else None
            if kind == 'title':
                self.type_title(key, quest, draft, text, how)
            elif kind == 'add':
                self.type_new_step(key, quest, draft, text, how)
            elif kind == 'step' and quest is not None:
                self.type_step(key, quest, step_id, text, how)
            elif kind == 'tag' and quest is not None:
                self.type_tag(key, quest, text, how)
        except ValueError as error:
            self.show_note(str(error))

    def form_for(self, draft=None, quest_id=None):
        """The open New or Edit page if it is about this draft or quest, else None."""
        form = self.form
        if form is None or (form.draft != draft if draft is not None else form.quest_id != quest_id):
            return None
        return form

    def changed(self):
        """Typing changed something: save it, and the last Undo is over."""
        self.save()
        if self.before is not None:
            self.before = self.note = self.note_action = None

    def type_title(self, key, quest, draft, text, how):
        if quest is None:
            if text.strip():
                self.start_quest(draft, text)
        elif not text.strip():
            if how != 'typing':     # a title cleared to write a better one is left alone until they go
                self.field_texts[key] = quest.title
                self.show_note('A quest needs a title, so the old one is back')
        elif text != quest.title:
            model.rename_quest(quest, text)
            self.changed()

    def start_quest(self, draft, title):
        """A new quest has its title: put it in the log and show the rest of the page."""
        form = self.form_for(draft=draft) or edit_pages.Form(draft=draft)
        quest = model.new_quest(self.data.quests, title, form.line or 'main')
        self.drafts[draft] = form.quest_id = quest.id
        self.changed()
        if form is not self.form:
            return quest
        self.patch('#ql-steps', edit_pages.render_steps(form, quest))
        self.patch('#ql-extras', edit_pages.render_extras(form, quest, self.data.tags, self.today()))
        self.patch('#ql-end', edit_pages.render_end(form, quest))
        return quest

    def type_new_step(self, key, quest, draft, text, how):
        if not text.strip():
            return
        if quest is None:
            # Steps before a title: better a borrowed title than a lost step.
            quest = self.start_quest(draft, text)
            self.field_texts[edit_pages.field_key('title', edit_pages.Form(draft=draft))] = quest.title
        form = self.form_for(quest_id=quest.id)
        every = form.every if form and quest.line == 'recurring' else None
        model.add_step(quest, text, every_days=every)
        self.changed()
        if how == 'leave':          # Return empties the field by itself (fields.py)
            self.field_texts[key] = ''
        if form is None:
            return
        self.patch('#ql-steps', edit_pages.render_steps(form, quest))
        if form.fold == 'shuffle':
            self.patch('#ql-extras', edit_pages.render_extras(form, quest, self.data.tags, self.today()))

    def type_step(self, key, quest, step_id, text, how):
        step = model.find_step(quest, step_id)
        if not text.strip():
            if how != 'typing':
                self.field_texts[key] = step.text
                self.show_note('A step needs some words, so the old ones are back')
        elif text != step.text:
            model.edit_step(quest, step_id, text=text)
            self.changed()

    def type_tag(self, key, quest, text, how):
        if not text.strip():
            return
        self.give_tag(quest, text)
        self.changed()
        if how == 'leave':
            self.field_texts[key] = ''
        if self.form_for(quest_id=quest.id) is None:
            return
        self.patch('#ql-tag-chips', edit_pages.render_tag_chips(quest, self.data.tags))
        self.patch('#ql-fold-tags', pages.esc(', '.join(quest.tags)))

    # ---- Drawing -------------------------------------------------------------

    def patch(self, selector, html, outer=False):
        self.patches[selector] = (html, outer)

    def show_note(self, words):
        self.note, self.note_action = words, None

    def chrome(self):
        """What the window shows round the page (frame.Frame.show)."""
        writing = bool(self.trail) and self.trail[-1][0] in ('form', 'shop', 'meal')
        return {'theme': self.data.theme, 'add': not writing, 'note': self.note,
                'action': self.note_action, 'on_top': writing}

    def take_updates(self):
        """([(selector, html, outer)], {field name: text}) to send to the page,
        or None when nothing small is waiting."""
        if self.go_to:      # another page was opened: draw it
            return None
        patches, texts = self.patches, self.field_texts
        self.patches, self.field_texts = {}, {}
        if not patches and not texts:
            return None
        return [(selector, html, outer) for selector, (html, outer) in patches.items()], texts

    def render(self):
        """The whole page as HTML; clears the effects shown once."""
        today, tags, label = self.today(), self.data.tags, self.back_label()
        celebrate = self.quest(self.celebrate) if self.celebrate else None
        kind, name = self.trail[-1] if self.trail else ('tab', self.tab)
        if kind == 'form':
            quest = self.quest(self.form.quest_id) if self.form.quest_id else None
            body = edit_pages.render_form(self.form, quest, tags, today, label)
        elif kind == 'quest':
            body = pages.render_quest(self.quest(name), tags, today, label)
        elif kind == 'shop':
            body = shop_pages.render_list(self.data.shopping, label)
        elif kind == 'meal':
            body = shop_pages.render_meal(shopping.find_meal(self.data.shopping, name), label)
        elif kind == 'tag':
            body = pages.render_tag_page(name, model.quests_with_tag(self.data.quests, name),
                                         tags, today, label, self.arrived, celebrate)
        elif name == 'active':
            body = pages.render_active(model.build_active(self.data.quests, today), tags, today,
                                       self.arrived, celebrate, bool(self.data.quests),
                                       len(shopping.to_buy(self.data.shopping)))
            body = (pages.render_today(today, model.done_today(self.data.quests, today))
                    + (pages.render_examples() if self.data.examples else '') + body)
        else:
            body = pages.render_line(self.data.quests, name, tags, today, self.arrived, celebrate)
        page = pages.render_shell(self.data.theme, self.tab, body, show_tabs=not self.trail)
        self.arrived = self.celebrate = None
        return page


# What a tap on the New and Edit page does: message -> method(quest, step id, value).
EDITS = {
    'step_open': App.step_open, 'step_shut': App.step_shut, 'move': App.step_move,
    'remove_step': App.step_remove, 'join': App.step_join, 'all_any': App.join_all,
    'kind': App.step_kind, 'every': App.step_every, 'fold': App.toggle_fold,
    'tag_toggle': App.toggle_tag, 'deadline': App.choose_deadline,
    'deadline_move': App.move_deadline, 'lead': App.choose_lead, 'shuffle': App.choose_shuffle,
    'habit': App.choose_habit, 'rest': App.choose_rest, 'weight': App.step_weight,
}
# What a tap on the shopping pages does: message -> method(value).
SHOPPING = {
    'shop': App.open_shop, 'buy': App.buy, 'shop_clear': App.clear_basket, 'meal': App.open_meal,
    'meal_add': App.add_meal, 'meal_delete': App.delete_meal, 'ingredient_remove': App.remove_ingredient,
}
SHOP_FIELDS = ('shop', 'meal', 'mealname', 'ingredient')


# ---- Window ------------------------------------------------------------------

def main(data_path=None, full_screen=False):
    """Open Quest Log. data_path: the save file, when not store.DATA_FILE."""
    import editorkit as ek
    from editorkit.web import cards, tiles
    from objc_util import on_main_thread

    from quest_log import frame

    styles = (HERE / 'web' / 'app.css').read_text(encoding='utf-8')
    script = (HERE / 'web' / 'page.js').read_text(encoding='utf-8')
    try:
        app, problem = App(data_path), None
    except ValueError as error:     # a save file that will not open: say so, touch nothing
        app, problem = None, str(error)

    @on_main_thread
    def show():
        window = ek.Window('Quest Log', emoji='📜', key=WINDOW_KEY, console=False, dockable=False)
        tile = tiles.Cards(window, extra_css=styles, extra_js=script)
        drawn = [0]     # how many pages have been drawn

        def draw(keep_scroll):
            # Cards.show skips a page that matches the last one it was given.
            # Small updates change the page in between, so number each one.
            drawn[0] += 1
            page = cards.Page()
            page.parts.append((app.render() if app else pages.render_problem(problem))
                              + '<!-- %d -->' % drawn[0])
            tile.show(page, keep_scroll=keep_scroll)

        def update():
            """Send the small changes; False when there are none."""
            updates = app.take_updates()
            if updates is None:
                return False
            patches, texts = updates
            tile.patch_many(patches)
            for key, text in texts.items():
                tile.set_field(key, text)
            tile.run('window.qlKeepInView && qlKeepInView();')
            return True

        def on_message(message):
            theme = app.data.theme
            try:
                keep_scroll = app.receive(message)
                sent = update()
            except Exception:
                traceback.print_exc()
                app.show_note('Something went wrong; the console has the details')
                keep_scroll, sent = True, False
            if not sent:
                draw(keep_scroll)
            if app.data.theme != theme:
                frame.paint(window, app.data.theme)
            around.show(app.chrome())

        def on_field(key, text, how):
            app.field(key, text, how)
            if app.go_to:
                app.go_to, start_on = None, app.go_to
                draw(False)
                tile.focus_field(start_on)
            else:
                update()
            around.show(app.chrome())

        around = frame.Frame(tile, on_message)
        if app:
            tile.on_message('ql', on_message)
            tile.on_field(on_field)
            window.add_button('🛒', lambda window: around.tap({'do': 'shop'}), name='shop')
            window.add_button('🎨', lambda window: around.tap({'do': 'theme'}), name='look')
            around.show(app.chrome())
        frame.paint(window, app.data.theme if app else pages.THEMES[0])
        window.add_page('Quests', around)
        draw(False)
        window.show()
        if full_screen:
            window.when_still(lambda window: window.to_full())

    show()
