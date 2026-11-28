
import asyncio
import hashlib
import json
import re
import unicodedata
from pathlib import Path

import edge_tts

VOICES = {
    "female": "vi-VN-HoaiMyNeural",
    "male": "vi-VN-NamMinhNeural",
}

ROOT = Path(__file__).resolve().parent
HTML = ROOT / "lesson02.html"
OUT = ROOT / "audio02"

OUT.mkdir(exist_ok=True)

html = HTML.read_text(encoding="utf-8")


def normalize(text):
    return unicodedata.normalize("NFC", text).strip()


def extract_array(name):
    pattern = (
        r"const\s+"
        + re.escape(name)
        + r"\s*=\s*"
    )

    match = re.search(pattern, html)

    if not match:
        raise RuntimeError(
            f"Cannot find array: {name}"
        )

    data, _ = json.JSONDecoder().raw_decode(
        html[match.end():].lstrip()
    )

    return data


def collect_texts():
    texts = set()

    def add(text):
        text = normalize(text)
        if text:
            texts.add(text)

    # Vocabulary and three examples
    for word in extract_array("words"):
        add(word[0])

        for example in word[3]:
            add(example[0])

    # Vocabulary culture notes
    for item in extract_array("wordCulture"):
        add(item[0])

    # Grammar examples
    for item in extract_array("grammar"):
        for example in item[3]:
            add(example[0])

    # Dialogues
    for dialogue in extract_array("dialogues"):
        for line in dialogue[1]:
            add(line[1])

    # Culture
    for item in extract_array("culture"):
        for example in item[2]:
            add(example[0])

    # Listening exercises
    for item in extract_array("listening"):
        add(item[0])

    # Reading
    for item in extract_array("reading"):
        add(item[0])

    # Speaking exercises
    speaking = [
        "Bạn thích món ăn Việt Nam nào nhất?",
        "Bạn thường ăn gì vào buổi sáng?",
        "Bạn có biết nấu món ăn Việt Nam không?",
        "Ẩm thực nước bạn khác ẩm thực Việt Nam như thế nào?",
    ]

    for text in speaking:
        add(text)

    return sorted(texts)


def filename_for(text, voice):
    key = f"{voice}|{text}"

    digest = hashlib.sha256(
        key.encode("utf-8")
    ).hexdigest()[:24]

    return digest + ".mp3"


async def generate_one(text, voice, path):
    if path.exists() and path.stat().st_size > 0:
        return "SKIP"

    temp = path.with_suffix(".tmp")

    for attempt in range(1, 4):
        try:
            if temp.exists():
                temp.unlink()

            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate="+0%",
                volume="+0%",
            )

            await asyncio.wait_for(
                communicate.save(str(temp)),
                timeout=90,
            )

            if not temp.exists():
                raise RuntimeError("Audio not created")

            if temp.stat().st_size == 0:
                raise RuntimeError("Empty audio file")

            temp.replace(path)

            await asyncio.sleep(0.5)

            return "OK"

        except Exception as error:
            print(
                f"Retry {attempt}/3: {error}",
                flush=True,
            )

            if temp.exists():
                temp.unlink()

            if attempt == 3:
                raise

            await asyncio.sleep(attempt * 3)


async def main():
    texts = collect_texts()

    if not texts:
        raise RuntimeError("No Vietnamese texts found")

    manifest = {
        "female": {},
        "male": {},
    }

    total = len(texts) * len(VOICES)
    count = 0
    generated = 0
    skipped = 0

    print("=" * 50)
    print("BellWether Vietnamese B1")
    print("Lesson 02 - Audio Generator V1.2")
    print(f"Unique Vietnamese texts: {len(texts)}")
    print(f"Total audio files: {total}")
    print("=" * 50)

    for gender, voice in VOICES.items():
        print(f"\nVOICE: {gender} - {voice}")

        for text in texts:
            count += 1

            filename = filename_for(text, voice)
            path = OUT / filename

            result = await generate_one(
                text,
                voice,
                path,
            )

            manifest[gender][text] = filename

            if result == "OK":
                generated += 1
            else:
                skipped += 1

            print(
                f"[{count}/{total}] "
                f"{gender} {result}: {text}",
                flush=True,
            )

    manifest_path = OUT / "manifest.json"
    temp_manifest = OUT / "manifest.tmp"

    temp_manifest.write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    temp_manifest.replace(manifest_path)

    print("\n" + "=" * 50)
    print("AUDIO GENERATION COMPLETE")
    print(f"New MP3 files: {generated}")
    print(f"Existing MP3 files: {skipped}")
    print(f"Total audio entries: {total}")
    print(f"Manifest: {manifest_path}")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(main())
