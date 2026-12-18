#!/usr/bin/env python3
"""Installs into a throwaway home folder and checks the list rules there. Run: python3 tests/test.py"""
import builtins, importlib.machinery, importlib.util, json, os, pathlib, shutil, subprocess, tempfile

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

    loader = importlib.machinery.SourceFileLoader("cwork", str(home / ".local/bin/cwork"))
    cwork = importlib.util.module_from_spec(importlib.util.spec_from_loader("cwork", loader))
    loader.exec_module(cwork)
    shown = {os.path.basename(p)[:-6] for p, _ in cwork.sessions()}
    assert shown == {"own", "both", "copy", "tail", "split", "split2", "base", "fork",
                     "rerun", "keep", "keep2"}, shown
    said = [text for _, who, text in cwork.messages("tail") if who == "You"]
    assert said == ["message 1", "message 2", "message 3", "message 4"], said

    # Claude Code names a copy after its first message; it should get the name of the original.
    branch = [{"type": "custom-title", "customTitle": "message 1 (Branch)"}]
    chat("named", "A", talk("named", 1) + [{"type": "custom-title", "customTitle": "[claude] My chat"}])
    chat("switched", "B", copied(talk("named", 1), "named") + branch)
    chat("branched", "A", copied(talk("named", 1), "named") + branch)
    assert cwork.name_for("switched") == "[claude1] My chat"
    assert cwork.name_for("branched") == "" and cwork.name_for("named") == ""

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
    print("ok")
finally:
    shutil.rmtree(home)
