#!/usr/bin/env python3
"""Records the README pictures: python3 demo/record.py

Runs the real tools in tmux, in a throwaway home folder with invented chats, and draws what the terminal shows.
Needs tmux, fzf, jq, fontconfig and Pillow.
"""
import datetime, json, os, pathlib, re, shlex, shutil, subprocess, tempfile, time, uuid

from PIL import Image, ImageDraw, ImageFont

REPO = pathlib.Path(__file__).resolve().parent.parent
COLS, ROWS, W, H, SIZE = 118, 27, 9, 19, 15
BACK, TEXT = (30, 32, 48), (205, 211, 235)
BASIC = [(73, 77, 100), (237, 135, 150), (166, 218, 149), (238, 212, 159), (138, 173, 244), (198, 160, 246), (139, 213, 202), (184, 192, 224)]


def font(style):
    path = subprocess.run(["fc-match", "-f", "%{file}", f"Noto Sans Mono:style={style}"], capture_output=True, text=True).stdout
    return ImageFont.truetype(path, SIZE)


REGULAR, BOLD = font("Regular"), font("Bold")
SYMBOLS = ImageFont.truetype(subprocess.run(["fc-match", "-f", "%{file}", "monospace:charset=2442"],
                                            capture_output=True, text=True).stdout, SIZE)


MISSING = bytes(REGULAR.getmask("\uffff"))


def write(d, at, text, use, fill):
    for n, ch in enumerate(text):
        if ch != " ":
            known = ch.isascii() or ch not in "⑂◀■●" and bytes(REGULAR.getmask(ch)) != MISSING
            d.text((at[0] + n * W, at[1]), ch, font=use if known else SYMBOLS, fill=fill)


def color256(n):
    if n < 16:
        return BASIC[n % 8]
    if n > 231:
        return (8 + (n - 232) * 10,) * 3
    n -= 16
    return tuple(0 if v == 0 else 55 + v * 40 for v in (n // 36, n // 6 % 6, n % 6))


def draw(screen, caption):
    lines = screen.split("\n")
    img = Image.new("RGB", (COLS * W + 24, (len(lines) + (2 if caption else 0)) * H + 24), BACK)
    d = ImageDraw.Draw(img)
    letters = []  # drawn last, so that the background of the next row does not cut them
    for y, line in enumerate(lines):
        x, fg, bg, bold, dim, rev = 0, TEXT, None, False, False, False
        for part in re.split(r"(\x1b\[[0-9;:]*m)", line):
            if part.startswith("\x1b["):
                codes = [int(c or 0) for c in re.split("[;:]", part[2:-1])]
                while codes:
                    c = codes.pop(0)
                    if c in (38, 48):
                        if codes.pop(0) == 2:
                            col, codes = tuple(codes[:3]), codes[3:]
                        else:
                            col = color256(codes.pop(0))
                        fg, bg = (col, bg) if c == 38 else (fg, col)
                    elif c == 0: fg, bg, bold, dim, rev = TEXT, None, False, False, False
                    elif c == 1: bold = True
                    elif c == 2: dim = True
                    elif c == 7: rev = True
                    elif c == 22: bold = dim = False
                    elif c == 27: rev = False
                    elif c == 39: fg = TEXT
                    elif c == 49: bg = None
                    elif 30 <= c <= 37: fg = BASIC[c - 30]
                    elif 40 <= c <= 47: bg = BASIC[c - 40]
                    elif 90 <= c <= 97: fg = BASIC[c - 90]
                continue
            for ch in part:
                f, b = (bg or BACK, fg) if rev else (fg, bg)
                if dim:
                    f = tuple((a * 6 + c * 4) // 10 for a, c in zip(f, b or BACK))
                left, top = 12 + x * W, 12 + y * H
                if b:
                    d.rectangle((left, top, left + W - 1, top + H - 1), fill=b)
                if ch == "─":
                    d.line((left, top + H // 2, left + W, top + H // 2), fill=f)
                elif ch in "▌▐":
                    d.rectangle((left + (W // 2 if ch == "▐" else 0), top, left + (W - 1 if ch == "▐" else W // 2), top + H - 1), fill=f)
                elif ch == "▬":
                    d.rectangle((left, top + 7, left + W - 1, top + 11), fill=f)
                elif ch != " ":
                    letters.append(((left, top), ch, BOLD if bold else REGULAR, f))
                x += 1
    for letter in letters:
        write(d, *letter)
    if caption:
        top = 12 + len(lines) * H + H // 2
        d.rectangle((0, top, img.width, img.height), fill=(54, 60, 92))
        key, _, text = caption.partition("|")
        if text:
            write(d, (20, top + 10), key, BOLD, (245, 225, 110))
        write(d, (20 + (len(key) + 2) * W, top + 10), text, REGULAR, (235, 238, 250))
    return img


NOW = datetime.datetime.now(datetime.timezone.utc)
CHATS = [  # title, account, minutes ago, tokens, folder, what "you" said
    ("Kafka lag alert", "B", 12, 182_000, "shop-infra", ["why does the Kafka consumer lag alert fire every night?", "ok, change the threshold and explain it in the runbook", "now open the pull request"]),
    ("Trip to Lisbon", "A", 95, 21_000, "notes", ["plan three days in Lisbon with a small kid", "less walking on day two please"]),
    ("Checkout page is slow", "B", 190, 346_000, "shop-web", ["the checkout page takes 4 seconds, find out why", "try it without the recommendations widget"]),
    ("Blog: dark mode", "A", 1500, 64_000, "blog", ["add a dark mode to my blog", "the code blocks are still white"]),
    ("Old test, can go", "A", 1580, 3_000, "notes", ["test"]),
    ("Terraform for staging", "B", 1700, 95_000, "shop-infra", ["split the staging Terraform state by team"]),
    ("Another test", "A", 1800, 2_000, "notes", ["hello"]),
    ("Budget spreadsheet", "A", 4500, 41_000, "notes", ["sort my bank export into categories"]),
    ("Postgres upgrade plan", "B", 6100, 210_000, "shop-infra", ["write a plan to go from Postgres 16 to 18", "what can go wrong with the Kafka connector?"]),
]
ANSWERS = ["I'll look at the recent changes first, then measure before I touch anything.",
           "Done. I kept the change small and added a short note that explains why.",
           "It works now. The details are in the last commit."]


def setup(home):
    for folder, account in ((".", "A"), (".claude1", "B")):
        (home / folder).mkdir(exist_ok=True)
        (home / folder / ".claude.json").write_text(json.dumps({"oauthAccount": {"accountUuid": account}}))
    subprocess.run([REPO / "install.sh", "--names", "personal", "work"], check=True, stdout=subprocess.DEVNULL)
    for title, account, ago, tokens, folder, said in CHATS:
        cwd = home / folder
        cwd.mkdir(exist_ok=True)
        at = NOW - datetime.timedelta(minutes=ago + 6 * len(said))
        rows = [{"type": "session-owner", "accountUuid": account}]
        for n, text in enumerate(said):
            for who, content in (("user", text), ("assistant", [{"type": "text", "text": ANSWERS[n % 3]}])):
                at += datetime.timedelta(minutes=3)
                message = {"role": who, "content": content}
                if who == "assistant":
                    message.update(id=str(uuid.uuid4()), model="demo", usage={"input_tokens": tokens, "output_tokens": tokens // 60})
                rows.append({"type": who, "uuid": str(uuid.uuid4()), "timestamp": at.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
                             "cwd": str(cwd), "message": message})
        rows.append({"type": "custom-title", "customTitle": f"[{'work' if account == 'B' else 'personal'}] {title}"})
        project = home / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(cwd))
        project.mkdir(parents=True, exist_ok=True)
        (project / f"{uuid.uuid4()}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def tmux(*args):
    return subprocess.run(["tmux", "-L", "two-hats-demo", "-f", "/dev/null", *args], capture_output=True, text=True).stdout


def record(name, steps):
    """steps: (keys, caption, seconds to show). Text in keys is typed one letter at a time."""
    home = pathlib.Path(tempfile.mkdtemp(prefix="demo-"))
    os.environ.update(HOME=str(home), DEMO_NOW=NOW.isoformat(timespec="milliseconds").replace("+00:00", "Z"), PS1="$ ",
                      PATH=f"{REPO}/demo:{home}/.local/bin:{PATH}", LESSHISTFILE="-")
    os.environ.pop("CLAUDE_CONFIG_DIR", None)
    frames, times = [], []

    def shot(caption, seconds):
        screen = tmux("capture-pane", "-p", "-e").rstrip("\n")
        screen = screen.replace(str(home), "~")
        screen += "\n" * (ROWS - 1 - screen.count("\n"))
        image = draw(screen, caption)
        if frames and frames[-1].tobytes() == image.tobytes():
            times[-1] += int(seconds * 1000)
        else:
            frames.append(image)
            times.append(int(seconds * 1000))

    try:
        setup(home)
        tmux("new-session", "-d", "-x", str(COLS), "-y", str(ROWS), "-c", str(home), "sh")
        tmux("set", "-g", "status", "off")
        time.sleep(0.7)
        for keys, caption, seconds in steps:
            for key in keys if isinstance(keys, list) else list(keys):
                tmux("send-keys", *(["-l", key] if len(key) == 1 else [key]))
                time.sleep(1.3 if len(key) > 1 else 0.12)
                shot(caption, 0.09 if len(key) == 1 else 0.35)
            time.sleep(0.5)
            shot(caption, seconds)
    finally:
        tmux("kill-server")
        shutil.rmtree(home)
    every = Image.new("RGB", (frames[0].width, frames[0].height * len(frames)))
    for n, frame in enumerate(frames):
        every.paste(frame, (0, n * frame.height))
    palette = every.quantize(160)
    frames = [f.quantize(palette=palette, dither=Image.Dither.NONE) for f in frames]
    frames[0].save(REPO / f"docs/{name}.gif", save_all=True, append_images=frames[1:], duration=times, loop=0, optimize=True)
    print(name, len(frames), "frames", sum(times) / 1000, "s", (REPO / f"docs/{name}.gif").stat().st_size // 1024, "kB")


def statusline():
    home = pathlib.Path(tempfile.mkdtemp(prefix="demo-"))
    os.environ.update(HOME=str(home), PATH=f"{REPO}/demo:{PATH}", COLUMNS="150")
    try:
        setup(home)
        usage = home / ".cache/claude-usage"
        usage.mkdir(parents=True)
        (usage / "last-try").touch()
        local = datetime.datetime.now(datetime.timezone.utc)
        for label, five, week, hours in (("claude", 12, 36, 4.3), ("claude1", 64, 83, 1.6)):
            reset = (local + datetime.timedelta(hours=hours)).strftime("%b %-d, %-I:%M%p").replace("AM", "am").replace("PM", "pm")
            (usage / label).write_text(f"Current session: {five}% used · resets {reset} (Etc/UTC)\n"
                                       f"Current week (all models): {week}% used · resets {(local + datetime.timedelta(days=3)).strftime('%b %-d')}, 7am (Etc/UTC)\n")
        info = {"model": {"display_name": "Opus"}, "context_window": {"remaining_percentage": 82, "context_window_size": 1_000_000,
                "current_usage": {"input_tokens": 182_000}}}
        out = subprocess.run([home / ".claude/statusline/statusline.sh", "claude1"], input=json.dumps(info), capture_output=True, text=True,
                             env={**os.environ, "TZ": "UTC"}).stdout
        plain = re.sub(r"\x1b\[[0-9;]*m", "", out)
        draw(out, "").crop((0, 0, len(plain) * W + 24, H + 24)).save(REPO / "docs/statusline.png")
        print("statusline", plain)
    finally:
        shutil.rmtree(home)


PATH = os.environ["PATH"]
OPEN = [("cwork", "|", 0.3), (["Enter"], "cwork|all chats of both accounts, newest first", 2.2)]
record("find", OPEN + [(["Down", "Down"], "↑ ↓|the preview shows how a chat started and where you left off", 1.8),
                       ("kafka", "type|to search, also in everything you wrote in the chats", 2.6),
                       (["C-u"], "type|to search, also in everything you wrote in the chats", 0.4),
                       ("yesterday", "type|a day works too", 2.2)])
record("switch", OPEN + [(["C-o"], "Ctrl+O|continue this chat in the other account", 3.0),
                         ("cwork", "|", 0.2), (["Enter"], "cwork|one row: now in personal, the old copy is hidden", 3.2)])
record("fork", OPEN + [(["Down", "C-f"], "Ctrl+F|fork this chat: try something else, keep the first one", 3.0),
                       ("cwork", "|", 0.2), (["Enter"], "cwork|the fork ⑂ and the first chat are both there", 3.2)])
record("read", OPEN + [(["C-v"], "Ctrl+V|read the whole chat, without opening it or using tokens", 3.4), (["q"], "q|back to the list", 1.2)])
record("delete", OPEN + [("test", "type|to find what you don't need", 1.2), (["C-a"], "Ctrl+A|mark all shown (Tab marks one)", 1.8),
                         (["C-x"], "Ctrl+X|move them to the trash", 2.0), (["y", "Enter"], "y|gone; cwork --restore brings them back", 1.5),
                         (["C-u"], "|", 1.8)])
statusline()
