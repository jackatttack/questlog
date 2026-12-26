"""Update Quest Log to the latest version. Run this script.

Your quests, shopping list and meals are kept.
"""

import urllib.request

URL = "https://raw.githubusercontent.com/jackatttack/questlog/main/install.py"

code = urllib.request.urlopen(URL, timeout=60).read().decode("utf-8")
exec(compile(code, "install.py", "exec"), {"__name__": "__main__"})
