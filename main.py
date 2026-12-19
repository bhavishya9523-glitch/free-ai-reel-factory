
import os
import asyncio
import math
import time
import wave
import requests
import numpy as np

from PIL import Image, ImageDraw, ImageFont, ImageOps
from moviepy.editor import (
    ImageClip, AudioFileClip, CompositeVideoClip,
    concatenate_videoclips, CompositeAudioClip
)
import edge_tts

WIDTH, HEIGHT = 1080, 1920
OUTPUT = "reel.mp4"
VOICE = "hi-IN-SwaraNeural"
FPS = 24

SCENES = [
    (
        "Meghalaya green mountains landscape",
        "Hidden in Northeast India is a land of breathtaking beauty.",
        "भारत के उत्तर पूर्व में बसा है मेघालय, एक बेहद खूबसूरत जगह।"
    ),
    (
        "Meghalaya living root bridge",
        "Here, nature and human creativity grow together.",
        "यहाँ प्रकृति और इंसान का रिश्ता बेहद अद्भुत है।"
    ),
    (
        "Meghalaya waterfall tropical forest",
        "Dense forests, giant waterfalls and endless green hills.",
        "घने जंगल, ऊँचे पहाड़ और खूबसूरत झरने इस जगह को खास बनाते हैं।"
    ),
    (
        "Meghalaya traditional village landscape",
        "A culture shaped by nature, tradition and community.",
        "यहाँ की संस्कृति और परंपराएँ भी दुनिया भर में मशहूर हैं।"
    ),
    (
        "Meghalaya sunset mountain landscape",
        "Sometimes, the most beautiful places are still waiting to be discovered.",
        "कभी-कभी सबसे खूबसूरत जगहें आज भी दुनिया की नजरों से दूर हैं।"
    )
]

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation2/LiberationSans-Bold.ttf"
]

def get_font(size):
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            return ImageFont.truetype(path, size)
    raise RuntimeError("No supported English font found.")

def download_image(query, index):
    api = "https://commons.wikimedia.org/w/api.php"
    headers = {"User-Agent": "BhavishyaReelFactory/2.0"}

    for attempt in range(3):
        try:
            params = {
                "action": "query",
                "generator": "search",
                "gsrsearch": "filetype:bitmap " + query,
                "gsrnamespace": 6,
                "gsrlimit": 10,
                "prop": "imageinfo",
                "iiprop": "url",
                "iiurlwidth": 1400,
                "format": "json"
            }

            response = requests.get(
                api, params=params, headers=headers, timeout=30
            )
            response.raise_for_status()

            pages = response.json().get("query", {}).get("pages", {})
            for page in pages.values():
                info = page.get("imageinfo", [{}])[0]
                url = info.get("thumburl") or info.get("url")
                if not url:
                    continue

                img_response = requests.get(
                    url, headers=headers, timeout=30
                )
                img_response.raise_for_status()

                path = f"scene_{index}.jpg"
                with open(path, "wb") as f:
                    f.write(img_response.content)

                # Verify that the downloaded file is a valid image.
                with Image.open(path) as img:
                    img.verify()

                print("Image downloaded:", path)
                return path

        except Exception as error:
            print(f"Image attempt {attempt + 1} failed:", error)
            time.sleep(2)

    print("Using designed fallback background for scene", index)
    return None

def fallback_background(index):
    img = Image.new("RGB", (WIDTH, HEIGHT))
    pixels = img.load()

    for y in range(HEIGHT):
        ratio = y / HEIGHT
        color = (
            int(12 + 15 * ratio),
            int(35 + 35 * ratio),
            int(55 + 25 * ratio)
        )
        for x in range(WIDTH):
            pixels[x, y] = color

    draw = ImageDraw.Draw(img)
    draw.polygon(
        [(0, 1100), (250, 650), (520, 1100)],
        fill=(30, 75, 85)
    )
    draw.polygon(
        [(300, 1150), (720, 570), (1080, 1150)],
        fill=(20, 65, 75)
    )
    return img

def make_frame(path, caption, index):
    if path and os.path.exists(path):
        try:
            img = Image.open(path).convert("RGB")
            img = ImageOps.fit(img, (WIDTH, HEIGHT))
        except Exception:
            img = fallback_background(index)
    else:
        img = fallback_background(index)

    img = img.convert("RGBA")

    # Dark gradient behind the captions.
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    for y in range(HEIGHT):
        alpha = int(190 * max(0, (y - 1050) / 870))
        draw.line((0, y, WIDTH, y), fill=(0, 0, 0, alpha))

    img = Image.alpha_composite(img, overlay)
    draw = ImageDraw.Draw(img)

    title_font = get_font(42)
    caption_font = get_font(66)

    draw.text(
        (65, 1390),
        "BHAVISHYA VLOGS",
        font=title_font,
        fill=(255, 205, 80, 255)
    )

    # Wrap English captions to fit the vertical frame.
    words = caption.split()
    lines = []
    line = ""

    for word in words:
        test = (line + " " + word).strip()
        if draw.textbbox((0, 0), test, font=caption_font)[2] > 940:
            if line:
                lines.append(line)
            line = word
        else:
            line = test

    if line:
        lines.append(line)

    y = 1480
    for line in lines:
        draw.text(
            (65, y),
            line,
            font=caption_font,
            fill=(255, 255, 255, 255),
            stroke_width=3,
            stroke_fill=(0, 0, 0, 255)
        )
        y += 90

    return np.array(img.convert("RGB"))

async def make_voice(text, filename):
    speech = edge_tts.Communicate(
        text, VOICE, rate="-5%", volume="+0%"
    )
    await speech.save(filename)

def create_ambient_music(duration, filename):
    # Original, softly layered ambient tones.
    sample_rate = 44100
    total = int(duration * sample_rate)
    t = np.arange(total) / sample_rate

    fade = np.minimum(1, t / 2) * np.minimum(1, (duration - t) / 2)
    music = (
        0.12 * np.sin(2 * math.pi * 110 * t) +
        0.08 * np.sin(2 * math.pi * 164.81 * t) +
        0.05 * np.sin(2 * math.pi * 220 * t)
    )
    music = music * fade

    audio = np.int16(np.clip(music, -1, 1) * 32767)

    with wave.open(filename, "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(sample_rate)
        file.writeframes(audio.tobytes())

def main():
    os.makedirs("output", exist_ok=True)

    clips = []
    voice_clips = []

    try:
        for i, (query, caption, narration) in enumerate(SCENES):
            print(f"Creating scene {i + 1}/{len(SCENES)}")

            image_path = download_image(query, i)
            frame = make_frame(image_path, caption, i)

            voice_path = f"voice_{i}.mp3"
            asyncio.run(make_voice(narration, voice_path))

            voice = AudioFileClip(voice_path)
            voice_clips.append(voice)

            duration = voice.duration + 0.8
            base = ImageClip(frame).set_duration(duration)

            # Slow cinematic zoom with a gentle horizontal drift.
            zoom = base.resize(
                lambda t: 1.0 + 0.07 * (t / duration)
            )
            zoom = zoom.set_position(
                lambda t: (
                    "center",
                    "center"
                )
            )

            scene = CompositeVideoClip(
                [zoom],
                size=(WIDTH, HEIGHT)
            ).set_duration(duration)

            scene = scene.set_audio(voice).fadein(0.35).fadeout(0.35)
            clips.append(scene)

        video = concatenate_videoclips(clips, method="compose")

        music_path = "ambient_music.wav"
        create_ambient_music(video.duration, music_path)

        music = AudioFileClip(music_path).volumex(0.12)
        final_audio = CompositeAudioClip([video.audio, music])
        video = video.set_audio(final_audio)

        video.write_videofile(
            OUTPUT,
            fps=FPS,
            codec="libx264",
            audio_codec="aac",
            preset="ultrafast",
            threads=2
        )

        print("SUCCESS! Reel saved:", OUTPUT)

        music.close()
        final_audio.close()
        video.close()

    finally:
        for clip in clips:
            clip.close()
        for voice in voice_clips:
            voice.close()

if __name__ == "__main__":
    main()
