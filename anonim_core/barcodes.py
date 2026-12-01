"""Local visual-code geometry only; decoded contents never enter application records."""
import importlib
import math

from PIL import Image


MAX_PIXELS = 25_000_000
MAX_CODES = 128  # Below the decoder's 255-result ceiling and the 750-region page cap.
PADDING = 4
BAR_RASTER_TOLERANCE = 2


def _decoder():
    try:
        return importlib.import_module("zxingcpp")
    except (ImportError, OSError):
        raise ValueError("Missing required local barcode resource: zxing-cpp") from None


def _position(result, size, linear):
    position = result.position
    points = [(getattr(position, name).x, getattr(position, name).y)
              for name in ("top_left", "top_right", "bottom_right", "bottom_left")]
    if any(type(value) not in (int, float) or not math.isfinite(value)
           or not 0 <= value <= size[index]
           for point in points for index, value in enumerate(point)):
        raise ValueError("Invalid local barcode geometry")
    x0, y0 = (min(point[index] for point in points) for index in (0, 1))
    x1, y1 = (max(point[index] for point in points) for index in (0, 1))
    area = abs(sum(points[index][0] * points[(index + 1) % 4][1]
                   - points[(index + 1) % 4][0] * points[index][1] for index in range(4)))
    if (linear and x0 == x1 and y0 == y1) or (not linear and (x0 >= x1 or y0 >= y1 or area <= 0)):
        raise ValueError("Invalid local barcode geometry")
    return points, [math.floor(x0), math.floor(y0), min(size[0], math.ceil(x1) + 1),
                    min(size[1], math.ceil(y1) + 1)]


def _connected_bars(image, box, horizontal, ink):
    """Follow seeded bar components, including skewed tips outside scan rows.

    Traverse across each bar in its own orientation. A connected form rule must
    not turn that narrow run into an unrelated graph: bound both run width and
    sideways movement to two pixels of raster tolerance. Consumed runs cannot
    duplicate candidates from another result.
    """
    width, height = image.size
    x0, y0, x1, y1 = box
    row = (y0 + y1) // 2 if horizontal else (x0 + x1) // 2
    start, end = (x0, x1) if horizontal else (y0, y1)
    across, along = (width, height) if horizontal else (height, width)

    def offset(column, line):
        return line * width + column if horizontal else column * width + line

    bounds = None
    for column in range(start, end):
        if ink[offset(column, row)] != 1:
            continue
        seed_left, seed_right = column, column + 1
        while seed_left and ink[offset(seed_left - 1, row)] == 1:
            seed_left -= 1
        while seed_right < across and ink[offset(seed_right, row)] == 1:
            seed_right += 1
        min_run = max(1, seed_right - seed_left - BAR_RASTER_TOLERANCE)
        max_run = seed_right - seed_left + BAR_RASTER_TOLERANCE
        pending = [(column, row, seed_left, seed_right)]
        while pending:
            x, y, previous_left, previous_right = pending.pop()
            if ink[offset(x, y)] != 1:
                continue
            left, right = x, x + 1
            while left and ink[offset(left - 1, y)] == 1:
                left -= 1
            while right < across and ink[offset(right, y)] == 1:
                right += 1
            if (not min_run <= right - left <= max_run
                    or abs(left + right - previous_left - previous_right) > 2 * BAR_RASTER_TOLERANCE):
                continue
            if horizontal:
                ink[offset(left, y):offset(right, y)] = b"\x02" * (right - left)
            else:
                for component in range(left, right):
                    ink[offset(component, y)] = 2
            if bounds is None:
                bounds = [left, y, right, y + 1]
            else:
                bounds = [min(bounds[0], left), min(bounds[1], y),
                          max(bounds[2], right), max(bounds[3], y + 1)]
            for neighbour in (y - 1, y + 1):
                if not 0 <= neighbour < along:
                    continue
                cursor, limit = max(0, left - 1), min(across, right + 1)
                while cursor < limit:
                    if ink[offset(cursor, neighbour)] == 1:
                        pending.append((cursor, neighbour, left, right))
                        while cursor < limit and ink[offset(cursor, neighbour)] == 1:
                            cursor += 1
                    else:
                        cursor += 1
    if bounds is not None and not horizontal:
        bounds = [bounds[1], bounds[0], bounds[3], bounds[2]]
    if bounds is not None and (bounds[2] - bounds[0]) * (bounds[3] - bounds[1]) > .9 * width * height:
        raise ValueError("Ambiguous local barcode geometry; review the original")
    return bounds


def _linear_boxes(image, points, box, ink):
    """Recover complete continuous symbols from sampled scan rows.

    ZXing's 1D bounds contain sampled rows, whose spacing grows with page height.
    Compare both bars and spaces. ZXing may also merge separate symbols containing
    the same payload: split their disjoint bar bands without inspecting that payload.
    A transposed access pattern handles vertical symbols without copying the raster.
    """
    horizontal = abs(points[1][0] - points[0][0]) >= abs(points[1][1] - points[0][1])
    start, end = (box[0], box[2]) if horizontal else (box[1], box[3])
    low, high = (box[1], box[3]) if horizontal else (box[0], box[2])
    limit = image.height if horizontal else image.width
    pixels = image.load()

    def dark(column, row):
        return (pixels[column, row] if horizontal else pixels[row, column]) < 160

    columns = list(range(start, end, max(1, (end - start) // 128)))
    for reference in (min(high - 1, low + 2), (low + high) // 2, low, high - 1):
        bars = [column for column in columns if dark(column, reference)]
        spaces = [column for column in columns if not dark(column, reference)]
        if len(bars) >= 3 and len(spaces) >= 3:
            break
    else:
        raise ValueError("Cannot establish complete local barcode geometry; review the original")

    def matches(row):
        return (sum(dark(column, row) for column in bars) >= .7 * len(bars)
                and sum(not dark(column, row) for column in spaces) >= .7 * len(spaces))

    for direction in (-1, 1):
        edge = low if direction < 0 else high - 1
        row, last, gap = edge + direction, edge, 0
        while 0 <= row < limit:
            if matches(row):
                last, gap = row, 0
            else:
                gap += 1
                if gap > 2:
                    break
            row += direction
        if direction < 0:
            low = min(low, last)
        else:
            high = max(high, last + 1)
    bands, first, last = [], None, None
    for row in range(low, high):
        if matches(row):
            if first is None:
                first = row
            last = row
        elif first is not None and row - last > 2:
            bands.append((first, last + 1))
            first = None
    if first is not None:
        bands.append((first, last + 1))
    if not bands or len(bands) >= MAX_CODES:
        raise ValueError("Too many or invalid local barcode bands; review the original")
    boxes = ([[box[0], first, box[2], last] for first, last in bands] if horizontal else
             [[first, box[1], last, box[3]] for first, last in bands])
    return [bounds for band in boxes
            if (bounds := _connected_bars(image, band, horizontal, ink)) is not None]


def detect_visual_codes(image):
    """Return padded normalised rectangles from the displayed raster, never text.

    Required compiled resources fail explicitly. The enclosing extraction worker
    supplies the existing process time/memory/cancellation limits. Empty results
    mean no supported symbol was located, never exhaustive anonymity.
    """
    if not isinstance(image, Image.Image) or image.width <= 0 or image.height <= 0:
        raise ValueError("Invalid local barcode raster")
    if image.width * image.height > MAX_PIXELS:
        raise ValueError("Barcode raster exceeds rendered pixel limit")
    decoder = _decoder()
    output = []
    try:
        with image.convert("L") as grey:
            ink = None
            for linear, formats in ((True, decoder.BarcodeFormat.AllLinear),
                                    (False, decoder.BarcodeFormat.AllMatrix)):
                try:
                    # Error hints may have unlocated or meaningless extents.
                    # Damaged/unsupported symbols remain part of manual review.
                    results = decoder.read_barcodes(grey, formats=formats, return_errors=False)
                except Exception:
                    # Third-party errors may interpolate decoded contents.
                    raise RuntimeError("Local decoder failed") from None
                if len(results) + len(output) >= MAX_CODES:
                    raise ValueError("Too many local visual codes; split the document for review")
                for result in results:
                    points, box = _position(result, grey.size, linear)
                    if linear and ink is None:
                        with grey.point(lambda value: int(value < 160)) as binary:
                            ink = bytearray(binary.tobytes())
                    boxes = _linear_boxes(grey, points, box, ink) if linear else [box]
                    if len(boxes) + len(output) >= MAX_CODES:
                        raise ValueError("Too many local visual codes; split the document for review")
                    # Linear recovery already permits this much edge uncertainty;
                    # it and the final margin share the fixed padding budget.
                    padding = PADDING - BAR_RASTER_TOLERANCE if linear else PADDING
                    for box in boxes:
                        rect = [max(0, box[0] - padding) / grey.width,
                                max(0, box[1] - padding) / grey.height,
                                min(grey.width, box[2] + padding) / grey.width,
                                min(grey.height, box[3] + padding) / grey.height]
                        # Division must not round a covering pixel edge inward.
                        rect = [math.nextafter(value, 0.0 if index < 2 else 1.0)
                                for index, value in enumerate(rect)]
                        output.append({"rect": rect, "kind": "barcode" if linear else "matrix"})
    except ValueError:
        raise
    except Exception:
        # Decoder exceptions may contain source content: never propagate their text.
        raise ValueError("Local barcode detection failed; required resources or raster unavailable") from None
    return sorted(output, key=lambda code: (code["rect"][1], code["rect"][0]))
