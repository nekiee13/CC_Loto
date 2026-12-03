"""Check D-04 visual pilot content against the extracted Mermaid IR."""

import argparse
from html.parser import HTMLParser
import json
from pathlib import Path
import xml.etree.ElementTree as ET


class EdgeParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.edges: list[tuple[str, str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "li" and "link" in (attributes.get("class") or "").split():
            self.edges.append((attributes["data-source"], attributes["data-target"]))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("ir", type=Path)
    parser.add_argument("svg", type=Path)
    parser.add_argument("html", type=Path)
    args = parser.parse_args()

    diagram = json.loads(args.ir.read_text(encoding="utf-8"))["diagrams"][0]
    expected_nodes = {node["id"] for node in diagram["nodes"]} - {"Product"}
    expected_edges = {(edge["source"], edge["target"]) for edge in diagram["edges"]}
    assert len(expected_nodes) == 7 and len(expected_edges) == 13

    root = ET.parse(args.svg).getroot()
    pele_nodes = {
        element.get("data-id") for element in root.iter()
        if "pele-node" in element.get("class", "").split()
    }
    pele_edges = [
        tuple(element.get("data-id", "").split("_")[1:3])
        for element in root.iter()
        if "pele-edge" in element.get("class", "").split()
    ]
    assert pele_nodes == expected_nodes, (pele_nodes, expected_nodes)
    assert len(pele_edges) == 13 and set(pele_edges) == expected_edges, pele_edges

    markup = args.html.read_text(encoding="utf-8")
    editorial = EdgeParser()
    editorial.feed(markup)
    assert len(editorial.edges) == 13 and set(editorial.edges) == expected_edges
    for node in diagram["nodes"]:
        if node["id"] != "Product":
            assert node["label"] in markup, node
    print("D-04 visual pilot: 7/7 components and 13/13 distinct import links in both outputs")


if __name__ == "__main__":
    main()
