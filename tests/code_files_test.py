"""Source code and configuration files in Your files: a binary file with a code ending is refused, dependency and
cache folders are skipped, .env files are not read, code keeps its indentation, and the reader is told to show it as
code. No Ollama, no library.

Usage: .venv/bin/python tests/code_files_test.py"""
import os
import sys
import tempfile

TMP = tempfile.mkdtemp()
# library.search works out its folders when imported: point them at a throwaway folder, never the real profile.
for var, sub in (("SURVIVAL_LLM_APP_DIR", "app"), ("SURVIVAL_LLM_FILES", "files"), ("SURVIVAL_LLM_LIBRARY", "lib")):
    os.environ[var] = os.path.join(TMP, sub)
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from library import myfiles  # noqa: E402
from library.passages import split_passages  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS " if ok else "FAIL ") + name + ("" if ok else f"  -> {detail}"))
    if not ok:
        FAILS.append(name)


def write(folder, name, data):
    path = os.path.join(folder, *name.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data.encode() if isinstance(data, str) else data)
    return path


def unreadable(path):
    try:
        myfiles.extract(path)
    except myfiles.Unreadable as exc:
        return str(exc)
    return None


folder = os.path.join(TMP, "files")
CODE = "# anchor alarm\nTHRESHOLD = 12  # meters\n\n\ndef alarm(*args, **kw):\n    if drift():\n        return True\n"

# A video named .ts (MPEG transport stream) is refused, not read as junk text; TypeScript still reads.
video = write(folder, "clip.ts", b"\x47\x40\x00\x10\x00\x00\xb0\x0d" * 2000)
why = unreadable(video)
check("a binary .ts file is refused", why is not None and "isn't a text file" in why, why)
ts = write(folder, "alarm.ts", "export const limit: number = 12;\n")
check("a TypeScript .ts file still reads", unreadable(ts) is None, unreadable(ts))
bin_txt = write(folder, "data.txt", b"abc\x00def" * 10)
check("a binary file named .txt is refused too", unreadable(bin_txt) is not None)
utf16 = write(folder, "notes-utf16.txt", "﻿Water: 4 liters a day per person.".encode("utf-16-le"))
title, text = myfiles.extract(utf16)
check("UTF-16 text (zero bytes, with its byte order mark) still reads", "4 liters" in text, text)

# .env files hold secrets; they are not read.
env = write(folder, "prod.env", "API_KEY=secret123\n")
check(".env is not a readable kind", ".env" not in myfiles.KINDS)
check("a .env file is refused", unreadable(env) is not None)

# Dependency and cache folders are skipped; a folder that merely has a common name is not.
write(folder, "node_modules/lib.js", "x = 1\n")
write(folder, "venv/pyvenv.cfg", "home = /usr/bin\n")
write(folder, "venv/lib/python3.12/site-packages/pkg/mod.py", "y = 2\n")
write(folder, "myenv/lib/python3.12/site-packages/other.py", "z = 3\n")
write(folder, "target/CACHEDIR.TAG", "Signature: 8a477f597d28d172789f06886806bc55\n")
write(folder, "target/debug/build.rs", "fn main() {}\n")
write(folder, "build/cabin-plan.txt", "Frame the north wall first.\n")
write(folder, "env/setup.py", "print('mine')\n")
found = myfiles._on_disk(folder)
check("node_modules skipped", not any(n.startswith("node_modules/") for n in found), sorted(found))
check("a virtual environment (pyvenv.cfg) skipped", not any(n.startswith("venv/") for n in found), sorted(found))
check("site-packages skipped", not any("site-packages" in n for n in found), sorted(found))
check("a cache folder (CACHEDIR.TAG) skipped", not any(n.startswith("target/") for n in found), sorted(found))
check("a folder named build is kept", "build/cabin-plan.txt" in found, sorted(found))
check("a folder named env without a marker is kept", "env/setup.py" in found, sorted(found))

# Code keeps its indentation in passages, and the reader is told it is code.
check("split_passages keeps a paragraph's leading spaces with keep_indent",
      split_passages("def f():\n    a = 1\n\n    return a\n", keep_indent=True)[0][1] == "def f():\n    a = 1\n\n    return a",
      split_passages("def f():\n    a = 1\n\n    return a\n", keep_indent=True))
check("split_passages still strips prose paragraphs by default",
      split_passages("  Boil water.\n\n  Let it cool.")[0][1] == "Boil water.\n\nLet it cool.")
check("is_code: .py yes, .md no", myfiles.is_code("a/config.py") and not myfiles.is_code("notes.md"))

only = os.path.join(TMP, "only")
write(only, "alarm.py", CODE)
write(only, "notes.md", "# Anchor\n\nSet the alarm at 12 meters.\n")
db = os.path.join(TMP, "app", "mine.sqlite")
os.makedirs(os.path.dirname(db), exist_ok=True)
myfiles.sync(only, db)
status = {i["name"]: (i["status"], i["title"]) for i in myfiles.items(db)}
check("both files indexed", status.get("alarm.py", ("",))[0] == "ready" and status.get("notes.md", ("",))[0] == "ready",
      status)
lib = myfiles.Combined(None, myfiles.MyFiles(db))
hits = {h["title"]: h["id"] for h in lib.search("alarm")}
doc = lib.document(hits.get("alarm.py", 0)) if "alarm.py" in hits else None
check("the reader gets code: true for a .py file", bool(doc) and doc.get("code") is True, doc)
joined = "\n\n".join(p["text"] for p in doc["parts"]) if doc else ""
check("the stored code keeps its indentation", "\n        return True" in joined and "    if drift():" in joined, joined)
md_doc = lib.document(hits["Anchor"]) if "Anchor" in hits else None
check("the reader gets code: false for a Markdown file", bool(md_doc) and md_doc.get("code") is False, hits)

# Long code with no blank line is cut at line breaks, and every piece keeps its indentation.
long_json = "{\n" + ",\n".join(f'  "key{i}": {{\n    "value": "{"x" * 20}"\n  }}' for i in range(200)) + "\n}"
pieces = [p for _, p in split_passages(long_json, keep_indent=True)]
check("long code splits into several passages", len(pieces) > 2, len(pieces))
check("each piece of long code starts on a whole, indented line",
      all(p.startswith(("{", "  \"", "    \"", "  }")) for p in pieces), [p[:20] for p in pieces])
check("no line of long code is cut in two", set("\n".join(pieces).split("\n")) == set(long_json.split("\n")))

# A long line of code after a short one is not cut in two: the only line break is early, and the cut takes it.
early = "x = 1  # " + "a" * 90 + "\n" + "DATA = '" + "b" * 2940 + "'"
pieces = [p for _, p in split_passages(early, keep_indent=True)]
check("a long line after an early line break stays whole", early.split("\n")[1] in pieces, [len(p) for p in pieces])

# A # line in code is a comment, not a heading: it is not lifted into the passage heading.
script = "#!/bin/bash\n" + "echo hi\n" * 1000
heads = split_passages(script, keep_indent=True)
check("a shell script's #! line is not a heading", all(h == "" for h, _ in heads), [h[:30] for h, _ in heads])
check("a shell script still splits under the size limit", all(len(p) <= 3000 for _, p in heads),
      [len(p) for _, p in heads])

# The first line of a code file keeps its indentation.
snippet = write(folder, "snippet.py", "    return x\n")
check("a code file's first line keeps its indentation", myfiles.extract(snippet)[1] == "    return x",
      myfiles.extract(snippet))

# .env gets its own message, not the one that says configuration files are read.
check(".env refusal says why", unreadable(env) == myfiles.NO_SECRETS, unreadable(env))

# A conda environment and bower_components are skipped.
write(folder, "conda/conda-meta/history", "")
write(folder, "conda/include/zlib.h", "int x;\n")
write(folder, "web/bower_components/jq.js", "x = 1\n")
found = myfiles._on_disk(folder)
check("a conda environment (conda-meta) skipped", not any(n.startswith("conda/") for n in found), sorted(found))
check("bower_components skipped", not any("bower_components" in n for n in found), sorted(found))

# An index made by an older version is read again where reading changed: a .env file it indexed is dropped, a code
# file it refused is read, and an unchanged prose file is left alone.
import sqlite3  # noqa: E402
up = os.path.join(TMP, "upgrade")
write(up, "keys.env", "API_KEY=secret123\n")
write(up, "solar.py", "VOLTS = 48\n")
write(up, "plan.html", "<html><head><title>Plan</title></head><body><p>Meet at the school.</p></body></html>")
write(up, "junk.txt", bytes(range(256)) * 40)
updb = os.path.join(TMP, "app", "upgrade.sqlite")
myfiles.sync(up, updb)
conn = sqlite3.connect(updb)
conn.execute("UPDATE items SET status='ready', error=NULL WHERE name='keys.env'")  # a .env file an earlier build indexed
conn.execute("UPDATE items SET status='unreadable', error=? WHERE name='solar.py'", (myfiles.CANT_READ,))  # as 0.4.1
conn.execute("UPDATE items SET title='kept' WHERE name='plan.html'")
conn.execute("UPDATE items SET status='ready', error=NULL WHERE name='junk.txt'")  # binary text 0.4.1 indexed as junk
conn.execute("PRAGMA user_version=0")
conn.commit()
conn.close()
myfiles.sync(up, updb)
after = {i["name"]: i for i in myfiles.items(updb)}
check("after an upgrade, a .env file is no longer ready", after["keys.env"]["status"] == "unreadable", after["keys.env"])
check("after an upgrade, a code file 0.4.1 refused is read", after["solar.py"]["status"] == "ready", after["solar.py"])
check("after an upgrade, a binary .txt indexed as junk is refused", after["junk.txt"]["status"] == "unreadable",
      after["junk.txt"])
check("after an upgrade, a web page is not read again", after["plan.html"]["title"] == "kept", after["plan.html"])
conn = sqlite3.connect(updb)
check("the index records its version", conn.execute("PRAGMA user_version").fetchone()[0] == myfiles.INDEX_VERSION)
conn.close()

# A text file with one stray zero byte (a serial glitch) still reads.
glitch = write(folder, "battery.csv", "time,volts\n" + "12:00,48.1\n" * 30 + "\x00" + "12:31,48.0\n" * 30)
check("a text file with one stray zero byte still reads", unreadable(glitch) is None, unreadable(glitch))

# A short text file with one control byte (the DOS end-of-file mark) still reads.
dos = write(folder, "dos.txt", "Meet at 5.\x1a")
check("a short file with one control byte still reads", unreadable(dos) is None, unreadable(dos))

# A folder holding pyvenv.cfg is left out whole, even with the person's own files beside it: a simple rule, and
# "python -m venv ." inside a folder of one's own files is rare.
write(folder, "boat/pyvenv.cfg", "home = /usr/bin\n")
write(folder, "boat/switch.py", "ON = True\n")
write(folder, "boat/share/jupyter/k.json", "{}\n")
found = myfiles._on_disk(folder)
check("a folder holding pyvenv.cfg is left out whole", not any(n.startswith("boat/") for n in found),
      sorted(n for n in found if n.startswith("boat/")))

# .env, .env.local and prod.env all get the secrets message.
check("refusal: .env names get the secrets message",
      all(myfiles.refusal(n) == myfiles.NO_SECRETS for n in (".env", ".env.local", "prod.env", ".env.json", ".env.local.py")),
      [myfiles.refusal(n) for n in (".env", ".env.local", "prod.env", ".env.json", ".env.local.py")])

# Search snippets drop # only where a space follows, as in a Markdown heading: a shebang keeps it.
from library.search import _snippet  # noqa: E402
snip = _snippet("#!/bin/bash\n## Charging\necho charge", ["bash"])
check("a snippet keeps #! and drops a heading's ##", "#!/bin/bash" in snip and "## " not in snip, snip)

print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
sys.exit(1 if FAILS else 0)
