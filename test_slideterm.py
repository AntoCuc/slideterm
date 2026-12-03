import asyncio
import sys
from pathlib import Path

import pytest
from rich.console import Console
from textual.containers import VerticalScroll

from slideterm import SlideViewer, main, render_diagram, sections


@pytest.mark.parametrize(
    ("source", "count"),
    [
        ("# First\n\n---\n\n# Second", 2),
        ("Title\n---\n\nBody", 1),
        ("```text\n---\n```", 1),
        ("| A | B |\n| --- | --- |\n| 1 | 2 |", 1),
        ("---\n\n---\n", 0),
    ],
)
def test_section_boundaries(source, count):
    assert len(list(sections(source))) == count


@pytest.mark.parametrize(
    "source",
    [
        "flowchart LR\nA[Client] --> B[Server]",
        "sequenceDiagram\nparticipant A as Client\nparticipant B as Server\nA->>B: Request",
    ],
)
def test_mermaid_renders(source):
    drawing = render_diagram(source)
    assert "Client" in drawing
    assert "Server" in drawing
    assert "─" in drawing


def test_missing_path_suggests_help(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["slideterm.py"])

    with pytest.raises(SystemExit) as exit_info:
        main()

    assert exit_info.value.code == 2
    output = capsys.readouterr().err
    assert "usage:" in output
    assert "a Markdown file is required" in output
    assert "python slideterm.py --help" in output


def test_invalid_diagram_shows_source():
    slide, = sections("```mermaid\nunrecognizedDiagram\n???\n```")
    console = Console(width=80)

    with console.capture() as capture:
        console.print(slide)

    output = capture.get()
    assert "This Mermaid diagram could not be rendered." in output
    assert "unrecognizedDiagram" in output


def test_math_renders_inline_and_display_without_changing_code():
    source = r"""Inline $\alpha$ and \(\beta\), with `\(\alpha\)` as code.

$$
\frac{\gamma + \delta}{2}
$$

\[
\sigma \times 2
\]
"""
    slide, = sections(source)
    console = Console(width=80)
    with console.capture() as capture:
        console.print(slide)

    output = capture.get()
    assert r"Inline α and β, with \(\alpha\) as code." in output
    assert "(γ + δ)/(2)" in output
    assert "σ×2" in output.replace(" ", "")
    assert "$$" not in output


def test_slide_navigation_resets_scroll():
    async def check_navigation():
        source = "# First\n\n" + "Lorem ipsum.\n\n" * 30 + "---\n\n# Second"
        app = SlideViewer(list(sections(source)), Path("example.md"))

        async with app.run_test(size=(80, 15)) as pilot:
            viewport = app.query_one(VerticalScroll)
            brand = app.query_one("#slide-brand")
            assert brand.region.y == 0
            assert brand.region.right == 79
            assert "SlideTerm" in app.export_screenshot()
            assert viewport.max_scroll_y > 0
            viewport.scroll_end(animate=False, immediate=True)
            assert viewport.scroll_y > 0

            await pilot.press("enter")
            assert app.index == 1
            assert viewport.scroll_y == 0

            await pilot.press("p")
            assert app.index == 0
            assert viewport.scroll_y == 0

    asyncio.run(check_navigation())
