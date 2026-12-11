"""Publish the Markdown codelab as a self-contained, static lesson site."""

import argparse
from collections import defaultdict
from dataclasses import dataclass, field
from html import escape
from pathlib import Path
import re
from shutil import copy2
from string import Template
from textwrap import indent
from urllib.parse import quote, urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from markdown_it import MarkdownIt
from markdown_it.token import Token

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "docs/codelab.md"
ASSETS = ROOT / "codelab"
GITHUB = "https://github.com/JeffinWithYa/qnx-picar-port/blob/main/"
IMAGE_FILES = []
FOOTNOTE_DEF = re.compile(r"^\[\^(\d+)\]:[ \t]+(.+?)[ \t]*$", re.M)
FOOTNOTE_MARK = re.compile(r"\[\^(\d+)\]")
HTML_IMAGE = re.compile(r'(<img\b[^>]*\bsrc=")([^"]+)(")', re.I)
TOPICS = {
    "1": ("Setup", "Flash QNX"),
    "2": ("Setup", "Connect and deploy C++"),
    "3": ("Setup", "Build and deploy"),
    "4": ("Peripherals", "Battery ADC"),
    "5": ("Peripherals", "Grayscale and cliff"),
    "6": ("Peripherals", "Ultrasonic ranging"),
    "7": ("Peripherals", "Steering and camera servos"),
    "8": ("Peripherals", "Rear motors"),
    "9": ("Peripherals", "Feedback and timing"),
    "10": ("Multimedia", "Speaker and microphone"),
    "11": ("Multimedia", "Camera and QNX pulses"),
    "11.1": ("Driver development", "Write a QNX camera driver"),
    "13": ("Local LLM Integration", "Voice and vision on PiCar"),
    "14": ("Local LLM Integration", "Multi-robot collaboration over ROS 2"),
    "15": ("Deployment", "OTA updates with Mender"),
    "16": ("Fault tolerance", "Obstacle stop after an agent crash"),
}
MARKDOWN = MarkdownIt("commonmark").enable("table")
PLATFORM_SHELLS = {
    "Windows": {"bat": "Command Prompt", "git-bash": "Git Bash", "wsl": "WSL · Bash"},
    "Linux": {"sh": "Bash"},
}


@dataclass
class Lesson:
    anchor: str
    title: str
    label: str
    group: str
    body: str
    aliases: list[str] = field(default_factory=list)
    module: str = ""


def slug(heading):
    return re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-")


def local_path(reference):
    href = urlsplit(reference)
    if href.scheme or href.netloc or not href.path:
        return None
    return (SOURCE.parent / href.path).resolve().relative_to(ROOT)


def publish_image(reference):
    path = local_path(reference)
    if path is None:
        return reference
    source = ROOT / path
    if not source.is_file():
        raise ValueError(f"codelab image is missing: {path}")
    if source not in IMAGE_FILES:
        IMAGE_FILES.append(source)
    return "images/" + path.name


def rewrite_links(tokens):
    for token in tokens:
        if token.children:
            rewrite_links(token.children)
        if token.type in ("html_block", "html_inline"):
            token.content = HTML_IMAGE.sub(
                lambda match: match.group(1) + publish_image(match.group(2)) + match.group(3),
                token.content)
            continue
        if token.type == "image":
            token.attrSet("src", publish_image(token.attrGet("src")))
            continue
        if token.type != "link_open":
            continue
        href = urlsplit(token.attrGet("href"))
        path = local_path(token.attrGet("href"))
        if path is None:
            continue
        if path == Path("codelab/driver-probe"):
            token.attrSet("href", "driver-probe.zip")
            token.attrSet("download", "driver-probe.zip")
            continue
        if not (ROOT / path).is_file():
            raise ValueError(f"broken codelab link: {path}")
        fragment = f"#{href.fragment}" if href.fragment else ""
        token.attrSet("href", GITHUB + quote(path.as_posix()) + fragment)


def annotate_source_excerpts(tokens):
    for token in tokens:
        info = token.info.split(maxsplit=1) if token.type == "fence" else []
        if len(info) != 2:
            continue
        language, label = info
        source = (ROOT / label).resolve()
        path = source.relative_to(ROOT)
        if not source.is_file():
            raise ValueError(f"source for codelab excerpt is missing: {label}")
        original = "\n" + source.read_text(encoding="utf-8").rstrip("\n") + "\n"
        excerpt = token.content.strip("\n")
        if not excerpt or not any("\n" + indent(excerpt, " " * offset) + "\n" in original
                                  for offset in range(0, 29, 4)):
            raise ValueError(f"codelab excerpt differs from {label}: {excerpt.splitlines()[:1]}")
        token.info = language
        token.attrSet("data-source", path.as_posix())
        token.attrSet("data-source-url", GITHUB + quote(path.as_posix()))


def group_platform_commands(tokens):
    result = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token.type != "fence" or " tab=" not in token.info:
            result.append(token)
            index += 1
            continue

        pair = tokens[index:index + len(PLATFORM_SHELLS)]
        if len(pair) != len(PLATFORM_SHELLS):
            raise ValueError("platform commands need adjacent Windows and Linux fences")
        panels = []
        for (platform, shells), fence in zip(PLATFORM_SHELLS.items(), pair):
            language, _, tab = fence.info.partition(" tab=")
            if (fence.type != "fence" or fence.level != token.level
                    or tab != platform.lower() or language not in shells):
                raise ValueError(f"expected a {platform} command fence after {token.info!r}")
            fence.info = language
            code = MARKDOWN.renderer.render([fence], MARKDOWN.options, {})
            panels.append(
                f'<div data-platform-panel="{platform}">'
                f'<div class="platform-shell"><span class="platform-name">{platform} · </span>'
                f'{shells[language]}</div>{code}</div>'
            )
        block = Token("html_block", "", 0)
        block.content = '<div class="code-block platform-code">' + "".join(panels) + "</div>\n"
        result.append(block)
        index += len(pair)
    return result


def split_footnotes(text):
    notes = dict(FOOTNOTE_DEF.findall(text))
    body = FOOTNOTE_DEF.sub("", text).strip()
    return body, notes


def render_footnote(text):
    tokens = MARKDOWN.parse(text.strip())
    rewrite_links(tokens)
    html = MARKDOWN.renderer.render(tokens, MARKDOWN.options, {}).strip()
    if html.startswith("<p>") and html.endswith("</p>"):
        html = html[3:-4]
    return html


def additional_references(anchor, notes):
    items = []
    for number in sorted(notes, key=int):
        items.append(
            f'<li id="{escape(anchor)}-ref-{number}">'
            f'{render_footnote(notes[number])} '
            f'<a class="footnote-back" href="#{escape(anchor)}-fn-{number}">Back</a></li>'
        )
    return ('<section class="references" aria-label="Additional references">'
            "<h3>Additional references</h3><ol>" + "".join(items) + "</ol></section>")


def render_markdown(text, anchor=""):
    body, notes = split_footnotes(text)
    referenced = FOOTNOTE_MARK.findall(body)
    if set(referenced) != set(notes):
        raise ValueError(f"footnote mismatch in {anchor or 'markdown'}: "
                         f"{sorted(set(referenced) ^ set(notes))}")
    if notes and not anchor:
        raise ValueError("footnotes need a lesson anchor")
    if notes:
        body = FOOTNOTE_MARK.sub(lambda mark: f"@@FN{mark.group(1)}@@", body)
    tokens = group_platform_commands(MARKDOWN.parse(body))
    if (len(tokens) >= 5 and tokens[0].type == "blockquote_open"
            and tokens[1].type == "heading_open" and tokens[2].content == "Learning outcomes"
            and tokens[4].type == "bullet_list_open"):
        tokens[0].tag = "section"
        tokens[0].attrSet("class", "learning-outcomes")
        tokens[0].attrSet("aria-label", tokens[2].content)
        closing = next(token for token in tokens if token.type == "blockquote_close" and token.level == 0)
        closing.tag = "section"
    rewrite_links(tokens)
    annotate_source_excerpts(tokens)
    result = MARKDOWN.renderer.render(tokens, MARKDOWN.options, {})
    result = re.sub(r"<p><strong>(Sources?)</strong> ",
                    r'<p class="command-sources"><strong>\1</strong> ', result)
    result = re.sub(r"<p><strong>(Checkpoint|Exercise|Final exercise)</strong>",
                    lambda match: '<p class="callout"><strong>' + match[1] + '</strong>',
                    result)
    if not notes:
        return result

    def footnote_link(match):
        number = match.group(1)
        return (f'<sup class="footnote" id="{escape(anchor)}-fn-{number}">'
                f'<a href="#{escape(anchor)}-ref-{number}" '
                f'aria-label="Additional reference {number}">{number}</a></sup>')

    result = re.sub(r"@@FN(\d+)@@", footnote_link, result)
    if "@@FN" in result:
        raise ValueError(f"unresolved footnote in {anchor}")
    return result + additional_references(anchor, notes)


def load_lessons():
    text = SOURCE.read_text(encoding="utf-8")
    lines = text.splitlines(keepends=True)
    tokens = MARKDOWN.parse(text)
    headings = [(token.map, tokens[index + 1].content)
                for index, token in enumerate(tokens)
                if token.type == "heading_open" and token.level == 0
                and (token.tag in ("h1", "h2") or
                     (token.tag == "h3" and re.match(r"\d+\.\d+ ", tokens[index + 1].content)))]
    chapters = []
    for index, ((_, start), full_title) in enumerate(headings):
        end = headings[index + 1][0][0] if index + 1 < len(headings) else len(lines)
        chapters.append((full_title, "".join(lines[start:end]).strip()))

    title, intro = chapters.pop(0)
    summary, introduction = intro.split("\n\n", 1)
    introduction = re.sub(r"^- \[[^\n]+\]\(#[^\n]+\)\n?", "", introduction, flags=re.M)
    lessons = [Lesson("overview", title, "Overview", "Start here", introduction)]
    pending = None
    seen = set()
    for heading, body in chapters:
        key, lesson_title = re.fullmatch(r"(\d+(?:\.\d+)?)\.? (.+)", heading).groups()
        group, label = TOPICS[key]
        seen.add(key)
        if not label:
            pending = (slug(heading), body)
            continue
        aliases = []
        if key == "2":
            aliases.append("2-connect-and-deploy-a-first-script")
        if pending:
            parent, lead = pending
            body = "\n\n".join(part for part in (lead, body) if part)
            aliases.append(parent)
            pending = None
        module = {"7": "pwm.html", "11.1": "driver.html"}.get(key, "")
        lessons.append(Lesson(slug(heading), lesson_title, label, group, body, aliases, module))
    if seen != TOPICS.keys() or pending:
        raise ValueError("the web lesson map does not match the Markdown headings")
    return summary, lessons


def lesson_navigation(lessons):
    groups = defaultdict(list)
    for index, lesson in enumerate(lessons):
        groups[lesson.group].append(
            f'<li><a href="#{escape(lesson.anchor)}" data-step="{index}">'
            '<span class="step-marker" aria-hidden="true"></span>'
            f'<span>{escape(lesson.label)}</span><span class="sr-only" data-step-status></span></a></li>'
        )
    return "".join(f'<div class="nav-group"><p>{escape(name)}</p><ol>{"".join(items)}</ol></div>'
                   for name, items in groups.items())


def render_lesson(index, lesson, summary):
    aliases = "".join(f'<span id="{escape(alias)}" class="anchor"></span>' for alias in lesson.aliases)
    title = escape(lesson.title)
    if index == 0:
        lead = Template((ASSETS / "overview.html").read_text(encoding="utf-8")).substitute(
            title=title, summary=render_markdown(summary))
    else:
        lead = (f'<header class="lesson-heading"><p class="eyebrow">{escape(lesson.group)}</p>'
                f'<h2 tabindex="-1" data-focus>{title}</h2></header>')
    body = render_markdown(lesson.body, lesson.anchor)
    if lesson.module:
        exercise = (ASSETS / lesson.module).read_text(encoding="utf-8")
        body += exercise
    return (f'<section class="lesson" id="{escape(lesson.anchor)}" data-lesson '
            f'data-title="{title}" aria-label="{title}">{aliases}{lead}'
            f'<div class="lesson-body">{body}</div></section>')


def build(output):
    IMAGE_FILES.clear()
    summary, lessons = load_lessons()
    template = Template((ASSETS / "index.html").read_text(encoding="utf-8"))
    page = template.substitute(
        navigation=lesson_navigation(lessons),
        lessons="\n".join(render_lesson(index, lesson, summary)
                           for index, lesson in enumerate(lessons)),
        total=len(lessons),
    )
    output.mkdir(parents=True, exist_ok=True)
    (output / "index.html").write_text(page, encoding="utf-8", newline="\n")
    for filename in ("site.css", "site.js"):
        copy2(ASSETS / filename, output / filename)
    if IMAGE_FILES:
        (output / "images").mkdir(parents=True, exist_ok=True)
        for source in IMAGE_FILES:
            copy2(source, output / "images" / source.name)
    with ZipFile(output / "driver-probe.zip", "w", compression=ZIP_DEFLATED) as archive:
        for source in (
            "codelab/driver-probe/probe.cpp", "codelab/driver-probe/check_probe.cpp",
            "codelab/driver-probe/qnx_probe.cpp",
            "native/ov5647_sensor.h", "native/ov5647_sensor.c",
            "LICENSE", "LICENSES/Apache-2.0.txt", "LICENSES/OV5647-NOTICE.txt",
        ):
            archive.write(ROOT / source, source)
    print(f"Built {len(lessons)} lessons in {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "build/codelab")
    build(parser.parse_args().output)
