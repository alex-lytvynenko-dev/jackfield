"""Until 0.1.0 the data was in the folder of the program. At the first start after that it is copied to its own folder, see
system.data_folder. The old folder stays as it was."""
import os
import shutil
import sqlite3

NAME = "jackfield.db"


def move(old, new):
    """Copies the data from the folder of the program, unless there is some in the new one already. Returns whether it did.
    No Jackfield may be using the old folder meanwhile."""
    if os.path.exists(os.path.join(new, NAME)) or not os.path.exists(os.path.join(old, NAME)):
        return False
    step = os.path.join(new, "moving")
    os.makedirs(new, mode=0o700, exist_ok=True)
    shutil.rmtree(step, ignore_errors=True)       # an earlier try that was interrupted
    # Changes that are not in the database itself yet are in its -wal file. The -shm file is made anew.
    shutil.copytree(old, step, symlinks=True, ignore=lambda _, names: [n for n in names if n.endswith((".db-shm", ".sock"))])
    os.chmod(step, 0o700)
    db = sqlite3.connect(os.path.join(step, NAME))
    try:
        state = db.execute("PRAGMA quick_check").fetchone()[0]
        db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchall()
    finally:
        db.close()
    if state != "ok":
        raise sqlite3.DatabaseError(state)
    # The database comes last: as long as it is missing, the next start tries again.
    for name in sorted(os.listdir(step), key=lambda n: n == NAME):
        target = os.path.join(new, name)
        if os.path.isdir(target) and not os.path.islink(target):
            shutil.rmtree(target)
        os.replace(os.path.join(step, name), target)
    os.rmdir(step)
    return True
