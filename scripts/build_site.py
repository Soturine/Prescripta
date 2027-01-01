#!/usr/bin/env python3
"""Build the static site in `site/` as `_site/`, once per language. Standard library only."""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "site"
ASSETS = ROOT / "docs" / "assets" / "current"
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
CAPTIONS = {
    "pt-BR": ASSETS / "overview.pt-BR.vtt",
    "en-US": ASSETS / "overview.en-US.vtt",
    "es-ES": ASSETS / "overview.es-ES.vtt",
}
STEPS = {"s1": "schedule", "s2": "document-review", "s3": "clinical-result", "s4": "reports"}
GALLERY = {
    "g1": "dashboard-dark",
    "g2": "clinical-abstention",
    "g3": "pharmacy",
    "g4": "protocols",
    "g5": "research-workspace",
    "g6": "audit",
    "g7": "organization",
    "g8": "dashboard-en-US",
    "g9": "clinical-record",
    "g10": "scanned-review",
    "g11": "portal-release",
    "g12": "finance-charge",
    "g13": "connections",
    "g14": "dashboard-es-ES",
    "g15": "quick-open",
    "g16": "signed-notices",
}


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


def shot(base: str, name: str, alt: str, label: str) -> str:
    alt = html.escape(alt)
    return (
        f'<button type="button" class="shot" aria-label="{label}: {alt}">'
        f'<img src="{base}img/{name}.png" alt="{alt}" width="1440" height="1000" loading="lazy">'
        "</button>"
    )


def render(index: int, content: dict[str, list[str]]) -> str:
    language = LANGUAGES[index]
    base = "../" if language.folder else ""
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    evidence = json.loads((SOURCE / "evidence.json").read_text(encoding="utf-8"))
    scenarios = json.loads((SOURCE / "scenarios.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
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
    steps = [
        f"<li><div><h3>{text[f'{key}_t']}</h3><p>{text[f'{key}_b']}</p></div>"
        f"{shot(base, name, text[f'{key}_a'], text['zoom'])}</li>"
        for key, name in STEPS.items()
    ]
    gallery = [
        f"<li>{shot(base, name, text[key], text['zoom'])}<p>{text[key]}</p></li>"
        for key, name in GALLERY.items()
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
        "steps": steps,
        "gallery": gallery,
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
                if target == (output / "demo").resolve() and not target.exists():
                    continue  # Montada à parte; a publicação exige que ela exista.
                if not (target / "index.html" if target.is_dir() else target).is_file():
                    found.append(f"{name}: missing file {link}")
    timings = {
        locale: re.findall(r"^.+ --> .+$", path.read_text(encoding="utf-8"), re.MULTILINE)
        for locale, path in CAPTIONS.items()
    }
    found += [
        f"{CAPTIONS[locale].name}: timings differ from the Portuguese captions"
        for locale, cues in timings.items()
        if cues != timings["pt-BR"]
    ]
    return found


def main() -> int:
    arguments = sys.argv[1:]
    with_demo = "--with-demo" in arguments
    paths = [item for item in arguments if item != "--with-demo"]
    output = Path(paths[0]) if paths else ROOT / "_site"
    if with_demo and not (DEMO / "index.html").is_file():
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
    for name in ("style.css", "theme.js", "site.js", "favicon.png"):
        shutil.copyfile(SOURCE / name, output / name)
    for name in {*STEPS.values(), *GALLERY.values(), "overview-poster"}:
        shutil.copyfile(ASSETS / f"{name}.png", output / "img" / f"{name}.png")
    for source in (ASSETS / "overview.mp4", *CAPTIONS.values()):
        shutil.copyfile(source, output / "video" / source.name)
    for name in ("atkinson-latin.woff2", "OFL.txt"):
        shutil.copyfile(SOURCE / "fonts" / name, output / "fonts" / name)
    if with_demo:
        shutil.copytree(DEMO, output / "demo")
    (output / ".nojekyll").touch()
    (output / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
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
