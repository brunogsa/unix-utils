import importlib.util
from pathlib import Path


FENCE_PARSER = Path(__file__).resolve().parents[3] / "scripts" / "parse-fences.py"
FENCE_SPEC = importlib.util.spec_from_file_location("parse_fences", FENCE_PARSER)
FENCES = importlib.util.module_from_spec(FENCE_SPEC)
FENCE_SPEC.loader.exec_module(FENCES)


def mermaid_blocks(text, path, *, allow_unclosed=False):
    if Path(path).suffix.lower() == ".mmd":
        return [{"path": str(path), "line": 1, "source": text}]

    blocks = []
    fence_state = (False, "", 0)
    opening_line = None
    diagram_lines = []
    for line_number, line in enumerate(text.splitlines(keepends=True), start=1):
        fence_text = line.lstrip(" \t")
        was_inside = fence_state[0]
        fence_state = FENCES.toggle_fence(fence_text, *fence_state)
        is_inside, _, marker_length = fence_state

        if is_inside and not was_inside and fence_text[marker_length:].strip() == "mermaid":
            opening_line = line_number
        elif opening_line is not None and is_inside:
            diagram_lines.append(line)
        elif opening_line is not None:
            blocks.append({"path": str(path), "line": opening_line, "source": "".join(diagram_lines)})
            opening_line = None
            diagram_lines = []

    if opening_line is not None and not allow_unclosed:
        raise ValueError(f"{path}:{opening_line}: unclosed Mermaid fence")
    return blocks
