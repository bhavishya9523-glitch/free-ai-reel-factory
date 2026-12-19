
import argparse
import json
import math
import time
from pathlib import Path

import imageio.v2 as imageio
import requests
from PIL import Image, ImageDraw, ImageFont

WIDTH = 1080
HEIGHT = 1920
FPS = 30
DURATION = 4

GEO_API = "https://www.geoboundaries.org/api/current/gbOpen/IND/ADM1/"

# Geographic window around Northeast India.
LON_MIN, LON_MAX = 88.0, 98.5
LAT_MIN, LAT_MAX = 21.0, 29.5

BG = (8, 16, 30)
STATE = (31, 49, 68)
BORDER = (91, 117, 139)
HIGHLIGHT = (0, 190, 255)
WHITE = (240, 247, 255)


def font(size, bold=False):
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf"
        if bold else
        "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"
    ]
    for path in candidates:
        if Path(path).exists():
            return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def get_geojson(destination):
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)

    if destination.exists() and destination.stat().st_size > 100_000:
        try:
            json.loads(destination.read_text(encoding="utf-8"))
            return destination
        except Exception:
            destination.unlink()

    print("Getting India state boundary metadata...")
    response = requests.get(GEO_API, timeout=60)
    response.raise_for_status()
    metadata = response.json()

    if isinstance(metadata, list):
        metadata = metadata[0]

    download_url = metadata.get("simplifiedGeometryGeoJSON")
    if not download_url:
        raise RuntimeError("GeoBoundaries did not provide a GeoJSON URL")

    print("Downloading simplified state boundaries...")
    data_response = requests.get(download_url, timeout=120)
    data_response.raise_for_status()

    data = data_response.json()
    if data.get("type") != "FeatureCollection":
        raise RuntimeError("Downloaded boundary data is not a FeatureCollection")

    destination.write_text(
        json.dumps(data),
        encoding="utf-8"
    )
    return destination


def feature_name(feature):
    props = feature.get("properties", {})
    for key in ("shapeName", "shapeName_en", "name", "NAME_1"):
        if props.get(key):
            return str(props[key])
    return "Unknown"


def project(lon, lat, zoom=1.0):
    # Map is placed in the middle of the vertical canvas.
    map_left, map_top = 90, 430
    map_width, map_height = 900, 900

    x = (lon - LON_MIN) / (LON_MAX - LON_MIN) * map_width
    y = (LAT_MAX - lat) / (LAT_MAX - LAT_MIN) * map_height

    cx = map_left + map_width * 0.5
    cy = map_top + map_height * 0.5

    x = cx + (map_left + x - cx) * zoom
    y = cy + (map_top + y - cy) * zoom

    return int(x), int(y)


def polygon_rings(geometry):
    if not geometry:
        return []

    kind = geometry.get("type")
    coords = geometry.get("coordinates", [])

    if kind == "Polygon":
        return coords
    if kind == "MultiPolygon":
        return [ring for polygon in coords for ring in polygon]
    return []


def ring_points(ring, zoom=1.0):
    points = []
    for coordinate in ring:
        lon, lat = coordinate[0], coordinate[1]
        if LON_MIN - 1 <= lon <= LON_MAX + 1 and LAT_MIN - 1 <= lat <= LAT_MAX + 1:
            points.append(project(lon, lat, zoom))
    return points


def draw_map(draw, features, zoom, pulse):
    # Subtle coordinate grid.
    for lon in range(88, 100, 2):
        x1, y1 = project(lon, LAT_MIN, zoom)
        x2, y2 = project(lon, LAT_MAX, zoom)
        draw.line((x1, y1, x2, y2), fill=(23, 39, 56), width=2)

    for lat in range(22, 30, 2):
        x1, y1 = project(LON_MIN, lat, zoom)
        x2, y2 = project(LON_MAX, lat, zoom)
        draw.line((x1, y1, x2, y2), fill=(23, 39, 56), width=2)

    for feature in features:
        name = feature_name(feature)
        is_meghalaya = "meghalaya" in name.lower()

        fill = HIGHLIGHT if is_meghalaya else STATE

        for ring in polygon_rings(feature.get("geometry")):
            points = ring_points(ring, zoom)
            if len(points) >= 3:
                draw.polygon(points, fill=fill)
                draw.line(points + [points[0]], fill=BORDER, width=3)

    # Meghalaya location pin.
    pin_x, pin_y = project(91.366, 25.467, zoom)

    radius = int(12 + 10 * pulse)
    draw.ellipse(
        (pin_x - radius, pin_y - radius, pin_x + radius, pin_y + radius),
        outline=WHITE,
        width=4
    )
    draw.ellipse(
        (pin_x - 7, pin_y - 7, pin_x + 7, pin_y + 7),
        fill=WHITE
    )

    draw.line(
        (pin_x + 18, pin_y - 15, pin_x + 110, pin_y - 90),
        fill=HIGHLIGHT,
        width=4
    )

    draw.text(
        (pin_x + 115, pin_y - 120),
        "MEGHALAYA",
        font=font(31, True),
        fill=WHITE,
        stroke_width=3,
        stroke_fill=BG
    )


def render(output, geojson_path):
    path = get_geojson(geojson_path)
    data = json.loads(path.read_text(encoding="utf-8"))

    features = data.get("features", [])
    if not features:
        raise RuntimeError("No state features found in GeoJSON")

    names = [feature_name(f) for f in features]
    if not any("meghalaya" in n.lower() for n in names):
        raise RuntimeError("Meghalaya was not found in the downloaded boundaries")

    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)

    title_font = font(54, True)
    sub_font = font(29)

    frame_count = FPS * DURATION

    with imageio.get_writer(
        str(output),
        fps=FPS,
        codec="libx264",
        quality=8,
        macro_block_size=1
    ) as writer:

        for frame_number in range(frame_count):
            t = frame_number / FPS
            progress = frame_number / max(1, frame_count - 1)

            # Smooth camera zoom from 1.00x to 1.08x.
            eased = progress * progress * (3 - 2 * progress)
            zoom = 1.0 + 0.08 * eased

            pulse = (math.sin(t * math.pi * 2) + 1) / 2

            image = Image.new("RGB", (WIDTH, HEIGHT), BG)
            draw = ImageDraw.Draw(image)

            # Heading and documentary-style labels.
            draw.text(
                (72, 130),
                "NORTHEAST INDIA",
                font=title_font,
                fill=WHITE
            )
            draw.text(
                (76, 215),
                "STATE LOCATION • INDIA",
                font=sub_font,
                fill=(137, 169, 193)
            )

            draw.line(
                (75, 300, 1005, 300),
                fill=(40, 69, 91),
                width=3
            )

            draw_map(draw, features, zoom, pulse)

            # Coordinate label.
            draw.rounded_rectangle(
                (70, 1510, 500, 1600),
                radius=18,
                fill=(17, 34, 51),
                outline=(42, 75, 100),
                width=2
            )
            draw.text(
                (96, 1535),
                "25.47°N  |  91.37°E",
                font=font(27, True),
                fill=WHITE
            )

            draw.text(
                (74, 1770),
                "BHAVISHYA VLOGS",
                font=font(25, True),
                fill=(150, 180, 200)
            )

            writer.append_data(np.asarray(image.convert("RGB"), dtype=np.uint8))

            if frame_number % FPS == 0:
                print(f"Rendering map: {int(progress * 100)}%")

    print(f"Map video created: {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="output/meghalaya_map.mp4")
    parser.add_argument(
        "--geojson",
        default="data/geo/india_states.geojson"
    )
    args = parser.parse_args()

    render(args.output, args.geojson)
