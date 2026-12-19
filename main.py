import os
import asyncio
import requests
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps
from moviepy.editor import ImageClip, concatenate_videoclips, AudioFileClip, CompositeAudioClip
import edge_tts

WIDTH, HEIGHT = 1080, 1920
OUTPUT = "reel.mp4"
VOICE = "hi-IN-SwaraNeural"

SCENES = [
    ("Meghalaya landscape mountains", "भारत के उत्तर पूर्व में बसा है मेघालय, एक बेहद खूबसूरत राज्य।"),
    ("Meghalaya living root bridge", "यहाँ प्रकृति और इंसान का रिश्ता अद्भुत है।"),
    ("Northeast India green forest waterfall", "घने जंगल, ऊँचे पहाड़ और झरने इस जगह को खास बनाते हैं।"),
    ("Meghalaya traditional village", "यहाँ की संस्कृति और परंपराएँ भी दुनिया भर में मशहूर हैं।"),
    ("Meghalaya scenic sunset mountains", "ऐसी खूबसूरत जगहों को देखने के लिए भारत से बेहतर क्या हो सकता है।")
]

FONT_PATH = "/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf"

def get_font(size):
    try:
        return ImageFont.truetype(FONT_PATH, size)
    except OSError:
        return ImageFont.load_default()

def get_image(query, index):
    url = "https://commons.wikimedia.org/w/api.php"
    params = {
        "action": "query", "generator": "search",
        "gsrsearch": "filetype:bitmap " + query,
        "gsrnamespace": 6, "gsrlimit": 5,
        "prop": "imageinfo", "iiprop": "url",
        "iiurlwidth": 1080, "format": "json"
    }
    headers = {"User-Agent": "FreeReelFactory/1.0 (educational project)"}
    try:
        data = requests.get(url, params=params, headers=headers, timeout=25).json()
        pages = data.get("query", {}).get("pages", {})
        for page in pages.values():
            info = page.get("imageinfo", [{}])[0]
            image_url = info.get("thumburl") or info.get("url")
            if image_url:
                response = requests.get(image_url, headers=headers, timeout=30)
                response.raise_for_status()
                path = f"scene_{index}.jpg"
                with open(path, "wb") as f:
                    f.write(response.content)
                return path
    except Exception as e:
        print("Image download failed:", e)
    return None

def make_background(path, caption):
    if path:
        img = Image.open(path).convert("RGB")
        img = ImageOps.fit(img, (WIDTH, HEIGHT))
    else:
        img = Image.new("RGB", (WIDTH, HEIGHT), (20, 35, 50))
    overlay = Image.new("RGBA", (WIDTH, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    for y in range(HEIGHT):
        alpha = int(190 * y / HEIGHT)
        draw.line((0, y, WIDTH, y), fill=(0, 0, 0, alpha))
    img = Image.alpha_composite(img.convert("RGBA"), overlay)
    draw = ImageDraw.Draw(img)
    draw.text((65, 1450), "BHAVISHYA VLOGS", font=get_font( forty := 40), fill=(255, 210, 90, 255))
    words = caption.split()
    lines, line = [], ""
    font = get_font( sixty :=  sixty if False else  sixty if False else  sixty if False else  sixty if False else 60)
    for word in words:
        test = (line + " " + word).strip()
        if draw.textbbox((0, 0), test, font=font)[2] > 940:
            lines.append(line)
            line = word
        else:
            line = test
    if line:
        lines.append(line)
    y = 1530
    for text in lines:
        draw.text((65, y), text, font=font, fill="white", stroke_width=2, stroke_fill="black")
        y += 90
    return np.array(img.convert("RGB"))

async def make_voice(text, filename):
    communicate = edge_tts.Communicate(text, VOICE, rate="-5%")
    await communicate.save(filename)

def main():
    clips, voices = [], []
    os.makedirs("output", exist_ok=True)
    for i, (query, caption) in enumerate(SCENES):
        print(f"Creating scene {i+1}/{len(SCENES)}")
        image_path = get_image(query, i)
        frame = make_background(image_path, caption)
        voice_path = f"voice_{i}.mp3"
        asyncio.run(make_voice(caption, voice_path))
        audio = AudioFileClip(voice_path)
        duration = audio.duration + 1.0
        base = ImageClip(frame).set_duration(duration)
        zoom = base.resize(lambda t: 1 + 0.035 * t / duration)
        from moviepy.editor import CompositeVideoClip
        scene = CompositeVideoClip([zoom.set_position("center")], size=(WIDTH, HEIGHT)).set_audio(audio)
        clips.append(scene)
        voices.append(audio)
    video = concatenate_videoclips(clips, method="compose")
    video.write_videofile(OUTPUT, fps=24, codec="libx264", audio_codec="aac", preset="ultrafast", threads=2)
    video.close()
    for clip in clips:
        clip.close()
    print("DONE! Video saved as", OUTPUT)

if __name__ == "__main__":
    main()
