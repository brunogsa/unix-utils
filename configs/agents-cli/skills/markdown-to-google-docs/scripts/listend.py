#!/usr/bin/env python3
import json
import sys


def list_items(block):
    if block["t"] == "BulletList":
        return block["c"]
    if block["t"] == "OrderedList":
        return block["c"][1]
    return []


def style_last_paragraph(blocks):
    if not blocks:
        return
    last = blocks[-1]
    if last["t"] in {"Plain", "Para"}:
        # DOCX applies Compact to Plain even inside a
        # custom-style Div.
        paragraph = {"t": "Para", "c": last["c"]}
        attributes = ["", [], [["custom-style", "List End"]]]
        blocks[-1] = {"t": "Div", "c": [attributes, [paragraph]]}
        return
    subitems = list_items(last)
    if subitems:
        style_last_paragraph(subitems[-1])


def main():
    document = json.load(sys.stdin)
    for block in document["blocks"]:
        for item in list_items(block):
            style_last_paragraph(item)
    json.dump(document, sys.stdout)


if __name__ == "__main__":
    main()
