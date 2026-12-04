import argparse
import re
import sys
from copy import copy
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote

from PIL import Image, ImageOps

from markdown_it import MarkdownIt
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.texmath import texmath_plugin
from pylatexenc.latex2text import LatexNodes2Text, MacroTextSpec, get_default_latex_context_db
from pylatexenc.latexwalker import LatexWalkerParseError
from pylatexenc.latexwalker import get_default_latex_context_db as get_default_latex_parser_context
from pylatexenc.macrospec import MacroSpec
from rich.color import Color
from rich.console import Console
from rich.markdown import CodeBlock, ImageItem, Markdown, TextElement
from rich.style import Style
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
    macros=[
        *(MacroTextSpec(name, simplify_repl="(%s)/(%s)") for name in ("frac", "dfrac", "tfrac")),
        MacroTextSpec("operatorname", simplify_repl="%s"),
    ],
    prepend=True,
)
MATH_PARSER_CONTEXT = get_default_latex_parser_context()
MATH_PARSER_CONTEXT.add_context_category(
    "slideterm", macros=[MacroSpec("operatorname", "{")], prepend=True
)

SCRIPT_CHARACTERS = "0123456789+-=()"
MATH_SCRIPTS = {
    "_": str.maketrans(SCRIPT_CHARACTERS + "aehijklmnoprstuvx", "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"),
    "^": str.maketrans(SCRIPT_CHARACTERS + "abcdefghijklmnoprstuvwxyz", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻ"),
}
MATH_SCRIPT_PATTERN = re.compile(
    r"(\\[a-zA-Z]+)?([_^])\s*(?:\{([a-z0-9+=()\-]+)\}|([a-z0-9+=()\-]))"
    r"|\\[a-zA-Z]+|\\[\s\S]"
)


def render_math_script(match):
    command, marker, group, character = match.groups()
    script = group or character
    if marker and all(ord(symbol) in MATH_SCRIPTS[marker] for symbol in script):
        # Separate TeX commands from Unicode script letters such as ᵢ.
        prefix = command + " " if command else ""
        return prefix + script.translate(MATH_SCRIPTS[marker])
    return match[0]


def render_math(source, *, display=False):
    source = source.strip()
    converter = LatexNodes2Text(MATH_CONTEXT, keep_braced_groups=True)

    def convert(expression):
        expression = MATH_SCRIPT_PATTERN.sub(render_math_script, expression)
        return converter.latex_to_text(
            rf"\({expression}\)", latex_context=MATH_PARSER_CONTEXT, tolerant_parsing=False
        ).strip()

    if display:
        # Preserve author-written equation continuations when each part parses on its own.
        parts = re.split(r"\n(?=[ \t]*=)", source)
        if len(parts) > 1:
            try:
                return "\n".join(convert(part) for part in parts)
            except LatexWalkerParseError:
                pass

    try:
        return convert(source) or source
    except LatexWalkerParseError:
        return source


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
        yield Text(render_math(self.text.plain, display=True), justify="center")


@lru_cache(maxsize=64)
def image_pixels(path, max_width):
    with Image.open(path) as image:
        oriented = ImageOps.exif_transpose(image)
        pixels = oriented.convert("RGBA")
        pixels.thumbnail((max_width, max_width), Image.Resampling.LANCZOS)
        return pixels


class SlideImage(ImageItem):
    @classmethod
    def create(cls, markdown, token):
        item = super().create(markdown, token)
        destination = Path(unquote(item.destination))
        item.path = None
        item.color_enabled = markdown.image_color_enabled
        if token.meta.get("standalone_image") and item.destination and not (
            destination.anchor or ":" in str(destination)
        ):
            item.path = markdown.image_directory / destination
        return item

    def __rich_console__(self, console, options):
        has_color = self.color_enabled or (console.color_system is not None and not console.no_color)
        if self.path is not None and has_color and options.max_width > 0:
            try:
                pixels = image_pixels(self.path, options.max_width)
            except (OSError, ValueError, Image.DecompressionBombError):
                pass
            else:
                drawing = Text()
                for y in range(0, pixels.height, 2):
                    if y:
                        drawing.append("\n")
                    for x in range(pixels.width):
                        r, g, b, alpha = pixels.getpixel((x, y))
                        top = Color.from_rgb(r, g, b) if alpha >= 128 else None
                        bottom = None
                        if y + 1 < pixels.height:
                            r, g, b, alpha = pixels.getpixel((x, y + 1))
                            if alpha >= 128:
                                bottom = Color.from_rgb(r, g, b)
                        if top is not None:
                            drawing.append("\u2580", Style(color=top, bgcolor=bottom))
                        elif bottom is not None:
                            drawing.append("\u2584", Style(color=bottom))
                        else:
                            drawing.append(" ")
                yield drawing
                return
        yield from super().__rich_console__(console, options)


class TerminalMarkdown(Markdown):
    elements = {
        **Markdown.elements,
        "fence": DiagramBlock,
        "math_block": MathBlock,
        "image": SlideImage,
    }

    def __init__(self, source, image_directory):
        super().__init__("")
        self.markup = source
        self.image_directory = image_directory
        self.image_color_enabled = False
        self.parsed = MARKDOWN_PARSER.parse(source)
        for previous, token in zip(self.parsed, self.parsed[1:]):
            children = token.children or ()
            if previous.type == "paragraph_open" and len(children) == 1:
                if children[0].type == "image":
                    children[0].meta["standalone_image"] = True
            for child in children:
                if child.type == "math_inline":
                    child.type = "text"
                    child.content = render_math(child.content)


def sections(source, *, image_directory=Path(".")):
    document = TerminalMarkdown(source, image_directory)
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
        self.documents = [copy(document) for document in documents]
        for document in self.documents:
            document.image_color_enabled = not self.no_color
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
        documents = list(sections(
            args.path.read_text(encoding="utf-8-sig"),
            image_directory=args.path.absolute().parent,
        ))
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
