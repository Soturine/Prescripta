#!/usr/bin/env python3
"""Build the static site in `site/` as `_site/`, in Portuguese and English. Standard library only."""

from __future__ import annotations

import html
import json
import re
import shutil
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "site"
ASSETS = ROOT / "docs" / "assets" / "current"
DEMO = ROOT / "_demo"
REPO = "https://github.com/Soturine/Prescripta"
SITE = "https://soturine.github.io/Prescripta"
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
    base = "" if index == 0 else "../"
    version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
    evidence = json.loads((SOURCE / "evidence.json").read_text(encoding="utf-8"))
    scenarios = json.loads((SOURCE / "scenarios.json").read_text(encoding="utf-8"))
    package = json.loads((ROOT / "frontend" / "package.json").read_text(encoding="utf-8"))
    text = {key: pair[index] for key, pair in content.items()}
    date = evidence["date"]
    values = {
        "base": base,
        "home": "./",
        "repo": REPO,
        "docs": f"{REPO}/blob/main/docs/",
        "site": SITE,
        "url": f"{SITE}/" if index == 0 else f"{SITE}/en/",
        "demo_url": f"{base}demo/?lang={('pt-BR', 'en-US')[index]}",
        "other_url": "en/" if index == 0 else "../",
        "lang_file": ("pt-BR", "en-US")[index],
        "lang_name": ("Português", "English")[index],
        "version": version,
        "node": package["engines"]["node"].removeprefix(">="),
        "sha": evidence["sha"],
        "short": evidence["sha"][:7],
        "date": "/".join(reversed(date.split("-"))) if index == 0 else date,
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
    parts = {"picks": picks, "answers": answers, "steps": steps, "gallery": gallery}
    page = (SOURCE / "template.html").read_text(encoding="utf-8")
    return fill(page, {**values, **text, **{key: "\n".join(rows) for key, rows in parts.items()}})


def problems(output: Path) -> list[str]:
    found = []
    for page in (output / "index.html", output / "en" / "index.html"):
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
    incomplete = [key for key, pair in content.items() if len(pair) != 2 or not all(pair)]
    if incomplete:
        print("Missing translation: " + ", ".join(incomplete))
        return 1
    if output.exists():
        if any(output.iterdir()) and not (output / ".nojekyll").is_file():
            print(f"{output} is not a previous build. Choose an empty folder.")
            return 1
        shutil.rmtree(output)
    for folder in ("en", "img", "video", "fonts"):
        (output / folder).mkdir(parents=True)
    for name in ("style.css", "theme.js", "site.js", "favicon.png"):
        shutil.copyfile(SOURCE / name, output / name)
    for name in {*STEPS.values(), *GALLERY.values(), "overview-poster"}:
        shutil.copyfile(ASSETS / f"{name}.png", output / "img" / f"{name}.png")
    for name in ("overview.mp4", "overview.pt-BR.vtt", "overview.en-US.vtt"):
        shutil.copyfile(ASSETS / name, output / "video" / name)
    for name in ("atkinson-latin.woff2", "OFL.txt"):
        shutil.copyfile(SOURCE / "fonts" / name, output / "fonts" / name)
    if with_demo:
        shutil.copytree(DEMO, output / "demo")
    (output / ".nojekyll").touch()
    (output / "robots.txt").write_text("User-agent: *\nAllow: /\n", encoding="utf-8")
    (output / "index.html").write_text(render(0, content), encoding="utf-8", newline="\n")
    (output / "en" / "index.html").write_text(render(1, content), encoding="utf-8", newline="\n")
    found = problems(output)
    if found:
        print("\n".join(found))
        return 1
    size = sum(path.stat().st_size for path in output.rglob("*") if path.is_file())
    print(f"Site OK: 2 pages, {size / 1_000_000:.1f} MB in {output}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
