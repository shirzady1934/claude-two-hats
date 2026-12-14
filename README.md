# claude-two-hats

One person, two Claude Code accounts: say, **personal** and **work**. This makes them feel like one. Both see the same chats, and one list lets you find, continue, fork, read and delete them.

![Finding a chat](docs/find.gif)

## What you get

| | |
|---|---|
| **One list for both accounts** | `/cwork` shows every chat by day, with its account, size and where you left off |
| **Switch accounts mid-chat** | `/cswitch` continues the chat you are in with the other account |
| **No duplicates** | after a switch, the list shows only the newest copy |
| **Account names in titles** | `[personal] Trip to Lisbon`, `[work] Kafka lag alert` |
| **Limits of both accounts** | always visible in the status line |
| **Safe deleting** | chats go to a trash folder, and you can bring them back |

## Install

You need Linux, [Claude Code](https://code.claude.com), `fzf`, `jq`, `less` and Python 3.9 or newer. Tested with Claude Code 2.1.346 and fzf 0.75.

```sh
git clone https://github.com/shirzady1934/claude-two-hats ~/claude-two-hats
~/claude-two-hats/install.sh --names personal work
```

The first name is for your normal account (`~/.claude`), the second for the other one (`~/.claude1`). Choose any names you like, and run it again to change them. Without `--names` they are called `claude` and `claude1`.

Add the second account to your `~/.zshrc` or `~/.bashrc`:

```sh
alias claude1='CLAUDE_CONFIG_DIR="$HOME/.claude1" claude'
```

Open a new terminal, run `claude1` and log in to the second account. Then type `/cwork` in either one.

The installer links to the cloned folder, so keep it. `git pull` there updates everything.

## How to use it

Everything works inside Claude Code, also while Claude is busy. `cwork` and `cdel` work in a terminal too.

### Find a chat: `/cwork`

Type to search titles and everything you wrote in the chats. Days work too: `/cwork yesterday kafka`. The top line shows what is left of both accounts' limits, so you can see which one has room before you continue. Press Enter to continue a chat. Inside Claude Code it opens on top of the one you are in, and leaving it brings you back.

| Key | What it does |
|---|---|
| Enter | Continue the chat |
| Ctrl+O | Continue it in the other account |
| Ctrl+F | Fork it |
| Ctrl+V | Read all of it |
| Ctrl+R | Rename it |
| Tab | Mark it |
| Ctrl+A / Ctrl+D | Mark all shown / unmark all |
| Ctrl+X | Delete the marked chats |
| Esc | Close the list |

### Switch accounts: Ctrl+O or `/cswitch`

![Continuing a chat in the other account](docs/switch.gif)

Claude Code makes a copy for the other account, with the whole history. It asks you first, because the other account gets to see the chat. The copy keeps the chat's name. The list then shows only the copy, and the old chat closes when you come back to it. If you go on in both, both are shown.

### Fork: Ctrl+F

![Forking a chat](docs/fork.gif)

Try another idea without losing the first one. The fork gets a `⑂` after its name, and both chats stay. Claude Code saves a fork once you have written something in it.

### Read: Ctrl+V

![Reading a whole chat](docs/read.gif)

Shows everything you and Claude wrote, also from before a compaction. It only reads the file, so it uses no tokens. Up and PgUp go back, `g` jumps to the start, `/` searches, `q` returns to the list.

### Delete: Ctrl+X or `/cdel`

![Deleting chats](docs/delete.gif)

Mark as many as you want and delete them together. They move to `~/.claude/session-trash`. `/cwork --restore` brings them back. An open chat is never deleted. `/cdel` is a simpler list, only for deleting.

### Status line

![Status line](docs/statusline.png)

From left to right: the model and how much context is left, then how much is left of each account's 5-hour and weekly limits, and when they reset. The account you are in has the dot. Colours go from blue to yellow to orange, so they also work if you can't tell red from green.

The numbers of the other account come from Claude Code's own `/usage`, asked in the background at most every 5 minutes. That sends no prompt.

## Good to know

- **Both accounts can open all chats**, because they share one folder on your computer. If your employer does not allow work chats next to private ones, don't use this.
- **The first message after a switch costs more.** The other account has to read the whole chat once. Run `/compact` before switching to make it cheaper.
- **Keep the old chat after a switch.** If it was compacted, the copy holds only the part after that, and the older messages are in the old file. The list hides it, so you won't delete it by accident.
- **To see older messages in Claude Code**, press Ctrl+Home a few times.

## What the installer changes

- `~/.claude1/projects` and `~/.claude1/file-history` become links to the ones in `~/.claude`. Chats already there are merged first, and the originals stay in `*.before-merge-*`.
- The tools are linked into `~/.local/bin`, `~/.claude` and `~/.claude1`. Files they replace move to `~/.claude/before-two-accounts`.
- Both `settings.json` files get the hooks and the status line, after a backup. If you have a status line of your own, it stays.
- `cleanupPeriodDays` becomes 3650 if you have not set it. Otherwise Claude Code deletes chats after 30 days.

It does not touch your logins.

<details>
<summary>Uninstall</summary>

1. Delete the links: `rm ~/.local/bin/{cwork,cdel} ~/.claude{,1}/skills/{cwork,cdel} ~/.claude/hooks/tag-session.sh ~/.claude/statusline/{statusline,refresh-usage}.sh`
2. Remove the `tag-session.sh` hooks and the `statusLine` from both `settings.json` files, or put the `settings.json.before-*` backups back.
3. To separate the chats again, delete the links `~/.claude1/projects` and `~/.claude1/file-history`. All chats stay in `~/.claude`.

</details>

## What is in here

| File | What it is |
|---|---|
| `install.sh` | Sets everything up; safe to run again |
| `bin/cwork` | The list |
| `bin/cdel` | Deleting and restoring; `cwork` uses it too |
| `skills/` | The `/cwork`, `/cswitch` and `/cdel` commands |
| `hooks/tag-session.sh` | Puts the account name in chat titles |
| `statusline/` | The status line |
| `tests/test.py` | Installs into a throwaway home folder and checks the rules: `python3 tests/test.py` |
| `demo/record.py` | Makes the pictures above from the real tools and invented chats. Claude Code itself is a stand-in there. |

## License

[GNU General Public License v3.0](LICENSE). This is an independent project, not made or endorsed by Anthropic.
