
import argparse
import json
import math
import os
from pathlib import Path
from io import BytesIO

import requests
import numpy as np
import imageio.v2 as imageio
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter


# ==================================================
# BHAVISHYA VLOGS - CINEMATIC SATELLITE MAP ENGINE
# ==================================================

WIDTH = 1080
HEIGHT = 1920
FPS = 30
DURATION = 8
TOTAL_FRAMES = FPS * DURATION

GEO_API = (
    "https://www.geoboundaries.org/api/current/"
    "gbOpen/IND/ADM1/"
)

GEOJSON_PATH = Path("data/geo/india_states.geojson")
TILE_CACHE = Path("data/geo/nasa_tiles")

# Meghalaya and Northeast India
MIN_LON = 87.0
MAX_LON = 95.5
MIN_LAT = 22.5
MAX_LAT = 29.5

CENTER_LON = 91.37
CENTER_LAT = 25.47

# NASA GIBS Blue Marble
ZOOM_LEVEL = 8
TILE_SIZE = 256

TILE_URL = (
    "https://gibs.earthdata.nasa.gov/wmts/epsg3857/"
    "best/BlueMarble_NextGeneration/default/"
    "GoogleMapsCompatible_Level8/{z}/{y}/{x}.jpeg"
)

BG = (5, 12, 25)
CYAN = (0, 225, 255)
WHITE = (245, 250, 255)


# ==================================================
# FONTS
# ==================================================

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

    for path in candidates:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)

    return ImageFont.load_default()


# ==================================================
# DOWNLOAD GEOJSON
# ==================================================

def download_geojson():

    GEOJSON_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    if GEOJSON_PATH.exists():

        try:
            with open(GEOJSON_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)

            if data.get("features"):
                print("Using cached India boundaries.")
                return data

        except Exception:
            print("Invalid cached GeoJSON. Downloading again.")

    print("Getting India state boundary metadata...")

    headers = {
        "User-Agent": "BhavishyaVlogs/1.0"
    }

    response = requests.get(
        GEO_API,
        headers=headers,
        timeout=60
    )

    response.raise_for_status()

    metadata = response.json()

    url = metadata.get("simplifiedGeometryGeoJSON")

    if not url:
        raise RuntimeError(
            "GeoBoundaries download URL was not found."
        )

    print("Downloading India state boundaries...")

    response = requests.get(
        url,
        headers=headers,
        timeout=120
    )

    response.raise_for_status()

    data = response.json()

    if not data.get("features"):
        raise RuntimeError("Invalid India GeoJSON.")

    with open(GEOJSON_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f)

    print("GeoJSON downloaded successfully.")

    return data


# ==================================================
# WEB MERCATOR COORDINATES
# ==================================================

def lon_to_tile_x(lon, zoom):

    n = 2 ** zoom

    return (lon + 180.0) / 360.0 * n


def lat_to_tile_y(lat, zoom):

    lat = max(
        -85.05112878,
        min(85.05112878, lat)
    )

    lat_rad = math.radians(lat)

    n = 2 ** zoom

    return (
        1 - math.asinh(math.tan(lat_rad)) / math.pi
    ) / 2 * n


# ==================================================
# DOWNLOAD NASA TILE
# ==================================================

def download_tile(x, y):

    TILE_CACHE.mkdir(
        parents=True,
        exist_ok=True
    )

    path = TILE_CACHE / f"{ZOOM_LEVEL}_{x}_{y}.jpg"

    if path.exists():

        try:
            return Image.open(path).convert("RGB")
        except Exception:
            path.unlink(missing_ok=True)

    url = TILE_URL.format(
        z=ZOOM_LEVEL,
        x=x,
        y=y
    )

    print(f"Downloading NASA tile: {x}/{y}")

    headers = {
        "User-Agent": "BhavishyaVlogs-ReelFactory/1.0"
    }

    last_error = None

    for attempt in range(3):

        try:
            response = requests.get(
                url,
                headers=headers,
                timeout=45
            )

            response.raise_for_status()

            image = Image.open(
                BytesIO(response.content)
            ).convert("RGB")

            image.save(path, quality=95)

            return image

        except Exception as error:

            last_error = error

            print(
                f"Tile attempt {attempt + 1} failed: {error}"
            )

    raise RuntimeError(
        f"NASA tile download failed for {x}/{y}: {last_error}"
    )


# ==================================================
# BUILD SATELLITE MOSAIC
# ==================================================

def build_satellite_map():

    print("Preparing NASA satellite imagery...")

    left = math.floor(
        lon_to_tile_x(MIN_LON, ZOOM_LEVEL)
    )

    right = math.floor(
        lon_to_tile_x(MAX_LON, ZOOM_LEVEL)
    )

    top = math.floor(
        lat_to_tile_y(MAX_LAT, ZOOM_LEVEL)
    )

    bottom = math.floor(
        lat_to_tile_y(MIN_LAT, ZOOM_LEVEL)
    )

    columns = right - left + 1
    rows = bottom - top + 1

    mosaic = Image.new(
        "RGB",
        (
            columns * TILE_SIZE,
            rows * TILE_SIZE
        ),
        BG
    )

    for y in range(top, bottom + 1):

        for x in range(left, right + 1):

            tile = download_tile(x, y)

            position = (
                (x - left) * TILE_SIZE,
                (y - top) * TILE_SIZE
            )

            mosaic.paste(
                tile,
                position
            )

    print(
        f"Satellite mosaic ready: {mosaic.size}"
    )

    return mosaic, left, top


# ==================================================
# GEOJSON TO PIXEL
# ==================================================

def coordinate_to_pixel(
    lon,
    lat,
    left,
    top
):

    global_x = (
        lon_to_tile_x(lon, ZOOM_LEVEL)
        * TILE_SIZE
    )

    global_y = (
        lat_to_tile_y(lat, ZOOM_LEVEL)
        * TILE_SIZE
    )

    x = global_x - left * TILE_SIZE
    y = global_y - top * TILE_SIZE

    return int(x), int(y)


# ==================================================
# FIND MEGHALAYA
# ==================================================

def find_meghalaya(features):

    for feature in features:

        properties = feature.get(
            "properties", {}
        )

        names = [
            properties.get("shapeName", ""),
            properties.get("name", ""),
            properties.get("NAME_1", ""),
            properties.get("shapeISO", ""),
        ]

        combined = " ".join(
            str(name) for name in names
        ).lower()

        if "meghalaya" in combined:
            return feature

    raise RuntimeError(
        "Meghalaya was not found in GeoJSON."
    )


# ==================================================
# DRAW GEOJSON POLYGONS
# ==================================================

def draw_ring(
    draw,
    ring,
    fill,
    outline,
    left,
    top
):

    points = []

    for coordinate in ring:

        if len(coordinate) < 2:
            continue

        point = coordinate_to_pixel(
            coordinate[0],
            coordinate[1],
            left,
            top
        )

        points.append(point)

    if len(points) >= 3:

        draw.polygon(
            points,
            fill=fill,
            outline=outline
        )


def draw_geometry(
    draw,
    geometry,
    fill,
    outline,
    left,
    top
):

    if not geometry:
        return

    kind = geometry.get("type")
    coordinates = geometry.get("coordinates", [])

    if kind == "Polygon":

        for ring in coordinates:

            draw_ring(
                draw,
                ring,
                fill,
                outline,
                left,
                top
            )

    elif kind == "MultiPolygon":

        for polygon in coordinates:

            for ring in polygon:

                draw_ring(
                    draw,
                    ring,
                    fill,
                    outline,
                    left,
                    top
                )


# ==================================================
# BUILD CINEMATIC MAP
# ==================================================

def build_map():

    geojson = download_geojson()

    features = geojson["features"]

    meghalaya = find_meghalaya(features)

    satellite, left, top = build_satellite_map()

    # Improve satellite contrast
    satellite = ImageEnhance.Contrast(
        satellite
    ).enhance(1.15)

    satellite = ImageEnhance.Color(
        satellite
    ).enhance(1.18)

    satellite = ImageEnhance.Brightness(
        satellite
    ).enhance(0.85)

    # Dark cinematic overlay
    overlay = Image.new(
        "RGBA",
        satellite.size,
        (3, 12, 25, 65)
    )

    satellite = Image.alpha_composite(
        satellite.convert("RGBA"),
        overlay
    ).convert("RGB")

    draw = ImageDraw.Draw(satellite)

    # State boundaries
    for feature in features:

        draw_geometry(
            draw,
            feature.get("geometry"),
            None,
            (210, 235, 245),
            left,
            top
        )

    # Meghalaya highlight
    highlight = Image.new(
        "RGBA",
        satellite.size,
        (0, 0, 0, 0)
    )

    highlight_draw = ImageDraw.Draw(highlight)

    draw_geometry(
        highlight_draw,
        meghalaya.get("geometry"),
        (0, 205, 255, 105),
        (0, 240, 255, 255),
        left,
        top
    )

    satellite = Image.alpha_composite(
        satellite.convert("RGBA"),
        highlight
    ).convert("RGB")

    print("Cinematic satellite map built.")

    return satellite, left, top


# ==================================================
# CAMERA CENTER
# ==================================================

def get_camera_center(left, top):

    return coordinate_to_pixel(
        CENTER_LON,
        CENTER_LAT,
        left,
        top
    )


# ==================================================
# CINEMATIC CAMERA FRAME
# ==================================================

def render_frame(
    satellite,
    left,
    top,
    frame_number
):

    progress = frame_number / max(
        1,
        TOTAL_FRAMES - 1
    )

    smooth = (
        progress * progress
        * (3 - 2 * progress)
    )

    # Gradual zoom
    zoom = 1.0 + 0.45 * smooth

    center_x, center_y = get_camera_center(
        left,
        top
    )

    crop_width = int(
        satellite.width / zoom
    )

    crop_height = int(
        satellite.height / zoom
    )

    crop_width = min(
        satellite.width,
        max(100, crop_width)
    )

    crop_height = min(
        satellite.height,
        max(100, crop_height)
    )

    x1 = center_x - crop_width // 2
    y1 = center_y - crop_height // 2

    x1 = max(
        0,
        min(satellite.width - crop_width, x1)
    )

    y1 = max(
        0,
        min(satellite.height - crop_height, y1)
    )

    cropped = satellite.crop(
        (
            x1,
            y1,
            x1 + crop_width,
            y1 + crop_height
        )
    )

    # Map presentation panel
    map_image = cropped.resize(
        (960, 1080),
        Image.Resampling.LANCZOS
    )

    # Simulated 2.5D perspective
    map_image = map_image.transform(
        (960, 1080),
        Image.Transform.AFFINE,
        (1, 0, 0, 0, 1.12, 0),
        resample=Image.Resampling.BICUBIC
    )

    # Soft cinematic edge treatment
    map_image = ImageEnhance.Contrast(
        map_image
    ).enhance(1.08)

    frame = Image.new(
        "RGB",
        (WIDTH, HEIGHT),
        BG
    )

    # Header
    draw = ImageDraw.Draw(frame)

    font_small = get_font(28, True)
    font_title = get_font(74, True)

    draw.text(
        (65, 105),
        "BHAVISHYA VLOGS  /  EARTH DOCUMENTARY",
        font=font_small,
        fill=CYAN
    )

    draw.text(
        (65, 170),
        "MEGHALAYA",
        font=font_title,
        fill=WHITE
    )

    draw.text(
        (68, 265),
        "NORTHEAST INDIA",
        font=get_font(30),
        fill=(175, 205, 225)
    )

    # Map placement
    map_x = 60
    map_y = 390

    frame.paste(
        map_image,
        (map_x, map_y)
    )

    # Location pin on map panel
    pin_x = map_x + 480
    pin_y = map_y + 510

    pulse = 16 + int(
        10 * abs(
            math.sin(progress * math.pi * 6)
        )
    )

    draw = ImageDraw.Draw(frame)

    # Glow
    glow = Image.new(
        "RGBA",
        (WIDTH, HEIGHT),
        (0, 0, 0, 0)
    )

    glow_draw = ImageDraw.Draw(glow)

    glow_draw.ellipse(
        (
            pin_x - pulse * 3,
            pin_y - pulse * 3,
            pin_x + pulse * 3,
            pin_y + pulse * 3
        ),
        fill=(0, 200, 255, 55)
    )

    glow = glow.filter(
        ImageFilter.GaussianBlur(20)
    )

    frame = Image.alpha_composite(
        frame.convert("RGBA"),
        glow
    ).convert("RGB")

    draw = ImageDraw.Draw(frame)

    # Pulsing rings
    draw.ellipse(
        (
            pin_x - pulse,
            pin_y - pulse,
            pin_x + pulse,
            pin_y + pulse
        ),
        outline=CYAN,
        width=5
    )

    draw.ellipse(
        (
            pin_x - 10,
            pin_y - 10,
            pin_x + 10,
            pin_y + 10
        ),
        fill=WHITE
    )

    # Bottom information card
    card = (60, 1515, 1020, 1745)

    draw.rounded_rectangle(
        card,
        radius=30,
        fill=(12, 28, 46),
        outline=(0, 145, 190),
        width=3
    )

    draw.text(
        (95, 1555),
        "LOCATION",
        font=get_font(27, True),
        fill=CYAN
    )

    draw.text(
        (95, 1605),
        "25.47 N  |  91.37 E",
        font=get_font(43, True),
        fill=WHITE
    )

    draw.text(
        (95, 1670),
        "MEGHALAYA, INDIA",
        font=get_font(27),
        fill=(180, 205, 220)
    )

    # Attribution
    draw.text(
        (60, 1790),
        "Imagery: NASA GIBS / Blue Marble",
        font=get_font(20),
        fill=(170, 190, 210)
    )

    draw.text(
        (60, 1835),
        "BOUNDARY DATA: GEOBOUNDARIES",
        font=get_font(18, True),
        fill=(130, 160, 185)
    )

    draw.text(
        (770, 1835),
        "BHAVISHYA VLOGS",
        font=get_font(22, True),
        fill=CYAN
    )

    # Convert to NumPy array
    return np.asarray(
        frame.convert("RGB"),
        dtype=np.uint8
    )


# ==================================================
# VIDEO RENDER
# ==================================================

def render(output_path):

    print("===================================")
    print("BHAVISHYA VLOGS CINEMATIC MAP")
    print("===================================")

    satellite, left, top = build_map()

    output = Path(output_path)

    output.parent.mkdir(
        parents=True,
        exist_ok=True
    )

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
                satellite,
                left,
                top,
                frame_number
            )

            writer.append_data(frame)

            if frame_number % 15 == 0:

                print(
                    f"Rendering: {frame_number}/{TOTAL_FRAMES}"
                )

    finally:
        writer.close()

    if not output.exists():
        raise RuntimeError("Video file was not created.")

    if output.stat().st_size < 10000:
        raise RuntimeError("Video file is too small.")

    print("===================================")
    print("SUCCESS!")
    print(f"OUTPUT: {output}")
    print(f"SIZE: {output.stat().st_size} bytes")
    print(f"RESOLUTION: {WIDTH}x{HEIGHT}")
    print(f"FPS: {FPS}")
    print(f"DURATION: {DURATION} seconds")
    print("===================================")


# ==================================================
# MAIN
# ==================================================

if __name__ == "__main__":

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--output",
        default="output/meghalaya_map.mp4"
    )

    args = parser.parse_args()

    render(args.output)
