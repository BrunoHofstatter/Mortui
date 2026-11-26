"""Signal Conflict (doc 08 §11). Pure module: no pygame.

Each prompt is a big arrow (left / up / right / down) with a direction word on it. The banner says which counts:
FOLLOW THE ARROW ("arrow") or READ THE WORD ("word"); the player presses the matching direction (arrow keys or
WASD). A right press goes straight to the next prompt; a wrong one costs a heart and also moves on. After
`prompts` prompts with a heart left the attempt is won; the last heart or the timer fails it. On a fail the rule
and the right direction of the last prompt show.

The whole sequence is drawn at setup: the first rule at random, then the rule switches every
`rule_switch_every` (low..high) prompts; a prompt is conflicting (arrow and word differ) with `conflict_chance`.
On the prompt where the rule switches, input is ignored for `switch_grace` s (the banner flashes), so a reflex
press doesn't cost a heart.
"""

from __future__ import annotations

from mortui.data import texts
from mortui.tasks import base

DIRECTIONS = ("left", "up", "right", "down")
RULES = ("arrow", "word")


def make_prompts(v: dict, draw) -> list[dict]:
    """[{arrow, word, rule, switch}] for one instance (switch = the rule changed on this prompt)."""
    n = int(v["prompts"])
    lo, hi = v["rule_switch_every"]
    rule = draw.choice("signal rule", RULES)
    left = draw.randint("signal switch", lo, hi)
    out = []
    for i in range(n):
        switch = False
        if i > 0 and left <= 0:
            rule = "word" if rule == "arrow" else "arrow"
            left = draw.randint("signal switch", lo, hi)
            switch = True
        left -= 1
        arrow = draw.choice("signal arrow", DIRECTIONS)
        if draw.random("signal conflict") < float(v["conflict_chance"]):
            word = draw.choice("signal word", [d for d in DIRECTIONS if d != arrow])
        else:
            word = arrow
        out.append({"arrow": arrow, "word": word, "rule": rule, "switch": switch})
    return out


def answer(prompt: dict) -> str:
    """The direction that counts for this prompt."""
    return prompt["arrow"] if prompt["rule"] == "arrow" else prompt["word"]


class SignalConflict(base.Task):
    key = "signal_conflict"
    has_hearts = True

    def setup(self) -> None:
        self.prompts = make_prompts(self.v, self.draw)
        self.total = len(self.prompts)
        self.grace = float(self.v["switch_grace"])
        self.index = 0
        self.right = 0
        self.shown_at: float | None = None           # task time the current prompt appeared
        self.last_press: tuple[float, str, bool] | None = None    # (t, direction, right) for the screen

    def start(self, t: float) -> None:
        super().start(t)
        if self.shown_at is None:
            self.shown_at = t

    @property
    def prompt(self) -> dict:
        return self.prompts[min(self.index, self.total - 1)]

    def in_grace(self, t: float) -> bool:
        """Input is ignored on a rule switch's prompt for switch_grace s."""
        p = self.prompt
        return bool(p["switch"]) and self.shown_at is not None and t - self.shown_at < self.grace - 1e-9

    # ---- input ----------------------------------------------------------------------------------------
    def press_dir(self, direction: str, t: float) -> bool | None:
        """An arrow key / WASD. None = ignored (grace, not running); True = right; False = wrong (a heart)."""
        if not self.running or direction not in DIRECTIONS or self.in_grace(t):
            return None
        p = self.prompt
        good = direction == answer(p)
        self.last_press = (t, direction, good)
        if good:
            self.right += 1
        else:
            self.mistake("wrong direction", t)
        if self.running:
            self.index += 1
            if self.index >= self.total:
                self.win(t)
            else:
                self.shown_at = t
        return good

    def solution(self) -> str | None:
        p = self.prompt                 # a wrong last press doesn't move on, so this is the one on screen
        return texts.fill(texts.TASK_SIGNAL_SOLUTION, {"rule": texts.TASK_SIGNAL_RULES[p["rule"]],
                                                       "dir": texts.TASK_SIGNAL_WORDS[answer(p)]})

    def answer_hint(self) -> str | None:
        return texts.TASK_SIGNAL_WORDS[answer(self.prompt)]

    def instruction_values(self) -> dict:
        return {"prompts": self.total, "hearts": self.hearts_max}

    def details(self) -> dict:
        p = self.prompt
        return {"prompt": f"{self.index + 1}/{self.total} (right {self.right})",
                "now": f"arrow {p['arrow']} · word {p['word']} · rule {p['rule']}{' · SWITCH' if p['switch'] else ''}",
                "answer": answer(p)}
