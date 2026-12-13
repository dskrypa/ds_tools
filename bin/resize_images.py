#!/usr/bin/env python

from __future__ import annotations

import logging
from functools import cached_property
from pathlib import Path

from cli_command_parser import Command, Option, Counter, Positional, SubCommand, ParamGroup, Flag, main
from cli_command_parser.inputs import Path as IPath
from PIL.Image import Image as PILImage, Resampling, open as image_open  # noqa

from ds_tools.fs.paths import iter_files, relative_path
from ds_tools.logging import init_logging

log = logging.getLogger(__name__)
Size = float | tuple[int, int]

RESAMPLE_FILTERS = {
    'box': Resampling.BOX,
    'cubic': Resampling.BICUBIC,
    'hamming': Resampling.HAMMING,
    'lanczos': Resampling.LANCZOS,
    'linear': Resampling.BILINEAR,
    'nearest': Resampling.NEAREST,
}


class Resizer(Command, description='Resize Images'):
    sub_cmd = SubCommand()
    verbose = Counter('-v', help='Increase logging verbosity (can specify multiple times)')
    output = Option(
        '-o', type=IPath(type='dir', resolve=True), required=True, help='Output directory to store modified files'
    )
    # dry_run = Flag('-D', help='Print the actions that would be taken instead of taking them')

    def _init_command_(self):
        init_logging(self.verbose, log_path=None)
        if not self.output.exists():
            self.output.mkdir(parents=True)


class Simple(Resizer):
    paths = Positional(nargs='+', help='The path(s) to the image file(s) that should be resized')

    with ParamGroup('Options'):
        rename = Flag('-R', help='Rename files that have their resolution in the file name')
        filter = Option('-f', choices=['ALL', *RESAMPLE_FILTERS], default='lanczos', help='Resample the image using the specified filter')
    with ParamGroup('Size Options', mutually_exclusive=True):
        multiplier = Option('-m', type=float, help='Scale both dimensions by the given amount')
        size = Option('-s', type=int, nargs=2, metavar='WIDTH HEIGHT', help='The width and height to use')

    def main(self):
        if self.filter == 'ALL':
            out_dirs = {(name, f): self.output.joinpath(name) for name, f in RESAMPLE_FILTERS.items()}
        else:
            out_dirs = {(self.filter, RESAMPLE_FILTERS[self.filter]): self.output}

        for out_dir in out_dirs.values():
            out_dir.mkdir(parents=True, exist_ok=True)

        size = self.size or self.multiplier
        log.info(f'Using {size=}')
        for path in iter_files(self.paths):
            img = ImageFile(path)
            for (name, resample_filter), out_dir in out_dirs.items():
                img.resize(size, resample_filter).save(out_dir, self.rename)


class Updown(Resizer):
    paths = Positional(nargs='+', help='The path(s) to the image file(s) that should be resized')
    with ParamGroup('Options'):
        rename = Flag('-R', help='Rename files that have their resolution in the file name')
        filter_1 = Option('-f1', choices=RESAMPLE_FILTERS, default='lanczos', help='Resample the image using the specified filter')
        filter_2 = Option('-f2', choices=RESAMPLE_FILTERS, default='lanczos', help='Resample the image using the specified filter')
    with ParamGroup('Size 1 Options', mutually_exclusive=True):
        multiplier_1 = Option('-m1', type=float, help='Scale both dimensions by the given amount')
        size_1 = Option('-s1', type=int, nargs=2, metavar='WIDTH HEIGHT', help='The width and height to use')
    with ParamGroup('Size 2 Options', mutually_exclusive=True):
        multiplier_2 = Option('-m2', type=float, help='Scale both dimensions by the given amount')
        size_2 = Option('-s2', type=int, nargs=2, metavar='WIDTH HEIGHT', help='The width and height to use')

    def main(self):
        filter_1 = RESAMPLE_FILTERS[self.filter_1]
        filter_2 = RESAMPLE_FILTERS[self.filter_2]

        size_1 = self.size_1 or self.multiplier_1
        size_2 = self.size_2 or self.multiplier_2

        for path in iter_files(self.paths):
            img = ImageFile(path)
            img.resize(size_1, filter_1).resize(size_2, filter_2).save(self.output, self.rename)


class ImageFile:
    def __init__(self, path: Path, image: PILImage | None = None, original: ImageFile | None = None):
        self.path = path
        self.image = image or image_open(path)      # type: PILImage
        self._original = original                   # type: ImageFile | None

    def __repr__(self) -> str:
        w, h = self.image.size
        return f'<ImageFile({self.rel_path!r})[{w}x{h}]>'

    @cached_property
    def rel_path(self) -> str:
        return relative_path(self.path)

    @cached_property
    def original(self) -> ImageFile:
        if self._original:
            return self._original.original
        return self

    def resize(self, size: Size, resample=None):
        old_w, old_h = self.image.size
        log.debug(f'Resizing from {(old_w, old_h)} to {size=}')
        try:
            new_w, new_h = size
        except (TypeError, ValueError):
            new_w = int(round(old_w * size))
            new_h = int(round(old_h * size))

        if old_w == new_w and old_h == new_h:
            log.info(f'Skipping {self.rel_path} - it is already {old_w}x{old_h}')
            return self
        else:
            log.info(f'Resizing {self.rel_path} from {old_w}x{old_h} to {new_w}x{new_h} with {resample=}')
            resized = self.image.resize((new_w, new_h), resample)
            return self.__class__(self.path, resized, self)

    def save(self, out_dir: Path, rename=False):
        dest_name = self.path.name
        if rename and self.original:
            old_w, old_h = self.original.image.size
            new_w, new_h = self.image.size
            dest_name = dest_name.replace(f'{old_w}x{old_h}', f'{new_w}x{new_h}')

        dest_path = out_dir.joinpath(dest_name)
        log.info(f'Saving {self.rel_path} as {relative_path(dest_path)}')
        self.image.save(dest_path)
        self.path = dest_path


if __name__ == '__main__':
    main()
