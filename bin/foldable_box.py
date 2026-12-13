#!/usr/bin/env python

from __future__ import annotations

import logging
import sys

from cli_command_parser import Command, ParamGroup, Option, Counter, main
from cli_command_parser.inputs import Path as IPath, NumRange

from ds_tools.fs.paths import path_repr
from ds_tools.images.foldable_box import PAPER_SIZES, ClosedBox, OpenBox, SizeUnit, INNER_PCT_DEFAULT

log = logging.getLogger(__name__)

FLAP_PCT = NumRange(float, min=0.01, max=1.0)  # noqa


class FoldableBoxCLI(Command, option_name_mode='*-'):
    """Draw the outline of a box that can be printed, cut, and folded."""

    with ParamGroup('Box'):
        # fmt: off
        width = Option('-w', type=float, required=True, help='Box width')
        height = Option('-H', type=float, required=True, help='Box height')
        depth = Option('-d', type=float, required=True, help='Box depth')
        flap = Option('-f', type=float, required=True, help='Flap size / protuberance')
        inner_flap = Option(  # noqa
            '-i', type=FLAP_PCT, default=INNER_PCT_DEFAULT, help='Size of the inner side (when folded) of flaps as a percentage of the outer side'
        )
        unit = Option('-u', type=SizeUnit, required=True, help='Unit that was used for width/height/depth measurements')
        top = Option('-t', choices=('closed', 'open'), default='closed', help='Box top type')
        # fmt: on

    with ParamGroup('Output'):
        paper_size = Option(choices=PAPER_SIZES, default='Letter', help='Paper size')
        dpi = Option(type=int, default=300, help='Output resolution as dots per inch')
        output = Option('-o', type=IPath(type='file', exists=False), required=True, help='Output PDF path')
        orientation = Option('-O', choices=('auto', 'portrait', 'landscape'), default='auto', help='Paper orientation')

    with ParamGroup('Common'):
        verbose = Counter('-v', help='Increase logging verbosity (can specify multiple times)')

    def _init_command_(self):
        from ds_tools.logging import init_logging

        init_logging(self.verbose, log_path=None)

    def main(self):
        box = self.init_box()
        try:
            paper_size_px = self.get_paper_size(box)
        except ValueError as e:
            log.error(e)
            sys.exit(1)

        image = box.draw(paper_size_px)
        log.info(f'Saving {path_repr(self.output)}')
        with self.output.open('wb') as f:
            image.save(f, 'PDF', resolution=self.dpi)

    def init_box(self) -> ClosedBox | OpenBox:
        width_px = self.unit.convert(self.width, SizeUnit.PIXELS, self.dpi)
        height_px = self.unit.convert(self.height, SizeUnit.PIXELS, self.dpi)
        depth_px = self.unit.convert(self.depth, SizeUnit.PIXELS, self.dpi)
        flap_px = self.unit.convert(self.flap, SizeUnit.PIXELS, self.dpi)
        log.debug(f'Using face dimensions w={width_px} px x h={height_px} px x d={depth_px} px and flaps={flap_px} px')
        box_cls = ClosedBox if self.top == 'closed' else OpenBox
        return box_cls(width_px, height_px, depth_px, flap_px, self.inner_flap)

    def get_paper_size(self, box: ClosedBox | OpenBox) -> tuple[int, int]:
        paper_size_px = PAPER_SIZES[self.paper_size].size_px(self.dpi)
        match self.orientation:
            case 'portrait':
                if box.image_size <= paper_size_px:
                    return paper_size_px.size
            case 'landscape':
                rotated = paper_size_px.rotate()
                if box.image_size <= rotated:
                    return rotated.size
            case 'auto':
                for paper_size in (paper_size_px.rotate(), paper_size_px):
                    if box.image_size <= paper_size:
                        return paper_size.size

        raise ValueError(
            f'The flat box size ({box.image_size}) is too large for the paper size ({paper_size_px})'
            f' with orientation={self.orientation!r}'
        )


if __name__ == '__main__':
    main()
