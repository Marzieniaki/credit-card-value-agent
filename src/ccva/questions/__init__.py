"""Question selection: the next question to ask about a card, or a verdict.

Design: docs/superpowers/specs/2026-12-16-question-selection-design.md
"""

from ccva.questions.answers import AnswerError, Answers, check_answers
from ccva.questions.decide import MAX_QUESTIONS, MIN_QUESTIONS, Decision, decide, next_question
from ccva.questions.value_range import net_value_range, result_range

__all__ = [
    "MAX_QUESTIONS",
    "MIN_QUESTIONS",
    "AnswerError",
    "Answers",
    "Decision",
    "check_answers",
    "decide",
    "net_value_range",
    "next_question",
    "result_range",
]
