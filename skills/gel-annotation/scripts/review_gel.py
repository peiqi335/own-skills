"""Native-pixel scan panels and candidate well and band measurements."""
from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw
from gel_fonts import ruler_font


def split_boxes(box, max_width=1000, max_height=360, overlap=64):
    if not 0 <= overlap < min(max_width, max_height):
        raise ValueError("overlap must be smaller than panel dimensions")
    x0, y0, x1, y1 = map(int, box)
    if x1 <= x0 or y1 <= y0:
        raise ValueError("empty review region")

    def starts(lo, hi, limit):
        points = [lo]
        while points[-1] + limit < hi:
            points.append(points[-1] + limit - overlap)
        return points

    return [(x, y, min(x + max_width, x1), min(y + max_height, y1))
            for y in starts(y0, y1, max_height)
            for x in starts(x0, x1, max_width)]


def clipped(box, size):
    w, h = size
    x0, y0, x1, y1 = box
    result = (max(0, math.floor(x0)), max(0, math.floor(y0)),
              min(w, math.ceil(x1)), min(h, math.ceil(y1)))
    if result[2] <= result[0] or result[3] <= result[1]:
        raise SystemExit(f"empty review region: {box}")
    return result


def write_panels(original, overlay, dest, stem, box, lane_x=None, second_label="OVERLAY"):
    """Pair untouched and overlaid crops; coordinates are in original image space."""
    if original.size != overlay.size:
        raise SystemExit("review images must share canvas dimensions")
    dest = Path(dest).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    boxes = split_boxes(clipped(box, overlay.size))
    fnt = ruler_font(14)
    panels = []
    for n, crop_box in enumerate(boxes, 1):
        x0, y0, x1, y1 = crop_box
        cw, ch = x1 - x0, y1 - y0
        left, top, gap = 66, 68, 68
        raw_offset, overlay_offset = (left, top), (left, top + ch + gap)
        sheet = Image.new("RGB", (max(400, cw + left + 12), ch * 2 + top + gap + 12), (24, 24, 24))
        draw = ImageDraw.Draw(sheet)

        def tick_label(text, center, y, color):
            x0, _, x1, _ = fnt.getbbox(text)
            left_edge = max(2, min(center - (x0 + x1) // 2, sheet.width - 2 - x1))
            draw.text((left_edge, y), text, font=fnt, fill=color)

        for label, source, offset in [("RAW", original, raw_offset), (second_label, overlay, overlay_offset)]:
            ox, oy = offset
            sheet.paste(source.crop(crop_box), offset)
            draw.text((8, oy - 64), f"{label} | x={x0} y={y0} | 1:1", font=fnt, fill="white")
            for x in range(math.ceil(x0 / 50) * 50, x1, 50):
                sx = ox + x - x0
                draw.line((sx, oy - 6, sx, oy - 1), fill="yellow")
                tick_label(str(x), sx, oy - 24, "yellow")
            for y in range(math.ceil(y0 / 50) * 50, y1, 50):
                sy = oy + y - y0
                draw.text((2, sy - 7), str(y), font=fnt, fill="yellow")
                draw.line((ox - 6, sy, ox - 1, sy), fill="yellow")
            for idx, x in enumerate(lane_x or [], 1):
                if x0 <= x < x1:
                    tick_label(f"W{idx}", ox + x - x0, oy - 44, "cyan")
        path = dest / f"{stem}_p{n}.png"
        with path.open("xb") as handle:
            sheet.save(handle, format="PNG")
        panels.append({"path": str(path), "source_box": [x0, y0, x1, y1],
                       "canvas_box": list(crop_box), "scale": 1,
                       "raw_offset": list(raw_offset), "overlay_offset": list(overlay_offset)})
    return panels


def well_signal(gray, box, y_limits):
    """Columnwise change within the well row relative to nearby gel background.

    Averages alone can erase a well with both bright and dark rims. Use the
    upper quantile of the absolute change across the row, discounting the
    local background noise. A gap between two adjacent wells then has little
    signal even though its horizontal profile has two opposing edges.
    """
    from statistics import median
    left, top, right, bottom = box
    if right <= left or bottom <= top:
        return []
    height = bottom - top
    ref_top, ref_bottom = max(y_limits[0], top-height), min(y_limits[1], bottom+height)
    upper, lower = top-ref_top, ref_bottom-bottom
    if max(upper, lower) < 3:
        return []
    data = gray.crop((left, ref_top, right, ref_bottom)).tobytes()
    width = right - left
    signal = []
    for x in range(width):
        col = data[x::width]
        refs = [strip for strip in (col[:upper], col[upper+height:]) if len(strip) >= 3]
        levels = [median(strip) for strip in refs]
        noise = min(median(abs(v-base) for v in strip) for strip, base in zip(refs, levels))
        lo, hi = min(levels), max(levels)
        changes = sorted(max(lo-v, v-hi, 0.) for v in col[upper:upper+height])
        # Several pixels must support the change; suppress isolated JPEG noise.
        signal.append(max(0., changes[round(.87*(height-1))] - 1.5*noise))
    return [sum(signal[max(0, i-2):i+3]) / len(signal[max(0, i-2):i+3])
            for i in range(width)]


def well_boundaries(signal, pitch):
    """Bound each locally distinguishable well on both sides inside the ROI."""
    from statistics import median
    def spans(cutoff):
        runs = []
        for i, level in enumerate(signal):
            if level >= cutoff:
                # Bridge small troughs within a rim, never a missing well.
                if runs and i - runs[-1][1] <= max(2, round(.09 * pitch)):
                    runs[-1][1] = i
                else:
                    runs.append([i, i])
        return [(a, b) for a, b in runs
                if a >= 3 and b <= len(signal) - 4
                and max(12., .16 * pitch) <= b - a + 1 <= .92 * pitch
                and median(signal[a:b+1]) >= 7 and max(signal[a:b+1]) >= 10]

    # Extend a supported (6-level) core to its softer outer wall. If this
    # moves the midpoint by more than 4px, or merges two
    # candidate cores, the measured center depends on an arbitrary cutoff.
    cores = spans(6)
    stable = []
    for a, b in spans(4):
        inside = [(l, r) for l, r in cores if a <= l and r <= b]
        if len(inside) == 1 and abs(sum(inside[0]) - (a + b)) <= 8:
            stable.append((a, b))
    return stable


def marker_band_peaks(gray, marker_x, width, y0, y1):
    """Return peaks supported by darker background both above and below the band."""
    from statistics import median

    w, h = gray.size
    if not (width > 0 and 0 <= marker_x < w and 0 <= y0 < y1 <= h):
        raise ValueError("Marker sampling window outside image or empty")
    left, right = max(0, marker_x - width // 2), min(w, marker_x + width // 2 + 1)
    pix = gray.load()
    profile = [sum(pix[x, y] for x in range(left, right)) / (right - left) for y in range(y0, y1)]
    if len(profile) < 7:
        return []
    smooth = [profile[0]] + [(a + 2 * b + c) / 4 for a, b, c in zip(profile, profile[1:], profile[2:])] + [profile[-1]]
    noise = median(abs(a - b) for a, b in zip(profile, profile[1:]))
    min_prominence = max(5.0, 3 * noise)

    def background(values, height):
        # Stop at another taller peak. Three adjacent samples prevent a single
        # dark pixel from supplying the background for an entire band.
        samples = []
        for value in values:
            if value > height:
                break
            samples.append(value)
        if len(samples) >= 3:
            return min((a + b + c) / 3 for a, b, c in zip(samples, samples[1:], samples[2:]))
        return None

    peaks = []
    i = 1
    while i < len(smooth) - 1:
        start = i
        height = smooth[start]
        while i + 1 < len(smooth) and smooth[i + 1] == height:
            i += 1
        end = i
        i += 1
        if end == len(smooth) - 1 or height <= smooth[start - 1] or height <= smooth[end + 1]:
            continue
        above = background(reversed(smooth[max(0, start - 20):start]), height)
        below = background(smooth[end + 1:end + 21], height)
        if above is None or below is None:
            continue
        prominence = height - max(above, below)
        if prominence < min_prominence:
            continue
        peaks.append({"y": y0 + (start + end) // 2, "brightness": height, "prominence": prominence})
    return peaks
