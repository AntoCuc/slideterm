import asyncio
import sys
from pathlib import Path

import pytest
from PIL import Image
from rich.console import Console
from textual.containers import VerticalScroll

from slideterm import SlideViewer, image_pixels, main, render_diagram, sections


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

Scripts $w_1$, $y_i$, $x^{n+1}$ and `$w_1$`.

$$
\frac{\gamma + \delta}{2}
$$

$$
x_{12}^2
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
    assert "Scripts w₁, yᵢ, xⁿ⁺¹ and $w_1$." in output
    assert "x₁₂²" in output
    assert r"Inline α and β, with \(\alpha\) as code." in output
    assert "(γ + δ)/(2)" in output
    assert "σ×2" in output.replace(" ", "")
    assert "$$" not in output


def test_multiline_equation_renders_operator_and_continuation():
    source = r"""$$
\operatorname{MSE} = \frac{1}{n}\sum_{i=1}^{n}\ell(y_i,\hat{y}_i)
= \frac{1}{n}\sum_{i=1}^{n}(y_i-\hat{y}_i)^2
$$
"""
    slide, = sections(source)
    console = Console(width=100)
    with console.capture() as capture:
        console.print(slide)

    lines = [line.strip() for line in capture.get().splitlines() if line.strip()]
    first, continuation = lines
    assert first.startswith("MSE = (1)/(n)")
    assert "∑ᵢ₌₁ⁿ" in first
    assert continuation.startswith("= (1)/(n)")
    assert continuation.endswith(")²")


def test_slide_image_uses_deck_directory_and_renders_colors(tmp_path, monkeypatch):
    monkeypatch.delenv("NO_COLOR", raising=False)
    image_path = tmp_path / "example image.png"
    image = Image.new("RGB", (1, 2), "red")
    image.putpixel((0, 1), (0, 0, 255))
    image.save(image_path)

    slide, = sections("![Training workflow](example%20image.png)", image_directory=tmp_path)
    console = Console(width=80, force_terminal=True, color_system="truecolor")
    segments = list(console.render(slide))
    cell, = [segment for segment in segments if "\u2580" in segment.text]
    assert cell.style.color.triplet == (255, 0, 0)
    assert cell.style.bgcolor.triplet == (0, 0, 255)

    async def check_fullscreen():
        app = SlideViewer([slide], tmp_path / "deck.md")
        async with app.run_test(size=(80, 15)) as pilot:
            await pilot.pause()
            screenshot = app.export_screenshot().lower()
            assert "#ff0000" in screenshot
            assert "#0000ff" in screenshot

    asyncio.run(check_fullscreen())


def test_wide_terminal_keeps_more_image_detail(tmp_path):
    path = tmp_path / "wide.png"
    Image.new("RGB", (320, 180), "red").save(path)

    assert image_pixels(path, 80).size == (80, 45)
    assert image_pixels(path, 160).size == (160, 90)


def test_missing_image_keeps_alt_text(tmp_path):
    slide, = sections("![Missing diagram](missing.png)", image_directory=tmp_path)
    console = Console(width=80, force_terminal=True, color_system="truecolor")
    with console.capture() as capture:
        console.print(slide)

    assert "Missing diagram" in capture.get()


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
