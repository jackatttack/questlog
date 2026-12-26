# Quest Log

A to-do list made of quests, for iPhone and iPad. Write everything down, then
only ever look at the next thing to do. Runs in
[Pythonista 3](https://omz-software.com/pythonista/).

## Install

In Pythonista, tap **+** and make a new empty script in *This iPhone* (not
iCloud). Paste this in and tap ▶.

```python
import urllib.request
URL = 'https://raw.githubusercontent.com/jackatttack/questlog/main/install.py'
code = urllib.request.urlopen(URL, timeout=60).read().decode('utf-8')
exec(compile(code, 'install.py', 'exec'), {'__name__': '__main__'})
```

Then tap the wrench in Pythonista's editor and choose **Quest Log**. You can
delete the script you pasted.

### On your Home Screen

In Apple's Shortcuts app, make a new shortcut with one action, **Open URLs**,
and give it this address:

    pythonista3://Quest%20Log/Quest%20Log.py?action=run

Then share the shortcut and choose **Add to Home Screen**.

## Using it

It opens with a few examples to try. Clear them when you are ready.

- **Active** shows only what you can do next: up to five quests you have
  pinned, anything with a deadline coming up, and one bar for each recurring
  quest.
- **Main** is for the big quests, **Side** for the small ones.
- **+** writes down a new quest. A title is enough; steps can wait.
- Steps happen in order. Mark one *any time* and it can be done alongside the
  step above.
- **Shuffle** picks one step for you, so there is no deciding what to do first.
- Tap a box to tick it, the magnifier to open a quest, and a tag to see
  everything under it.

**Recurring** quests come round again:

- *A few chores*, each with its own number of days. The bar is full when none
  of them needs doing.
- *One habit*, such as exercise. Its bar runs down a little each day until you
  do it again, and rest days do not count.

🛒 is a shopping list. Save a meal with what it takes, and one tap adds it all,
with the quantities added up.

🎨 changes the look: Hearth, Lantern or Meadow.

## Update

Run `Update Quest Log.py` in the `Quest Log` folder. Your quests are kept.

## What it installs

| Part | Where |
| --- | --- |
| Quest Log | `Documents/Quest Log` |
| Your quests | `Documents/Quest Log/local`, on your device only |
| [editorkit](https://github.com/jackatttack/editorkit), the windows | `site-packages-3` |

To remove it, delete the `Quest Log` folder and its entry in the wrench menu.
Your quests are in that folder too.

## Licence

MIT, see `LICENSE`.
