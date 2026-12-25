#!/usr/bin/env python3
"""Installs into a throwaway home folder and checks the list rules there. Run: python3 tests/test.py"""
import builtins, importlib.machinery, re, importlib.util, json, os, pathlib, shutil, subprocess, tempfile

REPO = pathlib.Path(__file__).resolve().parent.parent
home = pathlib.Path(tempfile.mkdtemp())
os.environ["HOME"] = str(home)
PROJECT = "projects/-work"


def record(sid, n, who="user", **extra):
    content = f"message {n}" if who == "user" else [{"type": "text", "text": f"answer {n}"}]
    return {"type": who, "uuid": f"{sid}-{n}-{who}", "timestamp": f"2026-01-01T00:{n:02}:00.000Z", "cwd": "/work",
            "message": {"role": who, "content": content}, **extra}


def chat(sid, owner, records, root=".claude"):
    folder = home / root / PROJECT
    folder.mkdir(parents=True, exist_ok=True)
    lines = [{"type": "session-owner", "accountUuid": owner}, *records]
    (folder / f"{sid}.jsonl").write_text("".join(json.dumps(x) + "\n" for x in lines))


def copied(records, source):
    return [{**r, "forkedFrom": {"sessionId": source, "messageUuid": r["uuid"]}} for r in records]


def talk(sid, *numbers):
    return [r for n in numbers for r in (record(sid, n), record(sid, n, "assistant"))]


def install(*args):
    return subprocess.run([REPO / "install.sh", *args], capture_output=True, text=True)


try:
    for folder, account in (("", "A"), (".claude1", "B")):
        (home / folder).mkdir(exist_ok=True)
        (home / folder / ".claude.json").write_text(json.dumps({"oauthAccount": {"accountUuid": account}}))
    (home / ".claude1/settings.json").write_text('{"theme": "dark", "statusLine": {"type": "command", "command": "mine"}}')

    # The second account has chats of its own, and one that is in both.
    chat("own", "B", talk("own", 1), root=".claude1")
    chat("both", "A", talk("both", 1, 2))
    chat("both", "A", talk("both", 1), root=".claude1")
    # One that went on in the second account: its longer copy wins.
    chat("grown", "A", talk("grown", 1))
    chat("grown", "A", talk("grown", 1, 2), root=".claude1")

    # A running claude1 must stop the merge.
    running = home / ".claude1/sessions/1.json"
    running.parent.mkdir()
    running.write_text(json.dumps({"pid": os.getpid(), "sessionId": "own"}))
    assert install().returncode == 1 and not (home / ".claude1/projects").is_symlink()
    running.unlink()

    r = install()
    assert r.returncode == 0, r.stdout + r.stderr
    assert (home / ".claude1/projects").resolve() == (home / ".claude/projects").resolve()
    assert (home / ".claude" / PROJECT / "own.jsonl").exists()
    assert "message 2" in (home / ".claude" / PROJECT / "both.jsonl").read_text()
    assert "message 2" in (home / ".claude" / PROJECT / "grown.jsonl").read_text()
    settings = json.loads((home / ".claude1/settings.json").read_text())
    assert settings["theme"] == "dark" and settings["statusLine"]["command"] == "mine"
    before = (home / ".claude/settings.json").read_text()
    again = install()
    assert again.returncode == 0 and "linked" not in again.stdout and "updated" not in again.stdout, again.stdout
    assert (home / ".claude/settings.json").read_text() == before

    # Switched and left alone: only the copy shows.
    old = talk("old", 1, 2)
    chat("old", "A", old)
    chat("copy", "B", copied(old, "old") + talk("copy", 3))
    # Switched after a compaction, so the copy starts in the middle.
    long = talk("long", 1, 2, 3)
    chat("long", "A", long)
    chat("tail", "B", copied(long[4:], "long") + talk("tail", 4))
    # Continued on both sides: both show.
    chat("split", "A", talk("split", 1, 2))
    chat("split2", "B", copied(talk("split", 1), "split") + talk("split2", 3))
    # Forked on purpose in the same account: both show.
    chat("base", "A", talk("base", 1))
    chat("fork", "A", copied(talk("base", 1), "base") + talk("fork", 2))

    # Continued under a new id in the same account: only the newest shows, unless it has another name.
    for old, new, name in (("run", "rerun", "Same"), ("keep", "keep2", "Same ⑂")):
        first = talk(old, 1)
        chat(old, "A", first + [{"type": "custom-title", "customTitle": "[claude] Same"}])
        chat(new, "A", first + talk(new, 2) + [
            {"type": "derived-from", "sessions": [{"id": old, "via": "fork"}]},
            {"type": "custom-title", "customTitle": f"[claude] {name}"}])

    # Switched after an interruption: Claude Code's own "No response requested." in the old chat changes nothing.
    stop = talk("stop", 1)
    made_up = {**record("stop", 9, "assistant"), "message": {"role": "assistant", "model": "<synthetic>",
               "content": [{"type": "text", "text": "No response requested."}]}}
    chat("stop", "A", stop + [made_up])
    chat("stopcopy", "B", copied(stop, "stop") + talk("stopcopy", 2))
    # A copy nobody wrote in, after /compact: only its first chat shows, and it goes with it when deleted.
    chat("idle", "B", copied([record("long", 3, "assistant")], "tail"))
    # Continued under a new id before anything new was typed: the last times are equal, the ids say nothing.
    for old, new in (("tie-z", "tie-y"), ("tie-a", "tie-b")):
        chat(old, "A", talk(old, 1) + [{"type": "custom-title", "customTitle": "[claude] Tie"},
                                       {"type": "continued-in", "continuedInSessionId": new}])
        chat(new, "A", talk(old, 1) + [{"type": "derived-from", "sessions": [{"id": old, "via": "fork"}]},
                                       {"type": "custom-title", "customTitle": "[claude] Tie"}])
    # A line cut off by a crash, with the next record on it, must not break the list.
    broken = home / ".claude" / PROJECT / "tie-b.jsonl"
    broken.write_text(broken.read_text() + '{"type":"user","uuid":"tie-a-1-assi{"type":"mode"}\n')

    # A line of a shape Claude Code did not write before hides that chat, not the whole list.
    chat("odd", "A", [{"type": "user", "uuid": "odd-1", "message": "plain text", "timestamp": "2026-01-01T00:01:00.000Z"}])

    loader = importlib.machinery.SourceFileLoader("cwork", str(home / ".local/bin/cwork"))
    cwork = importlib.util.module_from_spec(importlib.util.spec_from_loader("cwork", loader))
    loader.exec_module(cwork)
    shown = {os.path.basename(p)[:-6] for p, _ in cwork.sessions()}
    assert shown == {"own", "both", "grown", "copy", "tail", "split", "split2", "base", "fork",
                     "rerun", "keep", "keep2", "stopcopy", "tie-y", "tie-b"}, shown
    assert sorted(os.path.basename(p) for p in cwork.FOLDED["tail"]) == ["idle.jsonl", "long.jsonl"], cwork.FOLDED
    # Renaming the newer one keeps the older one hidden.
    builtins.input = lambda _: "Renamed"
    cwork.rename("rerun")
    assert "run" not in {os.path.basename(p)[:-6] for p, _ in cwork.sessions()}
    # A chat that left the list cannot be renamed, and says so.
    cwork.rename("run")
    said = [text for _, who, text in cwork.messages("tail") if who == "You"]
    assert said == ["message 1", "message 2", "message 3", "message 4"], said

    # Claude Code names a copy after its first message; it should get the name of the original.
    branch = [{"type": "custom-title", "customTitle": "message 1 (Branch)"}]
    chat("named", "A", talk("named", 1) + [{"type": "custom-title", "customTitle": "[claude] My chat"}])
    chat("switched", "B", copied(talk("named", 1), "named") + branch)
    chat("branched", "A", copied(talk("named", 1), "named") + branch)
    assert cwork.name_for("switched") == "[claude1] My chat"
    assert cwork.name_for("branched") == "" and cwork.name_for("named") == ""
    chat("fresh", "B", copied(talk("named", 1), "named"))
    assert cwork.name_for("fresh") == "?"  # its name is not written yet

    # The answer of /cwork belongs to one chat, and is read only once.
    cwork.inside_claude(["chat-1", "--switch"])
    assert "no messages" in json.loads(subprocess.run([home / ".local/bin/cwork", "--picked", "chat-1"], capture_output=True,
                                                      text=True).stdout)["text"]
    again = subprocess.run([home / ".local/bin/cwork", "--picked", "chat-1"], capture_output=True, text=True).stdout
    assert json.loads(again) == {"text": "Nothing chosen.", "leave": False}

    # Renaming changes the name in lists and the one in the window of the chat.
    builtins.input = lambda _: "New name"
    cwork.rename("base")
    lines = [json.loads(x) for x in (home / ".claude" / PROJECT / "base.jsonl").read_text().splitlines()]
    assert lines[-2]["customTitle"] == lines[-1]["agentName"] == "[claude] New name", lines[-2:]

    assert install("--names", "a b", "c").returncode == 1
    assert install("--names", "personal", "work").returncode == 0
    tag = subprocess.run([home / ".claude/hooks/tag-session.sh", "claude1"], capture_output=True, text=True,
                         input=json.dumps({"hook_event_name": "SessionStart", "session_title": "[claude] My chat"}))
    assert json.loads(tag.stdout)["hookSpecificOutput"]["sessionTitle"] == "[work] My chat"
    loader.exec_module(cwork)
    for title in ("[claude1] X", "[work] X"):
        assert cwork.account({"title": title, "owner": ""}) == ("claude1", "X")
    usage = home / ".cache/claude-usage"
    usage.mkdir(parents=True)
    (usage / "last-try").touch()  # fresh, so that the status line does not start Claude Code to ask
    line = subprocess.run([home / ".claude/statusline/statusline.sh", "claude1"], capture_output=True, text=True, input="{}")
    assert "● work" in line.stdout and "personal" in line.stdout, line

    # Started in the home folder, the second account gets the settings of the first one too, with its label.
    second = {**os.environ, "CLAUDE_CONFIG_DIR": str(home / ".claude1")}
    line = subprocess.run([home / ".claude/statusline/statusline.sh", "claude"], capture_output=True, text=True, input="{}", env=second)
    assert "● work" in line.stdout, line
    tag = subprocess.run([home / ".claude/hooks/tag-session.sh", "claude"], capture_output=True, text=True, env=second,
                         input=json.dumps({"hook_event_name": "SessionStart", "session_title": "[personal] My chat"}))
    assert json.loads(tag.stdout)["hookSpecificOutput"]["sessionTitle"] == "[work] My chat"

    # Opening a chat of the other account resumes the original first: its name stays as it is.
    tag = subprocess.run([home / ".claude/hooks/tag-session.sh", "claude1"], capture_output=True, text=True, input=json.dumps(
        {"hook_event_name": "SessionStart", "session_title": "[personal] Old", "transcript_path": str(home / ".claude" / PROJECT / "old.jsonl")}))
    assert tag.stdout == "", tag.stdout
    # Renaming the accounts again takes the old names off the titles.
    assert install("--names", "home", "job").returncode == 0
    tag = subprocess.run([home / ".claude/hooks/tag-session.sh", "claude"], capture_output=True, text=True,
                         input=json.dumps({"hook_event_name": "SessionStart", "session_title": "[personal] Trip"}))
    assert json.loads(tag.stdout)["hookSpecificOutput"]["sessionTitle"] == "[home] Trip", tag.stdout
    # The weekly limit is full again once its reset has passed, and old numbers are not shown as current.
    (usage / "claude1").write_text("Current session: 50% used · resets Jan 1, 2020, 7:30am (Etc/UTC)\n"
                                   "Current week (all models): 90% used · resets Jan 1, 2020, 7:30am (Etc/UTC)\n")
    (usage / "claude").write_text("Current session: 40% used\nCurrent week (all models): 40% used\n")
    os.utime(usage / "claude", (0, 0))
    line = subprocess.run([home / ".claude/statusline/statusline.sh", "claude1"], capture_output=True, text=True, input="{}",
                          env={**os.environ, "COLUMNS": "200"}).stdout
    plain = re.sub("\x1b\\[[0-9;]*m", "", line)
    assert "job 5h ▬▬▬▬ 100%" in plain and "wk ▬▬▬▬ 100%" in plain and "home 5h ▬▬▬▬ ?" in plain, plain
    # A reset given as a time alone is the next one, not today's that has passed.
    (usage / "claude1").write_text("Current session: 50% used · resets 12:00am (Etc/UTC)\n")
    line = subprocess.run([home / ".claude/statusline/statusline.sh", "claude1"], capture_output=True, text=True, input="{}",
                          env={**os.environ, "COLUMNS": "200"}).stdout
    plain = re.sub("\x1b\\[[0-9;]*m", "", line)
    assert re.search(r"● job 5h ▬▬▬▬ 50% →\d+h\d\dm", plain), plain

    # One id in two project folders: both go to the trash, each in a box of its own.
    for project in ("projects/-work", "projects/-other"):
        (home / ".claude" / project).mkdir(parents=True, exist_ok=True)
        (home / ".claude" / project / "twice.jsonl").write_text(json.dumps(record("twice", 1)) + "\n")
    trash = subprocess.run([home / ".local/bin/cdel", "--ids", "twice"], capture_output=True, text=True, input="y\n")
    assert trash.returncode == 0 and "Moved 2" in trash.stdout, trash.stdout + trash.stderr
    assert not list((home / ".claude/projects").glob("*/twice.jsonl"))
    assert len(list((home / ".claude/session-trash").glob("*twice*/info.json"))) == 2

    # Swapped names: the label each account writes now wins over the default one.
    assert install("--names", "claude1", "claude").returncode == 0
    loader.exec_module(cwork)
    assert cwork.account({"title": "[claude] X", "owner": ""}) == ("claude1", "X")
    assert cwork.account({"title": "[claude1] X (Branch 2)", "owner": ""}) == ("claude", "X")
    print("ok")
finally:
    shutil.rmtree(home)
