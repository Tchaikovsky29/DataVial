"""Remember which patients were behind each answer, so answers cannot be compared.

Two counts that are safe alone can still give someone away together: if 40
patients have an HbA1c above 5.7 and 39 have one above 5.8, subtracting them
describes one person. A new answer is therefore refused when its patients differ
from those behind an earlier answer by 1 to ``MIN_COUNT - 1`` people.

Memory lives only while the server runs, and is never written to disk.
"""

from collections import OrderedDict
from collections.abc import Iterable, Set
from threading import Lock

from .query import MIN_COUNT, Refused

MAX_ANSWERS = 500   # different answers one visitor can get
MAX_VISITORS = 500  # beyond this, the visitor seen longest ago is forgotten


class AnswerMemory:
    def __init__(self, everyone: Iterable[str]) -> None:
        # A group is stored as one integer with a bit per patient, which keeps
        # it small and makes counting the difference between two groups fast.
        self._bits = {patient: 1 << index for index, patient in enumerate(everyone)}
        self._published: set[int] = set()
        self._answers: OrderedDict[str, set[int]] = OrderedDict()
        self._lock = Lock()

    def publish(self, group: Set[str]) -> None:
        """Count a group as already answered for every visitor."""
        self._published.add(self._pack(group))

    def check(self, visitor: str, group: Set[str]) -> None:
        """Remember an answer about to be given, or raise Refused."""
        packed = self._pack(group)
        with self._lock:
            answers = self._answers.setdefault(visitor, set())
            self._answers.move_to_end(visitor)
            if len(self._answers) > MAX_VISITORS:
                self._answers.popitem(last=False)

            earlier = self._published | answers
            if packed in earlier:
                return  # Repeating an answer reveals nothing new.
            if any((packed ^ other).bit_count() < MIN_COUNT for other in earlier):
                raise Refused
            if len(answers) >= MAX_ANSWERS:
                raise Refused(f"Refused: the limit of {MAX_ANSWERS} different answers is reached.")
            answers.add(packed)

    def _pack(self, group: Set[str]) -> int:
        return sum(self._bits[patient] for patient in group)
