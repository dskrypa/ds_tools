"""
2D rendering of a box that can be printed and folded into a 3D box.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime
from enum import Enum, IntEnum
from functools import cached_property, total_ordering
from math import ceil
from typing import TYPE_CHECKING, Collection, Iterator, Iterable

from PIL.Image import Image as PILImage, new as new_image
from PIL.ImageDraw import ImageDraw, Draw

from .colors import color_to_rgb, find_unused_color

if TYPE_CHECKING:
    from .typing import OptFloat, OptInt, XY

__all__ = []


class FlapSide(Enum):
    N = 'north'
    S = 'south'
    E = 'east'
    W = 'west'


class FaceSide(IntEnum):
    TOP = 1
    BACK = 2
    RIGHT = 3
    FRONT = 4
    BOTTOM = 5
    LEFT = 6


class Flap:
    def __init__(self, side: FlapSide, size: float, long_pct: float = 0.92):
        self.side = side
        self.size = int(size)
        self.long_pct = long_pct

    def draw(self, draw: ImageDraw, pos: XY, long_side: float):
        draw.polygon(self._get_points(*pos, long_side=long_side), outline='#000000')

    def _get_points(self, x: int, y: int, long_side: float) -> list[XY]:
        short_side = int(long_side * self.long_pct)
        long_side = int(long_side)
        short_delta = (long_side - short_side) // 2
        match self.side:
            case FlapSide.N:
                return [
                    (x + short_delta, y - self.size),
                    (x + short_delta + short_side, y - self.size),
                    (x + long_side, y),
                    (x, y),
                ]
            case FlapSide.S:
                return [
                    (x, y),
                    (x + long_side, y),
                    (x + short_delta + short_side, y + self.size),
                    (x + short_delta, y + self.size),
                ]
            case FlapSide.W:
                return [
                    (x - self.size, y + short_delta),
                    (x, y),
                    (x, y + long_side),
                    (x - self.size, y + short_delta + short_side),
                ]
            case FlapSide.E:
                return [
                    (x, y),
                    (x + self.size, y + short_delta),
                    (x + self.size, y + short_delta + short_side),
                    (x, y + long_side),
                ]


@total_ordering
class BoxFace:
    flaps: dict[FlapSide, Flap]

    def __init__(self, side: FaceSide, width: float, height: float, flaps: Collection[Flap] = ()):
        self.side = side
        self.width = int(width)
        self.height = int(height)
        self.flaps = {flap.side: flap for flap in flaps}

    # @cached_property
    # def full_width(self) -> int:
    #     width = self.width
    #     for flap in self.flaps.values():
    #         if flap.side in (FlapSide.E, FlapSide.W):
    #             width += flap.size
    #     return width
    #
    # @cached_property
    # def full_height(self) -> int:
    #     height = self.height
    #     for flap in self.flaps.values():
    #         if flap.side in (FlapSide.N, FlapSide.S):
    #             height += flap.size
    #     return height

    def __eq__(self, other: object) -> bool:
        if not isinstance(other, BoxFace):
            return False
        return (
            self.side == other.side
            and self.width == other.width
            and self.height == other.height
            and self.flaps == other.flaps
        )

    def __lt__(self, other) -> bool:
        if not isinstance(other, BoxFace):
            raise TypeError(f'Cannot compare {self.__class__.__name__} and {other.__class__.__name__} objects')
        if self.side == other.side:
            raise ValueError('Boxes cannot have multiple faces on the same side')
        return self.side < other.side

    def draw(self, draw: ImageDraw, pos: XY):
        """
        :param draw:
        :param pos: The top-left corner coordinates
        """
        x, y = pos
        if n_flap := self.flaps.get(FlapSide.N):
            n_flap.draw(draw, pos, self.width)
        elif w_flap := self.flaps.get(FlapSide.W):
            w_flap.draw(draw, pos, self.height)

        bbox = [(x, y), (x + self.width, y + self.height)]
        draw.rectangle(bbox, outline='#000000')

        y += self.height
        if s_flap := self.flaps.get(FlapSide.S):
            s_flap.draw(draw, (x, y), self.width)
        elif e_flap := self.flaps.get(FlapSide.E):
            e_flap.draw(draw, (x, y), self.height)


class Box(ABC):
    faces: dict[FaceSide, BoxFace]

    def __init__(self, width: float, height: float, depth: float, flap_size: float, flap_pct: float = 0.92):
        self.width = int(width)
        self.height = int(height)
        self.depth = int(depth)
        self.flap_size = int(flap_size)
        self.flap_pct = flap_pct

    @cached_property
    def faces(self) -> dict[FaceSide, BoxFace]:
        return {face.side: face for face in sorted(self.get_faces())}

    @abstractmethod
    def get_faces(self) -> Iterable[BoxFace]:
        raise NotImplementedError

    def _get_faces(self, include_top: bool = True) -> Iterator[BoxFace]:
        side_sides = (FlapSide.N, FlapSide.S) if include_top else (FlapSide.S,)
        side_flaps = [Flap(fs, self.flap_size, self.flap_pct) for fs in side_sides]

        if include_top:
            # Top is attached to back
            yield BoxFace(FaceSide.TOP, self.width, self.depth, [Flap(FlapSide.N, self.flap_size, self.flap_pct)])

        yield BoxFace(FaceSide.BACK, self.width, self.height, [Flap(FlapSide.W, self.flap_size, self.flap_pct)])
        yield BoxFace(FaceSide.LEFT, self.depth, self.height, side_flaps)
        yield BoxFace(FaceSide.FRONT, self.width, self.height)
        # Bottom is attached to front
        yield BoxFace(FaceSide.BOTTOM, self.width, self.depth, [Flap(FlapSide.S, self.flap_size, self.flap_pct)])
        yield BoxFace(FaceSide.RIGHT, self.depth, self.height, side_flaps)

    @cached_property
    def image_size(self) -> tuple[int, int]:
        width = self.width * 2 + self.depth * 2 + self.flap_size + 6  # 6 lines between shapes / on outer edges
        height = self.height + self.depth * 2 + self.flap_size * 2 + 5  # 5 lines between shapes / on outer edges
        return ceil(width), ceil(height)

    def draw(self) -> PILImage:
        image = new_image('RGB', self.image_size, '#FFFFFF')
        draw = Draw(image, 'RGB')

        x = y = self.flap_size + 1
        for side, face in self.faces.items():
            face.draw(draw, (x, y))
            match side:
                case FaceSide.TOP | FaceSide.FRONT:
                    y += face.height
                case FaceSide.BACK | FaceSide.RIGHT:
                    x += face.width
                case FaceSide.BOTTOM:
                    x += face.width
                    y -= self.height

        return image


class ClosedBox(Box):
    def get_faces(self) -> Iterable[BoxFace]:
        return self._get_faces(True)


class OpenBox(Box):
    def get_faces(self) -> Iterable[BoxFace]:
        return self._get_faces(False)

