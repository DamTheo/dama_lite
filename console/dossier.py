"""One immutable classification per new folder. No identifying data."""
import json
from uuid import uuid4

FILE = "categorie.json"
SEQUENCE = -5  # Reserved for the virtual document, independent of photo numbers.
DESTINATION = {"routine": "routine", "recherche": "rd"}


def require_category(value):
    if type(value) is not str or value not in DESTINATION:
        raise ValueError("Choisir Routine ou Recherche.")
    return value


def document(category):
    category = require_category(category)
    record = {"schema_version": 1, "categorie": category, "destination": DESTINATION[category]}
    return (json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8")


def enqueue_category(db, item):
    """Use the caller's SQLite transaction as the spool, no file to lose on crash."""
    payload = document(item["category"])
    db.execute(
        "INSERT INTO images(id,test_id,sequence,filename,path,taken_at,byte_size) "
        "VALUES(?,?,?,?,?,?,?)",
        (str(uuid4()), item["id"], SEQUENCE, FILE, "", item["created_at"], len(payload)),
    )
