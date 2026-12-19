
import argparse
import json
import math
import os
from pathlib import Path

import requests
import numpy as np
import imageio.v2 as imageio
from PIL import Image, ImageDraw, ImageFont


# ==========================================
# BHAVISHYA VLOGS - MEGHALAYA MAP RENDERER
# ==========================================

WIDTH = 1080
HEIGHT = 1920
FPS = 30
DURATION = 4
TOTAL_FRAMES = FPS * DURATION

GEO_API = (
    "https://www.geoboundaries.org/api/current/"
    "gbOpen/IND/ADM1/"
)

DEFAULT_GEOJSON = "data/geo/india_states.geojson"

MIN_LON = 88.0
MAX_LON = 94.5
MIN_LAT = 24.0
MAX_LAT = 28.5

BG = (7, 15, 30)
STATE_FILL = (19, 37, 57)
STATE_LINE = (75, 103, 130)
HIGHLIGHT = (0, 220, 255)
WHITE = (240, 248, 255)


# ==========================================
# FONT
# ==========================================

def get_font(size, bold=False):

    if bold:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf",
        ]
    else:
        candidates = [
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
            "/usr/share/fonts/truetype/liberation2/LiberationSans-Regular.ttf",
        ]

    for font_path in candidates:
        if os.path.exists(font_path):
            return ImageFont.truetype(font_path, size=size)

    return ImageFont.load_default()


# ==========================================
# DOWNLOAD INDIA GEOJSON
# ==========================================

def download_geojson(geojson_path):

    path = Path(geojson_path)
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists():
        try:
            with open(path, "r", encoding="utf-8") as file:
                cached = json.load(file)

            if (
                cached.get("type") == "FeatureCollection"
                and cached.get("features")
            ):
                print("Using cached India state boundaries.")
                return cached

        except Exception:
            print("Cached map data is invalid. Downloading again.")

    headers = {
        "User-Agent": "BhavishyaVlogs-ReelFactory/1.0"
    }

    print("Getting India state boundary metadata...")

    response = requests.get(
        GEO_API,
        headers=headers,
        timeout=60
    )
    response.raise_for_status()

    metadata = response.json()

    geo_url = metadata.get("simplifiedGeometryGeoJSON")

    if not geo_url:
        raise RuntimeError(
            "GeoBoundaries did not provide a GeoJSON download URL."
        )

    print("Downloading simplified state boundaries...")

    geo_response = requests.get(
        geo_url,
        headers=headers,
        timeout=120
    )
    geo_response.raise_for_status()

    geojson = geo_response.json()

    if (
        geojson.get("type") != "FeatureCollection"
        or not geojson.get("features")
    ):
        raise RuntimeError(
            "Downloaded India state GeoJSON is invalid."
        )

    with open(path, "w", encoding="utf-8") as file:
        json.dump(geojson, file)

    print("India state boundaries saved.")
    return geojson


# ==========================================
# FIND MEGHALAYA
# ==========================================

def find_meghalaya(features):

    for feature in features:

        properties = feature.get("properties", {})

        possible_names = [
            properties.get("shapeName", ""),
            properties.get("name", ""),
            properties.get("NAME_1", ""),
            properties.get("shapeISO", ""),
        ]

        combined = " ".join(
            str(name) for name in possible_names
        ).lower()

        if "meghalaya" in combined:
            return feature

    raise RuntimeError(
        "Meghalaya was not found in India state GeoJSON."
    )


# ==========================================
# COORDINATE PROJECTION
# ==========================================

def project(lon, lat, zoom=1.0):

    usable_width = WIDTH * 0.88
    usable_height = HEIGHT * 0.62

    x = (lon - MIN_LON) / (MAX_LON - MIN_LON)
    y = (MAX_LAT - lat) / (MAX_LAT - MIN_LAT)

    px = WIDTH / 2 + (x - 0.5) * usable_width * zoom
    py = HEIGHT * 0.49 + (y - 0.5) * usable_height * zoom

    return int(px), int(py)


# ==========================================
# DRAW GEOJSON GEOMETRY
# ==========================================

def draw_ring(draw, ring, fill, outline, zoom):

    points = []

    for coordinate in ring:

        if len(coordinate) < 2:
            continue

        lon = coordinate[0]
        lat = coordinate[1]

        points.append(
            project(lon, lat, zoom)
        )

    if len(points) >= 3:

        draw.polygon(
            points,
            fill=fill,
            outline=outline
        )


def draw_geometry(draw, geometry, fill, outline, zoom):

    if not geometry:
        return

    geometry_type = geometry.get("type")
    coordinates = geometry.get("coordinates", [])

    if geometry_type == "Polygon":

        for ring in coordinates:
            draw_ring(
                draw,
                ring,
                fill,
                outline,
                zoom
            )

    elif geometry_type == "MultiPolygon":

        for polygon in coordinates:

            for ring in polygon:
                draw_ring(
                    draw,
                    ring,
                    fill,
                    outline,
                    zoom
                )


# ==========================================
# BACKGROUND
# ==========================================

def make_background():

    image = Image.new(
        "RGB",
        (WIDTH, HEIGHT),
        BG
    )

    draw = ImageDraw.Draw(image)

    for x in range(0, WIDTH, 90):

        draw.line(
            (x, 0, x, HEIGHT),
            fill=(12, 27, 45),
            width=1
        )

    for y in range(0, HEIGHT, 90):

        draw.line(
            (0, y, WIDTH, y),
            fill=(12, 27, 45),
            width=1
        )

    return image


# ==========================================
# TEXT
# ==========================================

def draw_text(
    draw,
    position,
    text,
    size,
    fill,
    bold=False
):

    font = get_font(size, bold)

    draw.text(
        position,
        text,
        font=font,
        fill=fill,
        stroke_width=1,
        stroke_fill=(0, 0, 0)
    )


# ==========================================
# RENDER ONE FRAME
# ==========================================

def render_frame(features, meghalaya, frame_number):

    progress = frame_number / max(
        1,
        TOTAL_FRAMES - 1
    )

    smooth = progress * progress * (
        3 - 2 * progress
    )

    zoom = 1.0 + 0.10 * smooth

    image = make_background()
    draw = ImageDraw.Draw(image)

    # Draw surrounding states
    for feature in features:

        properties = feature.get("properties", {})

        state_name = str(
            properties.get("shapeName")
            or properties.get("name")
            or ""
        ).lower()

        if "meghalaya" in state_name:
            continue

        draw_geometry(
            draw,
            feature.get("geometry"),
            STATE_FILL,
            STATE_LINE,
            zoom
        )

    # Highlight Meghalaya
    draw_geometry(
        draw,
        meghalaya.get("geometry"),
        (0, 83, 112),
        HIGHLIGHT,
        zoom
    )

    # Meghalaya location pin
    pin_x, pin_y = project(
        91.37,
        25.47,
        zoom
    )

    pulse = 12 + int(
        7 * abs(
            math.sin(progress * math.pi * 5)
        )
    )

    draw.ellipse(
        (
            pin_x - pulse,
            pin_y - pulse,
            pin_x + pulse,
            pin_y + pulse
        ),
        outline=HIGHLIGHT,
        width=4
    )

    draw.ellipse(
        (
            pin_x - 9,
            pin_y - 9,
            pin_x + 9,
            pin_y + 9
        ),
        fill=WHITE
    )

    draw_text(
        draw,
        (pin_x + 25, pin_y - 45),
        "MEGHALAYA",
        38,
        WHITE,
        bold=True
    )

    # Top heading
    draw_text(
        draw,
        (65, 110),
        "INDIA  |  NORTHEAST",
        32,
        HIGHLIGHT,
        bold=True
    )

    draw_text(
        draw,
        (65, 175),
        "MEGHALAYA",
        76,
        WHITE,
        bold=True
    )

    draw_text(
        draw,
        (65, 275),
        "A CLOSER LOOK AT THE STATE",
        27,
        (170, 195, 215)
    )

    # Location information card
    draw.rounded_rectangle(
        (55, 1510, 1025, 1695),
        radius=28,
        fill=(13, 30, 48),
        outline=(0, 130, 160),
        width=3
    )

    draw_text(
        draw,
        (90, 1550),
        "LOCATION",
        25,
        HIGHLIGHT,
        bold=True
    )

    draw_text(
        draw,
        (90, 1600),
        "25.47 N  |  91.37 E",
        43,
        WHITE,
        bold=True
    )

    # Branding
    draw_text(
        draw,
        (65, 1800),
        "BHAVISHYA VLOGS",
        28,
        (170, 195, 215),
        bold=True
    )

    draw_text(
        draw,
        (790, 1800),
        "MAP VISUAL",
        22,
        HIGHLIGHT,
        bold=True
    )

    # IMPORTANT:
    # Return a NumPy uint8 RGB array for imageio.
    return np.asarray(
        image.convert("RGB"),
        dtype=np.uint8
    )


# ==========================================
# MAIN VIDEO RENDERER
# ==========================================

def render(output_path, geojson_path=DEFAULT_GEOJSON):

    print("Starting Meghalaya map renderer...")

    geojson = download_geojson(geojson_path)

    features = geojson["features"]

    meghalaya = find_meghalaya(features)

    output = Path(output_path)
    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    print("Preparing video writer...")

    writer = imageio.get_writer(
        str(output),
        fps=FPS,
        codec="libx264",
        quality=8,
        macro_block_size=1
    )

    try:

        for frame_number in range(TOTAL_FRAMES):

            frame = render_frame(
                features,
                meghalaya,
                frame_number
            )

            # frame is already a NumPy uint8 RGB array
            writer.append_data(frame)

            if frame_number % 15 == 0:

                print(
                    f"Rendered {frame_number}/{TOTAL_FRAMES} frames"
                )

    finally:
        writer.close()

    if not output.exists():
        raise RuntimeError(
            "Output video was not created."
        )

    if output.stat().st_size < 10000:
        raise RuntimeError(
            "Output video is unexpectedly small."
        )

    print("--------------------------------")
    print("SUCCESS: MAP VIDEO GENERATED")
    print(f"Video: {output}")
    print(f"Size: {output.stat().st_size} bytes")
    print(f"Resolution: {WIDTH}x{HEIGHT}")
    print(f"FPS: {FPS}")
    print(f"Duration: {DURATION} seconds")
    print("--------------------------------")


# ==========================================
# ENTRY POINT
# ==========================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser(
        description="Bhavishya Vlogs Meghalaya Map Renderer"
    )

    parser.add_argument(
        "--output",
        default="output/meghalaya_map.mp4"
    )

    parser.add_argument(
        "--geojson",
        default=DEFAULT_GEOJSON
    )

    args = parser.parse_args()

    render(
        args.output,
        args.geojson
    )
