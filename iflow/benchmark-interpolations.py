"""Measure forward geocoding for held-out AppLog addresses with a unique reference."""
import argparse
import concurrent.futures
import json
import math
import re
import statistics
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
from xml.etree import ElementTree as ET

from prepare_interpolations import key


def load_holdout(pilot_path, osm_path):
    queries = {}
    with pilot_path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            request = json.loads(line)
            address = request["deliveryAddress"]
            street = re.split(r"\s*,\s*|\s+-\s+", address["street"], maxsplit=1)[0].strip()
            parsed = re.fullmatch(r"(.+?)\s+(\d{1,6})", street)
            if parsed:
                identity = (key(parsed[1]), int(parsed[2]), str(address["postalCode"]).strip())
                if identity not in queries:
                    queries[identity] = {"street": street, "coordinates": set()}
    with osm_path.open(encoding="utf-8") as stream:
        for line in stream:
            if not line.startswith("<node "):
                continue
            node = ET.fromstring(line)
            tags = {tag.get("k"): tag.get("v") for tag in node}
            identity = (key(tags["addr:street"]), int(tags["addr:housenumber"]), tags["addr:postcode"])
            if identity in queries:
                queries[identity]["coordinates"].add((float(node.get("lat")), float(node.get("lon"))))
    return [(identity, item["street"], next(iter(item["coordinates"])))
            for identity, item in sorted(queries.items()) if len(item["coordinates"]) == 1]


def distance(reference, candidate):
    a, b = map(math.radians, reference)
    x, y = map(math.radians, (float(candidate["lat"]), float(candidate["lon"])))
    value = math.sin((x-a)/2)**2 + math.cos(a)*math.cos(x)*math.sin((y-b)/2)**2
    return round(12742000 * math.asin(min(1, math.sqrt(value))), 2)


def lookup(base, row):
    (_, number, postcode), street, reference = row
    params = urlencode({"street": street, "postalcode": postcode, "countrycodes": "ar",
                        "format": "jsonv2", "addressdetails": 1, "limit": 1})
    try:
        with urlopen(f"{base.rstrip('/')}/search?{params}", timeout=20) as response:
            candidates = json.load(response)
        if not candidates:
            return {"found": False}
        candidate = candidates[0]
        address = candidate.get("address", {})
        private = candidate.get("osm_type") == "way" and 8600000000000000 <= int(candidate["osm_id"]) < 8881474976710656
        return {"found": True, "meters": distance(reference, candidate), "private_interpolation": private,
                "exact_number_and_cp": address.get("house_number") == str(number) and address.get("postcode") == postcode}
    except (OSError, ValueError, KeyError) as error:
        # Error strings can contain request arguments and must not leave the private run.
        return {"found": False, "error": type(error).__name__}


def summary(rows):
    errors = sorted(row["meters"] for row in rows if row["found"])
    return {"tested": len(rows), "request_errors": sum("error" in row for row in rows),
            "found": len(errors), "exact_number_and_cp": sum(row.get("exact_number_and_cp", False) for row in rows),
            "private_interpolation": sum(row.get("private_interpolation", False) for row in rows),
            "median_m": statistics.median(errors) if errors else None,
            "p90_m": errors[math.ceil(.9*len(errors))-1] if errors else None,
            "within_100m": sum(value <= 100 for value in errors),
            "over_500m": sum(value > 500 for value in errors)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("pilot", type=Path)
    parser.add_argument("points", type=Path)
    parser.add_argument("url")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    rows = load_holdout(args.pilot, args.points)
    if not rows:
        raise SystemExit("No pilot addresses have a unique coordinate reference")
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as workers:
        results = list(workers.map(lambda row: lookup(args.url, row), rows))
    totals = summary(results)
    args.output.write_text(json.dumps({"summary": totals, "results": results}), encoding="utf-8")
    print(json.dumps(totals))
    if totals["request_errors"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
