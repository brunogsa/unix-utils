#!/usr/bin/env python3
import json
import re
import sys

QUOTES = {"SingleQuote": ("‘", "’"), "DoubleQuote": ("“", "”")}
ASCII_WHITESPACE = re.compile(r"[ \t\r\n\f\v]+")


def label_text(node):
    if isinstance(node, list):
        return "".join(map(label_text, node))
    if isinstance(node, dict):
        return inline_text(node)
    return ""


def inline_text(node):
    kind = node["t"]
    content = node.get("c")
    if kind == "Str":
        return content
    if kind in {"Code", "Math"}:
        return content[1]
    if kind in {"Space", "SoftBreak", "LineBreak"}:
        return " "
    if kind == "RawInline":
        return " " if content[0] == "html" and content[1].startswith("<br") else ""
    if kind == "Note":
        return ""
    if kind == "Cite":
        return label_text(content[1])
    if kind == "Quoted":
        opening, closing = QUOTES[content[0]["t"]]
        return opening + label_text(content[1]) + closing
    return label_text(content)


def label_inlines(label):
    # Pandoc treats an escaped space as nonbreaking even in a
    # plain label.
    words = ASCII_WHITESPACE.split(f"{label}:".lstrip(" \t\r\n\f\v"))
    inlines = []
    for word in words:
        inlines.extend([{"t": "Str", "c": word}, {"t": "Space"}])
    return inlines


def label_cell(blocks, label):
    if not label:
        return blocks
    prefix = label_inlines(label)
    first, *remaining = blocks
    if first["t"] in {"Plain", "Para"}:
        return [{"t": first["t"], "c": prefix + first["c"]}, *remaining]
    return [{"t": "Plain", "c": prefix}, *blocks]


def row_item(row, labels):
    _, cells = row
    if not cells:
        return []
    item = list(cells[0][4])
    subitems = [
        label_cell(cell[4], labels[index] if index < len(labels) else "")
        for index, cell in enumerate(cells[1:], start=1)
        if cell[4]
    ]
    if subitems:
        item.append({"t": "BulletList", "c": subitems})
    return item


def refuse_merged_cells(rows):
    for _, cells in rows:
        for _, _, row_span, column_span, _ in cells:
            if row_span > 1 or column_span > 1:
                raise ValueError(
                    "a table has merged cells; split them, since each cell "
                    "becomes one labelled bullet"
                )


def table_blocks(table):
    _, (_, caption), _, (_, headers), bodies, _ = table["c"]
    rows = [row for _, _, _, body_rows in bodies for row in body_rows]
    refuse_merged_cells(headers + rows)
    labels = [label_text(cell[4]) for cell in headers[-1][1]] if headers else []
    blocks = [
        dict(block, t="Para") if block["t"] == "Plain" else block
        for block in caption
    ]
    if rows:
        blocks.append({"t": "BulletList", "c": [row_item(row, labels) for row in rows]})
    return blocks


def replace_tables(node):
    if isinstance(node, list):
        return replace_tables_in_list(node)
    if not isinstance(node, dict):
        return node
    updated = node
    for key, child in node.items():
        replacement = replace_tables(child)
        if replacement is child:
            continue
        if updated is node:
            updated = node.copy()
        updated[key] = replacement
    return updated


def replace_tables_in_list(nodes):
    updated = None
    for index, child in enumerate(nodes):
        replacement = replace_tables(child)
        is_table = isinstance(replacement, dict) and replacement.get("t") == "Table"
        if updated is None and (is_table or replacement is not child):
            updated = nodes[:index]
        if updated is None:
            continue
        if is_table:
            updated.extend(table_blocks(replacement))
        else:
            updated.append(replacement)
    return nodes if updated is None else updated


def main():
    try:
        document = replace_tables(json.load(sys.stdin))
    except ValueError as error:
        sys.exit(f"tablebullets.py: {error}")
    json.dump(document, sys.stdout)


if __name__ == "__main__":
    main()
