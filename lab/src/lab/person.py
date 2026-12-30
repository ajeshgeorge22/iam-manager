"""Create or remove one invented colleague for a browser test: python -m lab.person add|remove NAME [JOB]"""

import sys

from lab.runner import hr, must

if __name__ == "__main__":
    action, name, *job = sys.argv[1:]
    if action == "add":
        print(must(hr("joiner", name, jobs=job or ["associate"]))["first_password"])
    else:
        hr("remove", name)
