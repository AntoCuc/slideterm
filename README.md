# SlideTerm

SlideTerm opens a Markdown file as full-screen slides in your terminal. It renders headings, tables, highlighted code, Mermaid diagrams, and MathJax-style equations. Once the Python dependencies are installed, it works offline.

![SlideTerm screenshot](screenshot.jpeg "SlideTerm TTY-based user interface")

## Inspiration

SlideTerm was inspired by the terminal-style slides that **Guilherme Dalla Rosa** used in his talk **The Reliability Harness for AI Agents on AWS** at **AI & Cloud London, December 2026**.

## Install and run

These instructions assume Python is already installed and available as `python` in your terminal.

From the directory containing `slideterm.py`, install the dependencies.

```sh
python -m pip install -r requirements.txt
```

Open your own UTF-8 Markdown file or print it all at once.

```sh
python slideterm.py "path/to/document.md"
python slideterm.py --all "path/to/document.md"
```

Run `python slideterm.py --help` for the command reference. The viewer requires a Markdown file path.

## Write and navigate slides

Put `---` on its own line after a blank line to start a new slide. Use fenced `mermaid` code blocks for diagrams. If a diagram fails to render, the viewer shows its source.

| Key | Action |
| --- | --- |
| Enter or N | Advance, or finish on the last slide |
| P | Go back one slide |
| Up / Down or Page Up / Page Down | Scroll within a slide |
| Q | Quit |

### Equations

Use `$...$` or `\(...\)` for inline equations. For a centred display equation, put `$$` on separate opening and closing lines, or use `\[` and `\]`. Leave a blank line before a display equation.

```markdown
The prediction is $\hat{y} = \beta_0 + \beta_1 x$.

$$
\alpha + \beta = \gamma
$$
```

SlideTerm converts TeX to Unicode text in Python. Layout and macro support are limited compared with browser-based MathJax. Escape literal dollar signs with `\$`, or use code spans and fences to show TeX source.

### Images

Put a Markdown image on its own line, with blank lines around it.

~~~markdown
![Training workflow](images/workflow.png)
~~~

SlideTerm resolves the path from the Markdown file's directory. It displays local raster images such as PNG and JPEG as coloured terminal cells, scaled to the available width. Widen the terminal or reduce its font size to give screenshots more cells and improve detail. Small text inside an image may still be difficult to read. Remote URLs, unsupported or missing files, and output without colour use the image's text placeholder.

## Tests

Run the suite from the project directory after installing the requirements.

```sh
python -m pytest
```

The suite covers section boundaries, Mermaid rendering and fallback, inline and display equations, slide navigation, and CLI usage.

## Licence

The project carries [CC0 1.0 Universal](./LICENSE). Dependencies retain their own licences.
