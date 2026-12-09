
import asyncio
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import edge_tts


# BellWether Vietnamese Learning Center
# B1 Shared Audio Generator V1.2

VOICES = {
    "female": "vi-VN-HoaiMyNeural",
    "male": "vi-VN-NamMinhNeural",
}

ROOT = Path(__file__).resolve().parent

LESSONS = {
    "03": {
        "title": "Giai tri",
        "html": "lesson03.html",
        "audio": "audio03",
    },
    "04": {
        "title": "Dich vu",
        "html": "lesson04.html",
        "audio": "audio04",
    },
}


def normalize(text):
    return unicodedata.normalize(
        "NFC", text
    ).strip()


def extract_array(html, name):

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

    if not isinstance(data, list):
        raise RuntimeError(
            f"Invalid array: {name}"
        )

    return data


def collect_texts(html):

    texts = set()

    def add(text):
        text = normalize(text)

        if text:
            texts.add(text)

    # Vocabulary and three examples

    for word in extract_array(html, "words"):

        add(word[0])

        for example in word[3]:
            add(example[0])

    # Vocabulary culture notes

    for item in extract_array(
        html, "wordCulture"
    ):
        add(item[0])

    # Grammar examples

    for item in extract_array(
        html, "grammar"
    ):
        for example in item[3]:
            add(example[0])

    # Dialogues

    for dialogue in extract_array(
        html, "dialogues"
    ):
        for line in dialogue[1]:
            add(line[1])

    # Culture

    for item in extract_array(
        html, "culture"
    ):
        for example in item[2]:
            add(example[0])

    # Reading

    for item in extract_array(
        html, "reading"
    ):
        add(item[0])

    # Listening

    for item in extract_array(
        html, "listening"
    ):
        add(item[0])

    # Speaking

    for item in extract_array(
        html, "speaking"
    ):
        add(item[0])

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
                raise RuntimeError(
                    "Audio not created"
                )

            if temp.stat().st_size == 0:
                raise RuntimeError(
                    "Empty audio file"
                )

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


async def generate_lesson(number):

    config = LESSONS[number]

    html_path = ROOT / config["html"]

    if not html_path.exists():
        raise RuntimeError(
            f"Missing file: {html_path}"
        )

    html = html_path.read_text(
        encoding="utf-8"
    )

    texts = collect_texts(html)

    if not texts:
        raise RuntimeError(
            "No Vietnamese texts found"
        )

    out = ROOT / config["audio"]
    out.mkdir(exist_ok=True)

    manifest = {
        "female": {},
        "male": {},
    }

    total = len(texts) * len(VOICES)

    count = 0
    generated = 0
    skipped = 0

    print("=" * 60, flush=True)
    print("BellWether Vietnamese B1")
    print(f"Lesson: {number}")
    print(f"Title: {config['title']}")
    print(f"Unique texts: {len(texts)}")
    print(f"Total MP3 files: {total}")
    print(f"Output: {out}")
    print("=" * 60, flush=True)

    for gender, voice in VOICES.items():

        print(
            f"\nVOICE: {gender} - {voice}",
            flush=True,
        )

        for text in texts:

            count += 1

            filename = filename_for(
                text, voice
            )

            path = out / filename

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

            percent = count / total * 100

            print(
                f"Lesson {number} "
                f"[{count}/{total}] "
                f"({percent:.1f}%) "
                f"{gender} {result}: {text}",
                flush=True,
            )

    manifest_path = out / "manifest.json"
    temp_manifest = out / "manifest.tmp"

    temp_manifest.write_text(
        json.dumps(
            manifest,
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    temp_manifest.replace(manifest_path)

    print("\n" + "=" * 60)
    print("AUDIO GENERATION COMPLETE")
    print(f"Lesson: {number}")
    print(f"New MP3 files: {generated}")
    print(f"Existing MP3 files: {skipped}")
    print(f"Total audio entries: {total}")
    print(f"Manifest: {manifest_path}")
    print("=" * 60, flush=True)


async def main():

    selected = sys.argv[1:] or ["03", "04"]

    for number in selected:

        if number not in LESSONS:
            raise RuntimeError(
                f"Unsupported lesson: {number}"
            )

    for number in selected:

        await generate_lesson(number)

    print("\nALL SELECTED LESSONS COMPLETE")


if __name__ == "__main__":
    asyncio.run(main())
