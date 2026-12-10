#!/usr/bin/env python3
"""Build the offline CLI guide from the toolbox Markdown pages.

Install markdown-it-py, then run python3 tools/gen_html_guide.py from the
toolbox directory. Use --check to compare the page with its current sources.
"""

import argparse
from html import escape
import os
from pathlib import Path
import re
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt


TOOLBOX = Path(__file__).resolve().parents[1]
OUTPUT = TOOLBOX / "cli_guide.html"
TEMPLATE = Path(__file__).with_name("cli_guide_template.html")
DOCS = "tool_docs"
OPTIONS = f"{DOCS}/testcase_options"

NAVIGATION = {
    "Get started": [
        ("overview", "Quick start", "README.md"),
        ("test-cases", "All test cases", f"{OPTIONS}/README.md"),
    ],
    "Layer 3": [
        (test, label, f"{OPTIONS}/{test}.md")
        for test, label in (
            ("tcp", "TCP"), ("udp", "UDP"), ("tcp6", "TCP over IPv6"),
            ("udp6", "UDP over IPv6"), ("qos", "QoS"), ("mcast", "Multicast"),
        )
    ],
    "Layer 4": [
        (test, label, f"{OPTIONS}/{test}.md")
        for test, label in (
            ("http", "HTTP"), ("ftp", "FTP"), ("browser", "Browser"), ("video", "Video"),
        )
    ],
    "Connectivity": [
        ("ping", "Ping", f"{OPTIONS}/ping.md"),
        ("generic", "Generic command", f"{OPTIONS}/generic.md"),
        ("port-reset", "Port reset", f"{OPTIONS}/port_reset.md"),
    ],
    "Shared reference": [
        ("common", "Options and defaults", f"{OPTIONS}/common.md"),
        ("clients", "Clients and groups", f"{DOCS}/clients-and-groups.md"),
        ("suites", "Combined suites", f"{DOCS}/testcases.md"),
        ("test-house", "Test House setup", f"{DOCS}/test-house.md"),
        ("attenuation", "Attenuation", f"{DOCS}/attenuation.md"),
        ("robot", "Robot roaming", f"{DOCS}/robot.md"),
    ],
}


def heading_id(text):
    """Use the same fragments as the source Markdown."""
    return re.sub(r"[^\w -]", "", text.lower()).replace(" ", "-")


def navigation_html(documents):
    groups = []
    for label, pages in NAVIGATION.items():
        links = []
        for key, title, path in pages:
            links.append(f'<li><a href="#{key}">{escape(title)}</a></li>')
            if key == "overview":
                _, _, _, anchors = documents[TOOLBOX / path]
                for link_title in (
                    "Setup for your first test",
                    "Run your first test",
                    "Choose where results are saved",
                    "Choose and configure clients",
                ):
                    links.append(f'<li><a href="#{anchors[heading_id(link_title)]}">{link_title}</a></li>')
            elif key == "clients":
                _, _, _, anchors = documents[TOOLBOX / path]
                for fragment, link_title in (
                    ("find-clients-and-create-stations", "Create a station"),
                    ("create-a-group", "Create a group"),
                    ("create-a-wi-fi-profile", "Create a Wi-Fi profile"),
                ):
                    links.append(f'<li><a href="#{anchors[fragment]}">{link_title}</a></li>')
        items = "\n".join(links)
        if label in ("Layer 3", "Layer 4", "Connectivity"):
            groups.append(f'<details class="nav-group"><summary>{escape(label)}</summary><ul>{items}</ul></details>')
        else:
            groups.append(f'<div class="nav-group"><h2>{escape(label)}</h2><ul>{items}</ul></div>')
    return "\n".join(groups)


def command_block(tokens, index, _options, _env):
    """Keep the CLI text intact for copying and offline use."""
    token = tokens[index]
    label = "Shell" if token.info.strip() == "bash" else "Example"
    return (
        '<div class="command-block"><div class="command-toolbar">'
        f'<span>{label}</span><button type="button" class="copy-button" hidden>Copy</button>'
        f'</div><pre><code>{escape(token.content)}</code></pre></div>\n'
    )


def render_guide():
    markdown = MarkdownIt("commonmark", {"html": False}).enable("table")
    markdown.renderer.rules["fence"] = command_block
    entries = [entry for group in NAVIGATION.values() for entry in group]
    documents = {}
    for key, label, path in entries:
        source = TOOLBOX / path
        tokens = markdown.parse(source.read_text(encoding="utf-8"))
        anchors = {}
        for index, token in enumerate(tokens):
            if token.type != "heading_open":
                continue
            text = tokens[index + 1].content
            fragment = heading_id(text)
            if fragment in anchors:
                raise ValueError(f"Duplicate heading {text!r} in {source}")
            anchors[fragment] = key if token.tag == "h1" else f"{key}-{fragment}"
            if token.tag == "h1":
                token.tag = tokens[index + 2].tag = "h2"
                token.attrSet("class", "page-title")
            else:
                # The guide's title uses h1 and each document title uses h2.
                token.tag = tokens[index + 2].tag = f"h{min(int(token.tag[1]) + 1, 6)}"
                token.attrSet("id", anchors[fragment])
        documents[source] = (key, label, tokens, anchors)

    articles = []
    for source, (key, label, tokens, _) in documents.items():
        for token in tokens:
            for child in token.children or ():
                if child.type != "link_open":
                    continue
                url = urlsplit(child.attrGet("href"))
                if url.scheme or url.netloc:
                    continue
                target = (source.parent / unquote(url.path)).resolve() if url.path else source
                if target == OUTPUT:
                    child.attrSet("href", "#test-cases")
                elif target in documents:
                    target_key, _, _, anchors = documents[target]
                    fragment = unquote(url.fragment)
                    child.attrSet("href", "#" + (anchors[fragment] if fragment else target_key))
                else:
                    if not target.is_file():
                        raise FileNotFoundError(f"{source}: {target}")
                    href = Path(os.path.relpath(target, OUTPUT.parent)).as_posix()
                    child.attrSet("href", href + (f"#{url.fragment}" if url.fragment else ""))

        toc = [
            f'<a href="#{escape(token.attrGet("id"))}">{escape(tokens[index + 1].content)}</a>'
            for index, token in enumerate(tokens)
            if token.type == "heading_open" and token.tag == "h3"
        ]
        body = markdown.renderer.render(tokens, markdown.options, {})
        title, rest = body.split("</h2>", 1)
        outline = '\n<nav class="page-outline" aria-label="On this page">' + " ".join(toc) + "</nav>\n"
        articles.append(
            f'<article id="{key}" class="reference-page" data-label="{escape(label)}">\n'
            f"{title}</h2>{outline}{rest}</article>"
        )
    template = TEMPLATE.read_text(encoding="utf-8")
    return template.replace("<!-- GUIDE_NAVIGATION -->", navigation_html(documents)).replace(
        "<!-- GUIDE_CONTENT -->", "\n".join(articles)
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="check that the HTML matches its sources")
    args = parser.parse_args()
    html = render_guide()
    if args.check:
        if not OUTPUT.exists() or OUTPUT.read_text(encoding="utf-8") != html:
            parser.exit(1, f"{OUTPUT.name} is stale. Run python3 tools/gen_html_guide.py.\n")
        print(f"{OUTPUT.name} matches its sources")
    else:
        OUTPUT.write_text(html, encoding="utf-8")
        print(f"Wrote {OUTPUT}")


if __name__ == "__main__":
    main()
