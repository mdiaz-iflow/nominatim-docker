"""Prepare private address anchors and encode validated segments as OSM XML."""
import argparse
import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path
from xml.etree import ElementTree as ET


def key(value):
    value = unicodedata.normalize("NFC", value).lower().translate(str.maketrans("áéíóúü", "aeiouu"))
    return re.sub(r"[^\w]+|_", " ", value).strip()


def pilot_keys(path):
    if path is None:
        return set()
    result = set()
    with path.open(encoding="utf-8-sig") as source:
        for line in source:
            address = json.loads(line)["deliveryAddress"]["street"]
            first = re.split(r"\s*,\s*|\s+-\s+", address, maxsplit=1)[0].strip()
            match = re.fullmatch(r"(.+?)\s+(\d{1,6})", first)
            if not match:
                continue  # These rows are excluded from the distance benchmark.
            result.add((key(match[1]), int(match[2])))
    return result


def anchors(osm_path, output, holdout):
    omitted = 0
    count = 0
    with output.open("w", encoding="utf-8", newline="") as target, osm_path.open(encoding="utf-8") as source:
        writer = csv.writer(target)
        writer.writerow(("street", "street_key", "house", "city", "state", "postcode", "lon", "lat"))
        for line in source:
            if not line.startswith("<node "):
                continue
            node = ET.fromstring(line)
            tags = {tag.get("k"): tag.get("v") for tag in node}
            street = tags["addr:street"]
            number = int(tags["addr:housenumber"])
            if (key(street), number) in holdout:
                omitted += 1
                continue
            writer.writerow((street, key(street), number, tags["addr:city"], tags["addr:state"],
                             tags["addr:postcode"], node.get("lon"), node.get("lat")))
            count += 1
    print(json.dumps({"anchors": count, "excluded_holdout": omitted}))


def osm_id(*parts):
    data = json.dumps(parts, ensure_ascii=False, separators=(",", ":")).encode()
    return 8600000000000000 + int.from_bytes(hashlib.sha256(data).digest()[:6], "big")


def encode(segments_path, target):
    nodes = {}
    ways = {}
    with segments_path.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            segment_key = tuple(row[k] for k in ("osm_id", "street_key", "city", "state", "postcode", "low", "high"))
            way_id = osm_id("way", *segment_key)
            if way_id in ways:
                raise ValueError("Duplicate interpolation way ID")
            way = ET.Element("way", id=str(way_id), version="1")
            coordinates = json.loads(row["geometry"])["coordinates"]
            for position, (lon, lat) in enumerate(coordinates):
                node_id = osm_id("node", *segment_key, position)
                if node_id in nodes:
                    raise ValueError("Duplicate interpolation node ID")
                node = ET.Element("node", id=str(node_id), version="1", lon=str(lon), lat=str(lat))
                if position in (0, len(coordinates) - 1):
                    number = row["low"] if position == 0 else row["high"]
                    for label, value in {"street": row["street"], "housenumber": number,
                                         "city": row["city"], "state": row["state"],
                                         "postcode": row["postcode"], "country": "AR"}.items():
                        ET.SubElement(node, "tag", k=f"addr:{label}", v=value)
                nodes[node_id] = node
                ET.SubElement(way, "nd", ref=str(node_id))
            ET.SubElement(way, "tag", k="addr:interpolation", v="odd" if int(row["low"]) % 2 else "even")
            ET.SubElement(way, "tag", k="source", v="IFLOW_APPLOG_INTERPOLATION")
            ways[way_id] = way
    with target.open("w", encoding="utf-8", newline="\n") as result:
        result.write('<osm version="0.6" generator="IFLOW AppLog interpolation">\n')
        for objects in (nodes, ways):
            for object_id in sorted(objects):
                result.write(ET.tostring(objects[object_id], encoding="unicode") + "\n")
        result.write("</osm>\n")
    print(json.dumps({"segments": len(ways), "nodes": len(nodes)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    prepare = modes.add_parser("anchors")
    prepare.add_argument("input", type=Path)
    prepare.add_argument("output", type=Path)
    prepare.add_argument("--holdout", type=Path)
    export = modes.add_parser("encode")
    export.add_argument("input", type=Path)
    export.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.mode == "anchors":
        anchors(args.input, args.output, pilot_keys(args.holdout))
    else:
        encode(args.input, args.output)


if __name__ == "__main__":
    main()
