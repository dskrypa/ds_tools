#!/usr/bin/env python

from __future__ import annotations

import logging
from functools import cached_property

from cli_command_parser import Command, ParamGroup, Positional, Option, Counter, SubCommand, main
from cli_command_parser.inputs import Path as IPath, Regex

from ds_tools.misc.find_words import BeeWord, WordleWord
from ds_tools.output.color import colored

log = logging.getLogger(__name__)


class WordFinder(Command, option_name_mode='*-'):
    """Find potential solutions for word puzzles."""

    sub_cmd = SubCommand()
    with ParamGroup('Common'):
        verbose = Counter('-v', help='Increase logging verbosity (can specify multiple times)')

    def _init_command_(self):
        from ds_tools.logging import init_logging

        init_logging(self.verbose, log_path=None)


class Wordle(WordFinder, help='Find potential solutions to a partially complete Wordle'):
    """
    Find potential solutions for 5-letter word puzzles.

    Example usage:

        $ find_words.py wordle '[^C][^E][^A][^S]E' -b rthn -g ceas
        There are 194,481 possibilities to check...
        Found 1 possible solution(s):
        SAUCE
    """

    pattern = Positional(help='Word pattern using regex-like syntax to indicate known and incorrect characters')
    good = Option('-g', help='Characters that are known to be present, but whose correct positions are unknown')
    bad = Option('-b', help='Characters that are definitely not present in the word')

    def main(self):
        word = WordleWord.parse(self.pattern, bad=self.bad, good=self.good)
        solutions = word.get_solutions()
        log.info(f'Found {len(solutions):,d} possible solution(s):')
        print('\n'.join(solutions))


class Bee(WordFinder, help='Find words that include the specified letters'):
    required = Positional(type=Regex(r'^[A-Za-z]$'), help='The letter that is required to be included')  # noqa
    allowed = Positional(type=Regex(r'^[A-Za-z]+$'), help='The other letters that may be included')  # noqa

    min_size = Option(type=int, default=4, help='Minimum word length')
    max_size = Option(type=int, default=10, help='Maximum word length')

    word_list = Option(
        '-w',
        type=IPath(type='file', exists=True),
        help='Find matches in the specified file instead of iterating over all possible letter combinations',
    )

    @cached_property
    def word(self) -> BeeWord:
        return BeeWord(self.required, self.allowed)  # noqa

    def main(self):
        """
        Example command to obtain a word list:

            $ aspell -d en_US dump master | aspell -l en expand > all_words.txt
        """
        if self.word_list:
            self.from_file()
        else:
            self.brute_force()

    def _print_solution(self, solution: str):
        size = len(solution)
        if set(solution.upper()) == self.word.all_chars:
            print(f'[{size:>2d}] {colored(solution, "cyan")}')
        else:
            print(f'[{size:>2d}] {solution}')

    def from_file(self):
        solutions = self.word.get_file_solutions(self.word_list, self.min_size)  # noqa
        log.info(f'Found {len(solutions):,d} solution(s):')
        for word in solutions:
            self._print_solution(word)

    def brute_force(self):
        for solution in self.word.find_solutions():
            self._print_solution(solution)


if __name__ == '__main__':
    main()
