import argparse
import sys
from copy import copy
from functools import lru_cache
from pathlib import Path

from markdown_it import MarkdownIt
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.texmath import texmath_plugin
from pylatexenc.latex2text import LatexNodes2Text, MacroTextSpec, get_default_latex_context_db
from pylatexenc.latexwalker import LatexWalkerParseError
from rich.console import Console
from rich.markdown import CodeBlock, Markdown, TextElement
from rich.rule import Rule
from rich.text import Text
from termaid import render
from textual.app import App
from textual.containers import Horizontal, VerticalScroll
from textual.widgets import Static


MARKDOWN_PARSER = (
    MarkdownIt()
    .enable(["strikethrough", "table"])
    .use(dollarmath_plugin, allow_labels=False, allow_space=False, allow_digits=False)
    .use(texmath_plugin, delimiters="brackets")
)


MATH_CONTEXT = get_default_latex_context_db()
MATH_CONTEXT.add_context_category(
    "slideterm",
    macros=[MacroTextSpec(name, simplify_repl="(%s)/(%s)") for name in ("frac", "dfrac", "tfrac")],
    prepend=True,
)


def render_math(source):
    source = source.strip()
    try:
        rendered = LatexNodes2Text(MATH_CONTEXT, keep_braced_groups=True).latex_to_text(
            rf"\({source}\)", tolerant_parsing=False
        )
    except LatexWalkerParseError:
        return source
    return rendered.strip() or source


@lru_cache(maxsize=128)
def render_diagram(source):
    try:
        return render(source).rstrip()
    except Exception:
        # Keep the rest of the slide readable if a third-party renderer fails.
        return ""


class DiagramBlock(CodeBlock):
    def __rich_console__(self, console, options):
        if self.lexer_name.lower() == "mermaid":
            drawing = render_diagram(self.text.plain)
            if drawing:
                yield Text(drawing, style="cyan", overflow="fold")
                return
            yield Text("This Mermaid diagram could not be rendered.", style="yellow")
        yield from super().__rich_console__(console, options)


class MathBlock(TextElement):
    def __rich_console__(self, console, options):
        yield Text(render_math(self.text.plain), justify="center")


class TerminalMarkdown(Markdown):
    elements = {**Markdown.elements, "fence": DiagramBlock, "math_block": MathBlock}

    def __init__(self, source):
        super().__init__("")
        self.markup = source
        self.parsed = MARKDOWN_PARSER.parse(source)
        for token in self.parsed:
            for child in token.children or ():
                if child.type == "math_inline":
                    child.type = "text"
                    child.content = render_math(child.content)


def sections(source):
    document = TerminalMarkdown(source)
    lines = source.split("\n")
    start = 0
    for index, token in enumerate(document.parsed):
        if token.type == "hr" and token.level == 0 and lines[token.map[0]].strip() == "---":
            if start < index:
                section = copy(document)
                section.parsed = document.parsed[start:index]
                yield section
            start = index + 1
    if start < len(document.parsed):
        section = copy(document)
        section.parsed = document.parsed[start:]
        yield section


class SlideViewer(App):
    CSS = """
    #slide-header { height: 1; padding: 0 1; background: $panel; }
    #slide-status { width: 1fr; }
    #slide-brand { width: auto; margin-left: 1; text-style: bold; }
    #slide-scroll { height: 1fr; }
    #slide { height: auto; padding: 1 2; }
    #slide-help { height: auto; padding: 0 1; background: $panel; }
    """
    BINDINGS = [
        ("enter,n", "next_slide", "Next"),
        ("p", "previous_slide", "Previous"),
        ("q", "quit", "Quit"),
    ]
    ENABLE_COMMAND_PALETTE = False

    def __init__(self, documents, path):
        super().__init__()
        self.documents = documents
        self.filename = path.name
        self.index = 0

    def compose(self):
        with Horizontal(id="slide-header"):
            yield Static(id="slide-status")
            yield Static("SlideTerm", id="slide-brand")
        with VerticalScroll(id="slide-scroll"):
            yield Static(id="slide")
        yield Static(id="slide-help")

    def on_mount(self):
        self.query_one(VerticalScroll).focus()
        self.show_slide()

    def show_slide(self):
        last = self.index == len(self.documents) - 1
        self.query_one("#slide-status", Static).update(
            Text(f"{self.filename}  ·  {self.index + 1}/{len(self.documents)}", no_wrap=True, overflow="ellipsis")
        )
        self.query_one("#slide", Static).update(self.documents[self.index])
        self.query_one("#slide-help", Static).update(
            f"Enter {'finish' if last else 'next'} · P previous · Q quit · ↑ ↓ / PgUp PgDn scroll"
        )
        self.query_one(VerticalScroll).scroll_home(animate=False, immediate=True)

    def action_next_slide(self):
        if self.index == len(self.documents) - 1:
            self.exit()
        else:
            self.index += 1
            self.show_slide()

    def action_previous_slide(self):
        if self.index > 0:
            self.index -= 1
            self.show_slide()


def main():
    parser = argparse.ArgumentParser(
        description="SlideTerm reads Markdown-formatted slides in your terminal.",
        epilog="Separate slides with a line containing only --- after a blank line.",
    )
    parser.add_argument("path", nargs="?", type=Path, metavar="MARKDOWN_FILE", help="UTF-8 Markdown file to open (required)")
    parser.add_argument("--all", action="store_true", help="print all sections without prompts")
    args = parser.parse_args()
    if args.path is None:
        parser.error("a Markdown file is required. Try 'python slideterm.py --help' for more information.")

    try:
        documents = list(sections(args.path.read_text(encoding="utf-8-sig")))
    except (OSError, UnicodeError) as error:
        parser.error(str(error))

    if sys.platform == "win32" and not sys.stdout.isatty():
        sys.stdout.reconfigure(encoding="utf-8")
    console = Console()
    if not documents:
        console.print("The document has no content.")
    elif args.all or not (console.is_terminal and sys.stdin.isatty()):
        for index, document in enumerate(documents):
            if index:
                console.print(Rule())
            console.print(document)
    else:
        SlideViewer(documents, args.path).run()


if __name__ == "__main__":
    main()
