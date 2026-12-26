"""The window round Quest Log's pages: its colours, the + button and the note.

Role: ui · Part of: quest_log/frame

    frame = Frame(tile, tapped)        the page, with + and the note over it
    frame.tap(message)                 a tap outside the page: tapped(message) soon after
    frame.show(chrome)                 what App.chrome() says to show now
    paint(window, theme)               the title bar in the theme's colours

The + and the note are Pythonista views, not part of the page. A web page
in Pythonista cannot be trusted to keep something still while it scrolls:
a + pinned inside the page vanished at the first scroll (2026-12-26).

Taps wait on tick(), which the window calls for its pages everywhere. The
window's own clock (window.after) stops while it fills the screen.
"""
import ui

# ---- Settings (editable) ---------------------------------------------

# bar, button, words, icons, dim, edge: the title bar. add, add_ink: the + button.
# note, note_ink: the note. radius and line: how round, and how thick an outline.
LOOKS = {
    'hearth': dict(bar='#7b5c38', button='#5f4629', words='#fff1c9', icons='#fff1c9', dim='#d9c393', edge='#3b2a1a',
                   add='#5f8f3a', add_ink='#fff7dc', note='#3b2a1a', note_ink='#fff1c9', radius=0, line=3),
    'lantern': dict(bar='#121826', button='#212a3d', words='#f2b45a', icons='#f2b45a', dim='#9aa4b8', edge='#2e3850',
                    add='#f2b45a', add_ink='#1b2335', note='#f3e8d2', note_ink='#1b2335', radius=14, line=0),
    'meadow': dict(bar='#e1e8cf', button='#fffdf6', words='#34412b', icons='#48743a', dim='#6a7659', edge='#c6d2ad',
                   add='#5d8d46', add_ink='#fffdf6', note='#34412b', note_ink='#fffdf6', radius=18, line=0)}
ADD_SIZE = 58
EDGE = 14                 # from the sides
FOOT = 30                 # from the bottom, clear of the window's resize corner
NOTE_HEIGHT, NOTE_FONT = 56, ('<system>', 14)
NOTE_BUTTON_FONT = ('<system-bold>', 14)
NOTE_SECONDS = 6          # a note with no button leaves by itself
TAP_WAIT = 0.15           # seconds a field gets to send its words before a tap out here acts


def paint(window, theme):
    """The title bar, in the window and when it fills the screen."""
    look = LOOKS[theme]
    window.set_panel_look(panel=look['bar'], button=look['button'], text=look['words'],
                          accent=look['icons'], dim=look['dim'], edge=look['edge'])
    window.set_full_look(background=look['bar'], button=look['button'], text=look['words'], accent=look['icons'])


class Frame(ui.View):
    """The page, filling the window, with the + and the note above it."""

    page_margin = 0

    def __init__(self, tile, tapped):
        self.tile, self.tapped = tile, tapped
        self.chrome, self.leaves_at = None, None
        self.waiting = []           # [message, when to act on it (None until the next tick)]
        self.add = ui.Button(title='＋', font=('<system-bold>', 30))
        self.add.action = lambda sender: self.tap({'do': 'new'})
        self.note = ui.View()
        self.words = ui.Label(font=NOTE_FONT, number_of_lines=2)
        self.act = ui.Button(font=NOTE_BUTTON_FONT)
        self.act.action = self.act_tapped
        self.note.add_subview(self.words)
        self.note.add_subview(self.act)
        for view in (tile, self.add, self.note):
            self.add_subview(view)
        self.add.hidden = self.note.hidden = True

    def tap(self, message):
        self.tile.run('window.qlLeaveField && qlLeaveField();')
        self.waiting.append([message, None])

    def act_tapped(self, sender):
        if self.chrome['action']:
            _label, what, quest_id = self.chrome['action']
            self.tap({'do': what, 'quest': quest_id})

    def show(self, chrome):
        """chrome: theme, add (show +), note (words or None), action, on_top."""
        if chrome == self.chrome:
            return
        self.chrome, self.leaves_at = chrome, None
        look = LOOKS[chrome['theme']]
        self.background_color = look['bar']
        for view, colour in ((self.add, look['add']), (self.note, look['note'])):
            view.background_color, view.corner_radius = colour, look['radius']
            view.border_width, view.border_color = look['line'], look['edge']
        self.add.corner_radius = ADD_SIZE / 2.0 if look['radius'] else 0
        self.add.tint_color = look['add_ink']
        self.words.text_color = self.act.tint_color = look['note_ink']
        self.add.hidden = not chrome['add']
        self.note.hidden = not chrome['note']
        self.words.text = chrome['note'] or ''
        self.act.title = chrome['action'][0] if chrome['action'] else ''
        self.act.hidden = not chrome['action']
        self.layout()

    def tick(self, now):
        """The window's clock: the page's own work, and a note that has had its time."""
        self.tile.tick(now)
        for entry in list(self.waiting):
            if entry[1] is None:
                entry[1] = now + TAP_WAIT
            elif now >= entry[1]:
                self.waiting.remove(entry)
                self.tapped(entry[0])
        if self.chrome is None or self.note.hidden or self.chrome['action']:
            return
        if self.leaves_at is None:
            self.leaves_at = now + NOTE_SECONDS
        elif now >= self.leaves_at:
            self.note.hidden = True

    def layout(self):
        width, height = self.width, self.height
        self.tile.frame = (0, 0, width, height)
        self.add.frame = (width - EDGE - ADD_SIZE, height - FOOT - ADD_SIZE, ADD_SIZE, ADD_SIZE)
        chrome = self.chrome or {'add': False, 'action': None, 'on_top': False}
        room = width - 2 * EDGE - (ADD_SIZE + 10 if chrome['add'] else 0)
        # While something is being typed the keyboard has the bottom, so the note goes to the top.
        y = 8 if chrome['on_top'] else height - FOOT - NOTE_HEIGHT - 1
        self.note.frame = (EDGE, y, max(0, room), NOTE_HEIGHT)
        act = 0
        if chrome['action']:
            act = min(room * 0.5, 28 + ui.measure_string(chrome['action'][0], font=NOTE_BUTTON_FONT)[0])
        self.act.frame = (room - act, 0, act, NOTE_HEIGHT)
        self.words.frame = (14, 0, max(0, room - act - 20), NOTE_HEIGHT)
