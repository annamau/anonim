"""Pin the visible icon defect: no holes or dark band inside the green tile."""
from pathlib import Path

from PIL import Image, ImageStat


ICON = Path(__file__).resolve().parents[2] / 'prototipo/static/brand/anonim-icon.png'


def test_icon_top_band_is_opaque_and_uniform():
    with Image.open(ICON) as source:
        image = source.convert('RGBA')
        width, height = image.size
        band = image.crop((int(.25 * width), int(.12 * height),
                           int(.75 * width), int(.24 * height)))
        extrema = ImageStat.Stat(band).extrema
        assert extrema[3][0] >= 250, 'The tile contains transparent holes above the A'
        assert all(high - low <= 20 for low, high in extrema[:3]), 'Dark shading crosses the top of the tile'


def test_icon_mark_contrasts_with_tile():
    def luminance(rgb):
        values = [value / 255 for value in rgb]
        values = [value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4 for value in values]
        return sum(value * weight for value, weight in zip(values, [.2126, .7152, .0722]))

    with Image.open(ICON) as source:
        image = source.convert('RGB')
        width, height = image.size
        tile = image.getpixel((width // 2, int(.15 * height)))
        # A median across the darkest tenth avoids relying on one antialiased pixel.
        samples = sorted(luminance(image.getpixel((x, y)))
                         for y in range(int(.32 * height), int(.78 * height), 4)
                         for x in range(int(.2 * width), int(.8 * width), 4))
        ink = samples[len(samples) // 20]
        assert (luminance(tile) + .05) / (ink + .05) >= 8, 'The A must remain distinct at small sizes'


def test_icon_outer_corners_are_transparent_without_a_cream_frame():
    with Image.open(ICON) as source:
        image = source.convert('RGBA')
        width, height = image.size
        for x, y in [(0, 0), (width - 1, 0), (0, height - 1), (width - 1, height - 1),
                     (width // 2, 0), (0, height // 2)]:
            assert image.getpixel((x, y))[3] == 0, 'Opaque outer canvas creates a white Dock frame'


def test_app_icon_and_unboxed_mark_use_the_identical_outline():
    import xml.etree.ElementTree as ET
    namespace = {'svg': 'http://www.w3.org/2000/svg'}
    mark = ET.parse(ICON.with_name('anonim-mark.svg')).getroot()
    icon = ET.parse(ICON.with_name('anonim-icon.svg')).getroot()
    mark_paths = mark.findall('svg:path', namespace)
    icon_paths = icon.findall('svg:path', namespace)
    assert len(mark_paths) == len(icon_paths) == 1
    assert mark_paths[0].attrib == icon_paths[0].attrib, 'Use the drop-zone master A in every placement'
    assert not mark.findall('svg:rect', namespace), 'The header mark must not contain the app-icon tile'
