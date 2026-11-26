"""Quick Math (doc 08 §3). Pure module: no pygame.

One question at a time, a typed whole-number answer, Enter. A correct answer moves to the next question; a
wrong one fails the attempt (no hearts), and so does the timer. On a fail the question and its answer show.

Generation (every range in balance.TASKS["quick_math"][difficulty]):
- Easy, a random type per question: a + b (both in `add`), a - b (both in `sub`, a > b), a x b (both in `mul`).
- Hard: a x b (a in `mul_a`, b in `mul_b`), a + b x c or a - b x c (a in `mixed_a`, b and c in `mixed_bc`; normal
  order of operations, negative answers possible), a - b with b allowed to be larger (both in `sub`).
"""

from __future__ import annotations

from mortui.data import texts
from mortui.tasks import base

EASY_TYPES = ("add", "sub", "mul")
HARD_TYPES = ("mul", "mixed", "sub_any")


def question(difficulty: str, v: dict, draw) -> tuple[str, int, str]:
    """(text, answer, type) of one new question."""
    ri = draw.randint
    if difficulty == "easy":
        kind = draw.choice("math type", EASY_TYPES)
        if kind == "add":
            a, b = ri("math a", *v["add"]), ri("math b", *v["add"])
            return _fmt("add", a, b), a + b, kind
        if kind == "sub":
            lo, hi = v["sub"]
            a = ri("math a", lo + 1, hi)              # a > b: a needs room above the lowest b
            b = ri("math b", lo, a - 1)
            return _fmt("sub", a, b), a - b, kind
        a, b = ri("math a", *v["mul"]), ri("math b", *v["mul"])
        return _fmt("mul", a, b), a * b, kind
    kind = draw.choice("math type", HARD_TYPES)
    if kind == "mul":
        a, b = ri("math a", *v["mul_a"]), ri("math b", *v["mul_b"])
        return _fmt("mul", a, b), a * b, kind
    if kind == "mixed":
        a = ri("math a", *v["mixed_a"])
        b, c = ri("math b", *v["mixed_bc"]), ri("math c", *v["mixed_bc"])
        if draw.randint("math sign", 0, 1):
            return _fmt("add_mul", a, b, c), a + b * c, kind
        return _fmt("sub_mul", a, b, c), a - b * c, kind
    a, b = ri("math a", *v["sub"]), ri("math b", *v["sub"])
    return _fmt("sub", a, b), a - b, kind


def _fmt(form: str, *nums) -> str:
    return texts.TASK_MATH_FORMS[form].format(*nums)


class QuickMath(base.Task):
    key = "quick_math"

    def setup(self) -> None:
        self.questions = int(self.v["questions"])
        self.done = 0
        self.buffer = ""
        self.last_wrong: int | None = None
        self.q_text, self.q_answer, self.q_type = question(self.difficulty, self.v, self.draw)

    # ---- input ----------------------------------------------------------------------------------------
    def type_char(self, ch: str) -> None:
        if self.running:
            self.buffer = base.type_char(self.buffer, ch)

    def backspace(self) -> None:
        if self.running:
            self.buffer = base.backspace(self.buffer)

    def submit(self, t: float) -> bool | None:
        """Enter. None = nothing (empty field); True = correct; False = wrong (the attempt fails)."""
        if not self.running:
            return None
        got = base.parse_answer(self.buffer)
        if got is None:
            return None
        if got != self.q_answer:
            self.last_wrong = got
            self.mistake("wrong answer", t)
            return False
        self.done += 1
        self.buffer = ""
        if self.done >= self.questions:
            self.win(t)
        else:
            self.q_text, self.q_answer, self.q_type = question(self.difficulty, self.v, self.draw)
        return True

    def answer(self, value: int, t: float) -> bool | None:
        """Type a whole answer and press Enter (commands, tests)."""
        self.buffer = ""
        for ch in str(value):
            self.type_char(ch)
        return self.submit(t)

    # ---- describe ---------------------------------------------------------------------------------------
    def solution(self) -> str | None:
        return texts.fill(texts.TASK_MATH_SOLUTION, {"q": self.q_text, "a": self.q_answer})

    def details(self) -> dict:
        return {"question": f"{self.done + 1}/{self.questions}: {self.q_text} = {self.q_answer} ({self.q_type})",
                "typed": self.buffer or "-"}
