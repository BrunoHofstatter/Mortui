"""Command registry (doc 13 §3, §4). Pure module: no pygame.

One registry is used by the console, dev keys, scenarios, automation and presentation, so a command
written once works everywhere. Each system registers its own commands next to its code with a
`register_commands(reg)` function.

Grammar:   verb [subcommand] [arguments] [key=value]      several commands:  cmd1 ; cmd2
- Words are split on spaces; "double quotes" keep spaces ("master bedroom").
- Checked first, then run: a line (with all its `;` parts) is fully checked before anything runs.
  A bad argument runs nothing and names the bad part ("Unknown creature 'hond'. Did you mean 'hound'?").
- Set vs add: an `amount` argument reads `500` as set and `+500` / `-20` as add.
- Every command returns what it did (a string or a list of lines).
"""

from __future__ import annotations

import difflib
from dataclasses import dataclass, field
from typing import Any, Callable


class CommandError(Exception):
    """A line that can't run. The message names the bad part."""


# ---- argument types ------------------------------------------------------------------------------
INT, FLOAT, STR, CHOICE, AMOUNT, ONOFF, REST = "int", "float", "str", "choice", "amount", "onoff", "rest"


@dataclass(frozen=True)
class Amount:
    """`500` = set to 500, `+500` = add 500, `-20` = add -20."""
    add: bool
    value: float

    def apply(self, current: float) -> float:
        return current + self.value if self.add else self.value


@dataclass
class Arg:
    name: str
    type: str = STR
    optional: bool = False
    default: Any = None
    choices: list | Callable[[Any], list] | None = None   # list, or fn(ctx) -> list (Tab + checks)
    what: str = ""                     # word used in errors: "Unknown <what> 'x'" (default: the name)
    check: Callable[[Any], str | None] | None = None      # fn(value) -> error text or None
    help: str = ""

    def choice_list(self, ctx) -> list[str]:
        if self.type == ONOFF:
            return ["on", "off"]
        if self.choices is None:
            return []
        values = self.choices(ctx) if callable(self.choices) else self.choices
        return [str(v) for v in values]

    def usage(self) -> str:
        if self.type == ONOFF:
            inner = "on|off"
        elif self.type == CHOICE and isinstance(self.choices, (list, tuple)) and len(self.choices) <= 6:
            inner = "|".join(str(c) for c in self.choices)
        elif self.type == REST:
            inner = f"{self.name}..."
        else:
            inner = self.name
        return f"[{inner}]" if self.optional else f"<{inner}>"


@dataclass
class Command:
    name: str                                   # "freeze", or "cam zoom" for a subcommand
    fn: Callable[..., Any]                      # fn(ctx, **args) -> str | list[str] | None
    args: list[Arg] = field(default_factory=list)
    options: list[Arg] = field(default_factory=list)     # key=value
    help: str = ""
    example: str = ""

    def usage(self) -> str:
        parts = [self.name] + [a.usage() for a in self.args] + [f"[{o.name}=…]" for o in self.options]
        return " ".join(parts)


@dataclass
class Call:
    """One checked command, ready to run."""
    command: Command
    values: dict
    text: str


def did_you_mean(word: str, candidates, what: str) -> str:
    """"Unknown creature 'hond'. Did you mean 'hound'?" """
    cands = sorted({str(c) for c in candidates})
    low = {c.lower(): c for c in cands}
    close = difflib.get_close_matches(word.lower(), list(low), n=1, cutoff=0.6)
    hint = f" Did you mean '{low[close[0]]}'?" if close else ""
    return f"Unknown {what} '{word}'.{hint}"


# ---- tokenizer -----------------------------------------------------------------------------------
def split_commands(line: str) -> list[str]:
    """Split on `;` outside quotes. Empty parts are dropped."""
    parts, cur, quoted = [], [], False
    for ch in line:
        if ch == '"':
            quoted = not quoted
        if ch == ";" and not quoted:
            parts.append("".join(cur))
            cur = []
        else:
            cur.append(ch)
    parts.append("".join(cur))
    return [p.strip() for p in parts if p.strip()]


def tokenize(text: str) -> tuple[list[str], bool]:
    """Words of one command. Returns (words, open_quote). A trailing space starts a new empty word."""
    words, cur, quoted, in_word = [], [], False, False
    for ch in text:
        if ch == '"':
            quoted = not quoted
            in_word = True
        elif ch.isspace() and not quoted:
            if in_word:
                words.append("".join(cur))
                cur, in_word = [], False
        else:
            cur.append(ch)
            in_word = True
    if in_word:
        words.append("".join(cur))
    return words, quoted


def quote(word: str) -> str:
    return f'"{word}"' if (" " in word or not word) else word


# ---- registry ------------------------------------------------------------------------------------
class Registry:
    def __init__(self):
        self.commands: dict[str, Command] = {}
        self._add_builtins()

    # ---- registering -----------------------------------------------------------------------------
    def add(self, name: str, fn, args=None, options=None, help: str = "", example: str = "") -> Command:
        name = " ".join(name.split())
        if name in self.commands:
            raise ValueError(f"command {name!r} registered twice")
        cmd = Command(name, fn, list(args or []), list(options or []), help, example)
        self.commands[name] = cmd
        return cmd

    def verbs(self) -> list[str]:
        return sorted({n.split(" ")[0] for n in self.commands})

    def subcommands(self, verb: str) -> list[str]:
        return sorted(n.split(" ", 1)[1] for n in self.commands if n.startswith(verb + " "))

    # ---- checking --------------------------------------------------------------------------------
    def parse(self, line: str, ctx=None) -> list[Call]:
        """Check a whole line (all its `;` parts). Raises CommandError naming the first bad part."""
        calls = []
        for part in split_commands(line):
            calls.append(self._parse_one(part, ctx))
        return calls

    def _find(self, words: list[str]) -> tuple[Command, list[str]]:
        verb = words[0].lower()
        if verb not in self.verbs():
            raise CommandError(did_you_mean(words[0], self.verbs(), "command") + " Type 'help' for the list.")
        subs = self.subcommands(verb)
        if subs and len(words) > 1 and words[1].lower() in subs:
            return self.commands[f"{verb} {words[1].lower()}"], words[2:]
        if verb in self.commands:
            return self.commands[verb], words[1:]
        if len(words) < 2:
            raise CommandError(f"'{verb}' needs one of: {', '.join(subs)}.")
        raise CommandError(did_you_mean(words[1], subs, f"'{verb}' subcommand"))

    def _parse_one(self, text: str, ctx) -> Call:
        words, open_quote = tokenize(text)
        if open_quote:
            raise CommandError(f"Missing closing quote in '{text}'.")
        if not words:
            raise CommandError("Empty command.")
        cmd, rest = self._find(words)
        values: dict = {}
        opts = {o.name: o for o in cmd.options}
        positional = []
        has_rest = any(a.type == REST for a in cmd.args)
        for w in rest:
            key, eq, val = w.partition("=")
            # Free-text commands take key=value only BEFORE the text, and only known options (slice 24:
            # `announce kind=hint Hold E to repair.`); after the first word it all belongs to the text.
            leading_opt = has_rest and not positional and eq and key.lower() in opts
            if eq and key and (not has_rest or leading_opt):
                opt = opts.get(key.lower())
                if opt is None:
                    if not opts:
                        raise CommandError(f"'{cmd.name}' takes no key=value options (got '{w}').")
                    raise CommandError(did_you_mean(key, list(opts), f"option for '{cmd.name}'"))
                if opt.name in values:
                    raise CommandError(f"Option '{opt.name}' given twice.")
                values[opt.name] = self._convert(opt, val, ctx, cmd)
            else:
                positional.append(w)
        args = cmd.args
        i = 0
        for arg in args:
            if arg.type == REST:
                if i < len(positional):
                    values[arg.name] = " ".join(positional[i:])
                    i = len(positional)
                    problem = arg.check(values[arg.name]) if arg.check is not None else None
                    if problem:
                        raise CommandError(f"Bad {arg.what or arg.name} '{values[arg.name]}' for "
                                           f"'{cmd.name}': {problem}")
                elif not arg.optional:
                    raise CommandError(f"'{cmd.name}' needs {arg.usage()}. Usage: {cmd.usage()}")
                else:
                    values[arg.name] = arg.default
                continue
            if i < len(positional):
                values[arg.name] = self._convert(arg, positional[i], ctx, cmd)
                i += 1
            elif arg.optional:
                values[arg.name] = arg.default
            else:
                raise CommandError(f"'{cmd.name}' needs {arg.usage()}. Usage: {cmd.usage()}")
        if i < len(positional):
            raise CommandError(f"Too many arguments for '{cmd.name}': '{positional[i]}'. Usage: {cmd.usage()}")
        for opt in cmd.options:
            values.setdefault(opt.name, opt.default)
        return Call(cmd, values, text)

    def _convert(self, arg: Arg, raw: str, ctx, cmd: Command):
        label = arg.what or arg.name
        if arg.type == INT:
            try:
                value = int(raw)
            except ValueError:
                raise CommandError(f"Bad {label} '{raw}' for '{cmd.name}': expected a whole number.") from None
        elif arg.type == FLOAT:
            try:
                value = float(raw)
            except ValueError:
                raise CommandError(f"Bad {label} '{raw}' for '{cmd.name}': expected a number.") from None
            if value != value or value in (float("inf"), float("-inf")):
                raise CommandError(f"Bad {label} '{raw}' for '{cmd.name}': expected a number.")
        elif arg.type == AMOUNT:
            add = raw[:1] in "+-" and len(raw) > 1
            try:
                num = float(raw)
            except ValueError:
                raise CommandError(f"Bad {label} '{raw}' for '{cmd.name}': expected a number, "
                                   f"or +n / -n to add.") from None
            value = Amount(add, num)
        elif arg.type in (CHOICE, ONOFF):
            options = arg.choice_list(ctx)
            match = next((o for o in options if o.lower() == raw.lower()), None)
            if match is None:
                # Unique start of the name, any case ("lib" -> "Library").
                starts = [o for o in options if o.lower().startswith(raw.lower())]
                if len(starts) == 1:
                    match = starts[0]
                elif len(starts) > 1:
                    raise CommandError(f"'{raw}' could be {', '.join(sorted(starts))}: type more of it.")
            if match is None:
                raise CommandError(did_you_mean(raw, options, label))
            value = match
        else:
            value = raw
        if arg.check is not None:
            problem = arg.check(value)
            if problem:
                raise CommandError(f"Bad {label} '{raw}' for '{cmd.name}': {problem}.")
        return value

    # ---- running ---------------------------------------------------------------------------------
    def run(self, line: str, ctx=None) -> list[str]:
        """Check the whole line, then run each part. Returns the output lines.
        A command that fails while running raises CommandError; earlier parts have already run."""
        out: list[str] = []
        for call in self.parse(line, ctx):
            out.extend(self.run_call(call, ctx))
        return out

    def run_call(self, call: Call, ctx) -> list[str]:
        result = call.command.fn(ctx, **call.values)
        if result is None:
            return []
        if isinstance(result, str):
            return [result]
        return [str(r) for r in result]

    def check(self, line: str, ctx=None) -> str | None:
        """Error text for a bad line, or None (used to check dev keys and later scenarios)."""
        try:
            self.parse(line, ctx)
        except CommandError as e:
            return str(e)
        return None

    # ---- Tab completion --------------------------------------------------------------------------
    def complete(self, line: str, ctx=None) -> tuple[str, list[str]]:
        """Complete the last word of the last `;` part. Returns (new line, candidates shown to the user)."""
        head, sep, tail = line.rpartition(";")
        prefix = head + sep + (" " if sep else "")
        tail_body = tail.lstrip() if sep else tail
        words, _open = tokenize(tail_body)
        if not tail_body or tail_body[-1].isspace() and not _open:
            words.append("")
        if not words:
            words = [""]
        done, partial = words[:-1], words[-1]
        cands = self._candidates(done, ctx)
        key, eq, val_part = partial.partition("=")
        if eq:
            opt_cands = self._option_values(done, key, ctx)
            cands = [f"{key}={c}" for c in opt_cands]
        matches = sorted({c for c in cands if c.lower().startswith(partial.lower())})
        if not matches:
            return line, []
        if len(matches) == 1:
            new_word = quote(matches[0])
            suffix = "" if matches[0].endswith("=") else " "
        else:
            new_word = _common_prefix(matches) or partial
            if " " in new_word:
                new_word = '"' + new_word
            suffix = ""
        new_tail = " ".join([quote(w) for w in done] + [new_word]) + suffix
        return prefix + new_tail, matches if len(matches) > 1 else []

    def _candidates(self, done: list[str], ctx) -> list[str]:
        if not done:
            return self.verbs()
        verb = done[0].lower()
        if verb not in self.verbs():
            return []
        subs = self.subcommands(verb)
        cmd_name, used = verb, done[1:]
        if subs and len(done) >= 2 and done[1].lower() in subs:
            cmd_name, used = f"{verb} {done[1].lower()}", done[2:]
        elif subs and len(done) == 1:
            base = self.commands.get(verb)
            first = base.args[0].choice_list(ctx) if base and base.args else []
            return subs + first
        cmd = self.commands.get(cmd_name)
        if cmd is None:
            return []
        positional = [w for w in used if "=" not in w]
        opts = [f"{o.name}=" for o in cmd.options if not any(w.startswith(o.name + "=") for w in used)]
        idx = len(positional)
        if idx < len(cmd.args):
            return cmd.args[idx].choice_list(ctx) + opts
        if cmd.args and cmd.args[-1].type == REST:
            return cmd.args[-1].choice_list(ctx)
        return opts

    def _option_values(self, done: list[str], key: str, ctx) -> list[str]:
        if not done:
            return []
        verb = done[0].lower()
        name = f"{verb} {done[1].lower()}" if len(done) > 1 and f"{verb} {done[1].lower()}" in self.commands else verb
        cmd = self.commands.get(name)
        opt = next((o for o in cmd.options if o.name == key.lower()), None) if cmd else None
        return opt.choice_list(ctx) if opt else []

    # ---- help ------------------------------------------------------------------------------------
    def help_lines(self, topic: str | None = None) -> list[str]:
        if not topic:
            lines = ["Commands (help <command> for details):"]
            row: list[str] = []
            for verb in self.verbs():
                subs = self.subcommands(verb)
                row.append(f"{verb} {'|'.join(subs)}" if subs and verb not in self.commands else verb)
                if len(row) == 6:
                    lines.append("  " + "  ·  ".join(row))
                    row = []
            if row:
                lines.append("  " + "  ·  ".join(row))
            lines.append("Several at once: cmd1 ; cmd2   ·   Tab completes   ·   Up/Down: history")
            return lines
        words, _ = tokenize(topic)
        verb = words[0].lower()
        names = [n for n in sorted(self.commands) if n == verb or n.startswith(verb + " ")]
        if len(words) > 1:
            full = f"{verb} {words[1].lower()}"
            names = [n for n in names if n == full] or names
        if not names:
            raise CommandError(did_you_mean(words[0], self.verbs(), "command"))
        lines = []
        for n in names:
            cmd = self.commands[n]
            lines.append(f"{cmd.usage()}   — {cmd.help}" if cmd.help else cmd.usage())
            for a in cmd.args + cmd.options:
                if a.help:
                    lines.append(f"    {a.name}: {a.help}")
            if cmd.example:
                lines.append(f"    example: {cmd.example}")
        return lines

    def _add_builtins(self) -> None:
        self.add("help", lambda ctx, topic=None: self.help_lines(topic),
                 args=[Arg("topic", REST, optional=True, choices=lambda ctx: self.verbs())],
                 help="list commands, or show one command's arguments", example="help timescale")
        self.add("echo", lambda ctx, text="": text, args=[Arg("text", REST, optional=True)],
                 help="print a line (handy in dev keys and scenarios)", example="echo hello")


def _common_prefix(words: list[str]) -> str:
    if not words:
        return ""
    first, last = min(words, key=str.lower), max(words, key=str.lower)
    i = 0
    while i < len(first) and i < len(last) and first[i].lower() == last[i].lower():
        i += 1
    return first[:i]
