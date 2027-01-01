#!/usr/bin/env python3
"""Build the static site in `site/` as `_site/`, once per language. Standard library only."""

from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "site"
ASSETS = ROOT / "docs" / "assets" / "current"
VIDEO = ROOT / "docs" / "assets" / "video"
DEMO = ROOT / "_demo"
REPO = "https://github.com/Soturine/Prescripta"
SITE = "https://soturine.github.io/Prescripta"


class Language(NamedTuple):
    folder: str  # Onde a página fica no site.
    code: str  # hreflang e lang.
    locale: str  # Idioma da demonstração e das legendas.
    name: str


# A ordem é a dos textos em `site/content.json`.
LANGUAGES = (
    Language("", "pt-BR", "pt-BR", "Português"),
    Language("en/", "en", "en-US", "English"),
    Language("es/", "es-ES", "es-ES", "Español"),
)
# O dia da página inicial: horário e tela. O texto de cada um está em `d1_*` a `d8_*`.
DAY = (
    ("08:00", "schedule-requests"),
    ("08:30", "clinical-record"),
    ("09:10", "document-review"),
    ("09:30", "clinical-result"),
    ("10:00", "pharmacy"),
    ("11:40", "finance-charge"),
    ("15:00", "portal-phone"),
    ("17:30", "audit"),
)
GALLERY = {
    "care": (
        "dashboard",
        "schedule",
        "patient-workspace",
        "scanned-review",
        "clinical-abstention",
        "protocols",
        "quick-open",
    ),
    "pharmacy": ("medications", "reconciliation"),
    "office": (
        "first-steps",
        "users",
        "organization",
        "finance-report",
        "stock",
        "connections",
    ),
    "patient": ("portal-access", "portal-release"),
    "research": ("evidence", "research-workspace", "research-analysis"),
    "device": ("dashboard-dark", "tablet-schedule", "mobile-schedule"),
}
PHONE, TABLET = (390, 844), (820, 1180)
UPRIGHT = {"portal-phone": PHONE, "mobile-schedule": PHONE, "tablet-schedule": TABLET}
SHOTS = {name for _, name in DAY} | {name for names in GALLERY.values() for name in names}
SHOTS.add("organization-switch")


class References(HTMLParser):
    """Collects ids and local references so that a broken link fails the build."""

    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []
        self.links: list[str] = []
        self.images_without_alt = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = dict(attrs)
        if values.get("id"):
            self.ids.append(str(values["id"]))
        self.links += [str(values[name]) for name in ("href", "src", "poster") if values.get(name)]
        self.images_without_alt += tag == "img" and "alt" not in values


def shot(base: str, locale: str, name: str, alt: str, label: str) -> str:
    alt = html.escape(alt)
    width, height = UPRIGHT.get(name, (1440, 1000))
    kind = "shot phone" if name in UPRIGHT else "shot"
    return (
        f'<button type="button" class="{kind}" aria-label="{label}: {alt}">'
        f'<img src="{base}img/{locale}/{name}.webp" alt="{alt}" width="{width}" height="{height}"'
        ' loading="lazy"></button>'
    )


def read_transcript(path: Path) -> tuple[list[str], list[str]]:
    """Chapters and spoken text from the transcript, so that both always match the video."""

    chapters, spoken = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        if found := re.fullmatch(r"## (\d+):(\d\d) (.+)", line):
            minutes, seconds, name = found.groups()
            name = html.escape(name)
            chapters.append(
                f'<li><button type="button" data-at="{int(minutes) * 60 + int(seconds)}">'
                f"<time>{int(minutes)}:{seconds}</time><span>{name}</span></button></li>"
            )
            spoken.append(f"<h4>{name}</h4>")
        elif line and not line.startswith(("#", ">")):
            spoken.append(f"<p>{html.escape(line)}</p>")
    return chapters, spoken


def render(index: int, content: dict[str, list[str]]) -> str:
    language = LANGUAGES[index]
    base = "../" if language.folder else ""
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    evidence = json.loads((SOURCE / "evidence.json").read_text(encoding="utf-8"))
    scenarios = json.loads((SOURCE / "scenarios.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    film = json.loads((VIDEO / "manifest.json").read_text(encoding="utf-8"))["videos"][
        language.locale
    ]
    chapters, transcript = read_transcript(VIDEO / language.locale / "transcript.md")
    text = {key: texts[index] for key, texts in content.items()}
    date = evidence["date"]
    values = {
        "base": base,
        "home": "./",
        "repo": REPO,
        "docs": f"{REPO}/blob/main/docs/",
        "site": SITE,
        "url": f"{SITE}/{language.folder}",
        "demo_url": f"{base}demo/?lang={language.locale}",
        "lang": language.code,
        "lang_file": language.locale,
        "lang_name": language.name,
        "version": version,
        "minutes": str(round(film["seconds"] / 60)),
        "megabytes": str(round(film["bytes"] / 1_000_000)),
        "video_file": film["file"],
        "node": package["engines"]["node"].removeprefix(">="),
        "sha": evidence["sha"],
        "short": evidence["sha"][:7],
        "date": date if language.code == "en" else "/".join(reversed(date.split("-"))),
        **{f"e_{key}": evidence[key] for key in ("backend", "frontend", "browser")},
    }

    def fill(template: str, extra: dict[str, str]) -> str:
        return re.sub(r"\{([a-z0-9_]+)\}", lambda match: extra[match.group(1)], template)

    text = {key: fill(value, values) for key, value in text.items()}
    picks, answers = [], []
    for position, item in enumerate(scenarios):
        key, state = item["id"], item["state"]
        checked = " checked" if position == 0 else ""
        picks.append(
            f'<label class="pick"><input type="radio" name="case" value="{key}"{checked}>'
            f"<strong>{text[f'{key}_pick']}</strong><span>{text[f'{key}_context']}</span></label>"
        )
        answers.append(
            f'<article class="answer" id="answer-{key}" data-state="{state}">'
            f"<h3>{text[f'{key}_state']}</h3>"
            f'<p class="who">{text[f"{key}_pick"]}</p><div class="cols">'
            f"<div><h4>{text['why']}</h4><ul>{text[f'{key}_why']}</ul></div>"
            f"<div><h4>{text['unknown']}</h4><ul>{text[f'{key}_unknown']}</ul></div>"
            "</div></article>"
        )
    day = [
        f'<li class="slot"><h3><button type="button" class="open" aria-controls="d{number}">'
        f'<span class="time">{time}</span><span><span class="who">{text[f"d{number}_who"]}</span>'
        f'<span class="what">{text[f"d{number}_what"]}</span></span></button></h3>'
        f'<div class="body" id="d{number}">'
        f"{shot(base, language.locale, name, text[f'd{number}_a'], text['zoom'])}"
        f"<p>{text[f'd{number}_b']}</p></div></li>"
        for number, (time, name) in enumerate(DAY, 1)
    ]
    gallery = [
        f'<li data-group="{group}">{shot(base, language.locale, name, caption, text["zoom"])}'
        f"<p>{caption}</p></li>"
        for group, names in GALLERY.items()
        for name in names
        for caption in [text[f"shot_{name.replace('-', '_')}"]]
    ]
    filters = [
        f'<label><input type="radio" name="group" value="{group}"{" checked" * (group == "all")}>'
        f"{text[f'group_{group}']}</label>"
        for group in ("all", *GALLERY)
    ]
    audiences = [
        f"<div><dt>{text[f'a{number}_t']}</dt><dd>{text[f'a{number}_b']}</dd></div>"
        for number in range(1, 7)
    ]
    faq = [
        f"<details><summary>{text[f'faq{number}_q']}</summary><p>{text[f'faq{number}_a']}</p>"
        "</details>"
        for number in range(1, 6)
    ]
    alternates = [
        f'<link rel="alternate" hreflang="{item.code}" href="{SITE}/{item.folder}">'
        for item in LANGUAGES
    ]
    switcher = [
        f'<a href="{base}{item.folder}" hreflang="{item.code}" lang="{item.code}">{item.name}</a>'
        for item in LANGUAGES
        if item is not language
    ]
    parts = {
        "picks": picks,
        "answers": answers,
        "day": day,
        "gallery": gallery,
        "filters": filters,
        "audiences": audiences,
        "faq": faq,
        "chapters": chapters,
        "transcript": transcript,
        "apart_shot": [
            shot(base, language.locale, "organization-switch", text["apart_a"], text["zoom"])
        ],
        "alternates": alternates,
        "switcher": switcher,
    }
    page = (SOURCE / "template.html").read_text(encoding="utf-8")
    return fill(page, {**values, **text, **{key: "\n".join(rows) for key, rows in parts.items()}})


def problems(output: Path) -> list[str]:
    found = []
    for language in LANGUAGES:
        page = output / language.folder / "index.html"
        name = page.relative_to(output).as_posix()
        parser = References()
        parser.feed(page.read_text(encoding="utf-8"))
        if parser.images_without_alt:
            found.append(f"{name}: {parser.images_without_alt} image(s) without alt")
        if len(parser.ids) != len(set(parser.ids)):
            found.append(f"{name}: repeated id")
        for link in parser.links:
            if link.startswith("#"):
                if link[1:] not in parser.ids:
                    found.append(f"{name}: missing anchor {link}")
            elif link.startswith(f"{REPO}/blob/main/"):
                if not (ROOT / link.removeprefix(f"{REPO}/blob/main/")).exists():
                    found.append(f"{name}: missing repository file {link}")
            elif not link.startswith("https://"):
                target = (page.parent / link.split("?")[0]).resolve()
                apart = target == (output / "demo").resolve() or target.suffix == ".mp4"
                if apart and not target.exists():
                    continue  # Demonstração e vídeos entram só na publicação, que os exige.
                if not (target / "index.html" if target.is_dir() else target).is_file():
                    found.append(f"{name}: missing file {link}")
    return found


def fetch_videos(target: Path) -> None:
    """The narrated videos live in a GitHub release: too big for the repository."""

    manifest = json.loads((VIDEO / "manifest.json").read_text(encoding="utf-8"))
    cache = ROOT / ".tmp" / "video-cache"
    cache.mkdir(parents=True, exist_ok=True)
    for film in manifest["videos"].values():
        file = cache / film["file"]
        if not file.is_file():
            with urllib.request.urlopen(f"{manifest['source']}/{film['file']}") as response:
                file.write_bytes(response.read())
        if hashlib.sha256(file.read_bytes()).hexdigest() != film["sha256"]:
            file.unlink()
            raise SystemExit(f"{film['file']}: not the recorded video")
        shutil.copyfile(file, target / film["file"])


def main() -> int:
    arguments = sys.argv[1:]
    publish = "--publish" in arguments
    paths = [item for item in arguments if item != "--publish"]
    output = Path(paths[0]) if paths else ROOT / "_site"
    if publish and not (DEMO / "index.html").is_file():
        print("Build the demo first: node scripts/build_demo.mjs")
        return 1
    content = json.loads((SOURCE / "content.json").read_text(encoding="utf-8"))
    incomplete = [
        key for key, texts in content.items() if len(texts) != len(LANGUAGES) or not all(texts)
    ]
    if incomplete:
        print("Missing translation: " + ", ".join(incomplete))
        return 1
    if output.exists():
        if any(output.iterdir()) and not (output / ".nojekyll").is_file():
            print(f"{output} is not a previous build. Choose an empty folder.")
            return 1
        shutil.rmtree(output)
    for folder in (*(item.folder for item in LANGUAGES if item.folder), "img", "video", "fonts"):
        (output / folder).mkdir(parents=True)
    for name in ("style.css", "theme.js", "site.js", "favicon.png", "404.html"):
        shutil.copyfile(SOURCE / name, output / name)
    for language in LANGUAGES:
        shutil.copytree(VIDEO / language.locale, output / "video" / language.locale)
        (output / "img" / language.locale).mkdir()
        for name in SHOTS:
            picture = Path(language.locale) / f"{name}.webp"
            shutil.copyfile(ASSETS / picture, output / "img" / picture)
    for name in ("atkinson-latin.woff2", "OFL.txt"):
        shutil.copyfile(SOURCE / "fonts" / name, output / "fonts" / name)
    if publish:
        shutil.copytree(DEMO, output / "demo")
        fetch_videos(output / "video")
    (output / ".nojekyll").touch()
    (output / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {SITE}/sitemap.xml\n", encoding="utf-8"
    )
    addresses = "".join(f"<url><loc>{SITE}/{item.folder}</loc></url>" for item in LANGUAGES)
    (output / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/'
        f'sitemap/0.9">{addresses}</urlset>\n',
        encoding="utf-8",
    )
    for index, language in enumerate(LANGUAGES):
        page = output / language.folder / "index.html"
        page.write_text(render(index, content), encoding="utf-8", newline="\n")
    found = problems(output)
    if found:
        print("\n".join(found))
        return 1
    size = sum(path.stat().st_size for path in output.rglob("*") if path.is_file())
    print(f"Site OK: {len(LANGUAGES)} pages, {size / 1_000_000:.1f} MB in {output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
