"""Open Quest Log. This is the script the wrench menu runs.

Role: run · Part of: quest_log/release · Entry

Your quests are saved beside this file, in local/quests.json. Updating
Quest Log never touches that folder.
"""

from pathlib import Path
import sys

HOME = Path(__file__).resolve().parent

# ---- Settings (editable) -----------------------------------------------

FULL_SCREEN = True      # False opens it as a window over the editor


# This copy's own code, even if another was loaded earlier.
for name in [name for name in sys.modules if name.split(".")[0] == "quest_log"]:
    del sys.modules[name]
if str(HOME) in sys.path:
    sys.path.remove(str(HOME))
sys.path.insert(0, str(HOME))

import editorkit as ek


def main():
    from quest_log import app
    app.main(HOME / "local" / "quests.json", full_screen=FULL_SCREEN)


if __name__ == "__main__":
    ek.run_tool(main)
