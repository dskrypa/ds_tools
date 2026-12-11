from __future__ import annotations

import logging
import re
from abc import ABC, abstractmethod
from functools import reduce
from itertools import product
from operator import mul
from typing import TYPE_CHECKING, Collection, Iterator

import enchant

if TYPE_CHECKING:
    from pathlib import Path

    Letters = Collection[str] | None

__all__ = ['WordleWord']
log = logging.getLogger(__name__)

ALL_LETTERS = frozenset('ABCDEFGHIJKLMNOPQRSTUVWXYZ')


class Slot:
    word: WordleWord

    def __init__(self, value: str | None = None, *, bad: Letters = ''):
        self.value = value.upper() if value else None
        self._bad = set(map(str.upper, bad)) if bad else set()

    def __str__(self) -> str:
        if self.value:
            return self.value
        return f'[^{"".join(sorted(self._bad))}]'

    def candidates(self) -> set[str] | frozenset[str]:
        if self.value:
            return {self.value}

        return ALL_LETTERS - self.word.bad - self._bad

    def matches(self, char: str) -> bool:
        if len(char) != 1:
            return False

        if self.value:
            return self.value == char.upper()

        return char.upper() not in (self._bad | self.word.bad)


class Word(ABC):
    @abstractmethod
    def find_candidates(self) -> Iterator[str]:
        raise NotImplementedError

    def find_solutions(self) -> Iterator[str]:
        is_word = enchant.Dict('en_us').check
        for candidate in self.find_candidates():
            if is_word(candidate):
                yield candidate

    def get_solutions(self) -> list[str]:
        return list(self.find_solutions())

    def get_file_solutions(self, path: Path | str, min_size: int = 4) -> list[str]:
        return sorted(self.find_file_solutions(path, min_size))

    def find_file_solutions(self, path: Path | str, min_size: int = 4) -> Iterator[str]:
        with open(path, 'r', encoding='utf-8') as f:
            for word in map(str.strip, f):
                if len(word) >= min_size and self.is_solution(word):
                    yield word

    @abstractmethod
    def is_solution(self, word: str) -> bool:
        raise NotImplementedError


class WordleWord(Word):
    def __init__(self, *slots: Slot, bad: Letters = '', good: Letters = ''):
        if not slots:
            self.slots = (Slot(), Slot(), Slot(), Slot(), Slot())
        else:
            if (n := len(slots)) > 5:
                raise ValueError('Too many slots provided')
            elif n == 5:
                self.slots = tuple(slots)
            else:
                self.slots = tuple(*slots, *(Slot() for _ in range(5 - n)))

        for slot in self.slots:
            slot.word = self

        self.bad = set(map(str.upper, bad)) if bad else set()
        self.good = set(map(str.upper, good)) if good else set()

    @classmethod
    def parse(cls, word: str, bad: Letters = '', good: Letters = '') -> WordleWord:
        pat = re.compile(r'\[\^(?P<bad>[A-Z]+)]|(?P<exact>[A-Z])', re.IGNORECASE)
        slots = []
        for m in pat.finditer(word):
            if bad_chars := m.group('bad'):
                slots.append(Slot(bad=bad_chars))
            else:
                slots.append(Slot(m.group('exact')))

        return cls(*slots, bad=bad, good=good)

    def __str__(self) -> str:
        return ''.join(map(str, self.slots))

    def find_candidates(self) -> Iterator[str]:
        candidates = [sorted(slot.candidates()) for slot in self.slots]
        possibilities: int = reduce(mul, map(len, candidates))  # noqa
        log.info(f'There are {possibilities:,d} possibilities to check...')

        must_include = self.good
        for candidate_letters in product(*candidates):
            candidate = ''.join(candidate_letters)
            if set(candidate) > must_include:
                yield candidate

    def is_solution(self, word: str) -> bool:
        if len(word) == 5 and set(word.upper()) > self.good:
            return all(slot.matches(char) for slot, char in zip(self.slots, word))
        return False


class BeeWord(Word):
    def __init__(self, required: Letters, allowed: Letters):
        self.required = set(map(str.upper, required)) if required else set()
        self.allowed = set(map(str.upper, allowed)) if allowed else set()
        self.all_chars = self.required | self.allowed

    def find_candidates(self, min_size: int = 4, max_size: int = 10) -> Iterator[str]:
        letters = sorted(self.all_chars)
        must_include = self.required
        for size in range(min_size, max_size + 1):
            candidates = [letters for _ in range(size)]
            possibilities: int = reduce(mul, map(len, candidates))  # noqa
            log.debug(f'There are {possibilities:,d} possibilities with {size=} to check...')

            for candidate_letters in product(*candidates):
                candidate = ''.join(candidate_letters)
                if set(candidate) > must_include:
                    yield candidate

    def is_solution(self, word: str) -> bool:
        return self.required <= set(word.upper()) <= self.all_chars
