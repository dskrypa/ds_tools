"""
2D rendering of a box that can be printed and folded into a 3D box.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum, IntEnum
from functools import cached_property, total_ordering
from math import ceil
from typing import TYPE_CHECKING, Collection, Generic, Iterator, Iterable, Literal, TypeVar, overload

from PIL.Image import Image as PILImage, new as new_image
from PIL.ImageDraw import ImageDraw, Draw

from ds_tools.core.mixins import MissingMixin

if TYPE_CHECKING:
    from .typing import XY

__all__ = []

INNER_PCT_DEFAULT: float = 0.9

N = TypeVar('N', bound=int | float)


class FlapSide(Enum):
    N = 'north'
    S = 'south'
    E = 'east'
    W = 'west'

    @cached_property
    def horizontal(self) -> bool:
        return self in (FlapSide.N, FlapSide.S)

    @cached_property
    def vertical(self) -> bool:
        return not self.horizontal

    @cached_property
    def behind(self) -> bool:
        """Whether this flap goes behind a given face's position or ahead of it."""
        return self in (FlapSide.N, FlapSide.W)


class FaceSide(IntEnum):
    TOP = 1
    BACK = 2
    RIGHT = 3
    FRONT = 4
    BOTTOM = 5
    LEFT = 6


class Flap:
    side: FlapSide
    size: int
    inner_pct: float

    def __init__(self, side: FlapSide, size: float, inner_pct: float = INNER_PCT_DEFAULT):
        """
        :param side: Where this flap should be drawn, relative to a given box face.
        :param size: How far this flap should protrude into the box.
        :param inner_pct: How long the inner side (once the box is folded) of this flap should be as a percentage of
          the outer side.
        """
        self.side = side
        self.size = int(size)
        self.inner_pct = inner_pct

    def draw(self, draw: ImageDraw, pos: XY, box: BoxFace):
        """
        Draw this flap relative to the given box face and its position.

        :param draw: The PIL ImageDraw object that facilitates drawing shapes.
        :param pos: The top-left corner coordinates for where the box face was drawn.
        :param box: The box that this flap is attached to.
        """
        x, y = pos
        match self.side:
            case FlapSide.S:
                y += box.height
            case FlapSide.E:
                x += box.width

        outer_len = box.width if self.side.horizontal else box.height
        draw.polygon(self._get_points(x, y, outer_len=outer_len), outline='#000000')

    def _get_points(self, x: int, y: int, outer_len: int) -> list[XY]:
        inner_len = int(outer_len * self.inner_pct)  # Inner side (once the box is folded) length
        inner_delta = (outer_len - inner_len) // 2
        protuberance = (-1 * self.size) if self.side.behind else self.size
        if self.side.horizontal:
            return [
                (x, y),
                (x + outer_len, y),
                (x + inner_delta + inner_len, y + protuberance),
                (x + inner_delta, y + protuberance),
            ]
        else:
            return [
                (x, y),
                (x, y + outer_len),
                (x + protuberance, y + inner_delta + inner_len),
                (x + protuberance, y + inner_delta),
            ]


@total_ordering
class BoxFace:
    side: FaceSide
    width: int
    height: int
    flaps: dict[FlapSide, Flap]

    def __init__(self, side: FaceSide, width: float, height: float, flaps: Collection[Flap] = ()):
        self.side = side
        self.width = int(width)
        self.height = int(height)
        self.flaps = {flap.side: flap for flap in flaps}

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
        :param draw: The PIL ImageDraw object that facilitates drawing shapes.
        :param pos: The top-left corner coordinates for where this box face should be drawn
        """
        x, y = pos
        draw.rectangle([(x, y), (x + self.width, y + self.height)], outline='#000000')
        for flap in self.flaps.values():
            flap.draw(draw, pos, self)


class Box(ABC):
    width: int
    height: int
    depth: int
    flap_size: int
    flap_pct: float

    def __init__(
        self, width: float, height: float, depth: float, flap_size: float, flap_pct: float = INNER_PCT_DEFAULT
    ):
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
    def image_size(self) -> Size2D[int]:
        width = self.width * 2 + self.depth * 2 + self.flap_size + 6  # 6 lines between shapes / on outer edges
        height = self.height + self.depth * 2 + self.flap_size * 2 + 5  # 5 lines between shapes / on outer edges
        return Size2D(ceil(width), ceil(height), SizeUnit.PIXELS)

    def draw(self, size: PaperSize | Size2D | tuple[int, int] | None = None, dpi: int = 300) -> PILImage:
        image = new_image('RGB', self._normalize_size(dpi, size), '#FFFFFF')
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

    def _normalize_size(self, dpi: int, size: PaperSize | Size2D | tuple[int, int] | None = None) -> tuple[int, int]:
        match size:
            case None:
                return self.image_size.size
            case PaperSize():
                return size.size_px(dpi).size
            case Size2D():
                return size.convert(SizeUnit.PIXELS, dpi).size
            case tuple():
                return size
            case _:
                raise TypeError(f'Unexpected size type={size.__class__.__name__}')  # noqa


class ClosedBox(Box):
    def get_faces(self) -> Iterable[BoxFace]:
        return self._get_faces(True)


class OpenBox(Box):
    def get_faces(self) -> Iterable[BoxFace]:
        return self._get_faces(False)


class BoxBottom(Box):
    def get_faces(self) -> Iterable[BoxFace]:
        yield BoxFace(
            FaceSide.BOTTOM, self.width, self.depth, [Flap(side, self.flap_size, self.flap_pct) for side in FlapSide]
        )


class SizeUnit(MissingMixin, Enum):
    INCHES = 'in'
    MM = 'mm'
    PIXELS = 'px'

    def convert(self, value: float, unit: SizeUnit, dpi: int = 300) -> float | int:
        if unit == self:
            return value

        match self:
            case SizeUnit.INCHES:
                match unit:
                    case SizeUnit.MM:
                        return value * 25.4
                    case SizeUnit.PIXELS:
                        return int(value * dpi)
            case SizeUnit.MM:
                match unit:
                    case SizeUnit.INCHES:
                        return value / 25.4
                    case SizeUnit.PIXELS:
                        return int(value / 25.4 * dpi)
            case SizeUnit.PIXELS:
                inches = value / dpi
                match unit:
                    case SizeUnit.INCHES:
                        return inches
                    case SizeUnit.MM:
                        return value / 25.4

        raise ValueError(f'Unexpected {unit=}')


@total_ordering
class Size2D(Generic[N]):
    def __init__(self, width: N, height: N, unit: SizeUnit):
        self.width = width
        self.height = height
        self.unit = unit

    @property
    def size(self) -> tuple[N, N]:
        return self.width, self.height

    def __getitem__(self, item: int) -> N:
        match item:
            case 0:
                return self.width
            case 1:
                return self.height

        raise IndexError(item)

    def __str__(self) -> str:
        unit = self.unit.value
        return f'{self.width} {unit} x {self.height} {unit}'

    def __eq__(self, value: object) -> bool:
        if not isinstance(value, Size2D):
            return False

        other = value.convert(self.unit)
        return self.width == other.width and self.height == other.height

    def __lt__(self, other: Size2D) -> bool:
        other = other.convert(self.unit)
        return self.width < other.width and self.height < other.height

    if TYPE_CHECKING:

        @overload
        def convert(self, unit: Literal[SizeUnit.PIXELS], dpi: int = 300) -> Size2D[int]: ...

        @overload
        def convert(self, unit: SizeUnit, dpi: int = 300) -> Size2D[N]: ...

    def convert(self, unit, dpi = 300):
        if unit == self.unit:
            return self

        width = self.unit.convert(self.width, unit, dpi)
        height = self.unit.convert(self.height, unit, dpi)
        return Size2D(width, height, unit)

    def rotate(self) -> Size2D[N]:
        return Size2D(self.height, self.width, self.unit)


class PaperSize:
    def __init__(self, name: str, width: float, height: float, unit: SizeUnit):
        self.name = name
        self.size = Size2D(width, height, unit)

    @cached_property
    def size_in(self) -> Size2D[float]:
        return self.size.convert(SizeUnit.INCHES)

    @cached_property
    def size_mm(self) -> Size2D[float]:
        return self.size.convert(SizeUnit.MM)

    def size_px(self, dpi: int) -> Size2D[int]:
        return self.size.convert(SizeUnit.PIXELS, dpi)


PAPER_SIZES = {
    ps.name: ps
    for ps in (
        PaperSize('ANY', float('inf'), float('inf'), SizeUnit.PIXELS),
        PaperSize('Letter', 8.5, 11, SizeUnit.INCHES),
        PaperSize('A4', 210, 297, SizeUnit.MM),
    )
}
