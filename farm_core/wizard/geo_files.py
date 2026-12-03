"""Readers for field exports of the German area aid application (Agrarantrag).

No external packages: the ESRI shapefile (.shp polygons + .dbf attributes,
usually zipped with .prj/.cpg), GeoJSON and CSV/Excel tables are read here.
Each reader returns a list of ``Feature(row, properties, rings, crs)`` where
``rings`` are lists of (x, y) in the file's coordinate system."""
import io
import json
import math
import re
import struct
import zipfile
from collections import namedtuple

Feature = namedtuple("Feature", "row properties rings crs")

MAX_UNZIPPED = 200 * 1024 * 1024     # guard against zip bombs


class GeoFileError(ValueError):
    pass


# ---------------------------------------------------------------------- geometry
def signed_area(ring):
    """Shoelace formula; positive for counter-clockwise rings."""
    total = 0.0
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        total += x1 * y2 - x2 * y1
    return total / 2.0


def is_geographic(rings, crs):
    if crs:
        text = crs.upper()
        if text.startswith("PROJCS") or "UTM" in text or "GAUSS" in text or re.search(r"EPSG:+(25832|25833|3044|"
                                                                                     r"3045|31466|31467|31468|"
                                                                                     r"31469|5650|4647)\b", text):
            return False
        if text.startswith("GEOGCS") or "4326" in text or "CRS84" in text or "4258" in text:
            return True
    points = [p for ring in rings for p in ring]
    return bool(points) and all(-180 <= x <= 180 and -90 <= y <= 90 for x, y in points)


def validate_rings(rings):
    """Reject malformed polygon rings before area calculations or GeoJSON output."""
    if not rings:
        raise GeoFileError("polygon has no rings")
    for index, ring in enumerate(rings, start=1):
        if len(ring) < 3:
            raise GeoFileError("ring %s has fewer than three points" % index)
        if len(set(ring)) < 3:
            raise GeoFileError("ring %s has fewer than three distinct points" % index)
        for point in ring:
            if len(point) != 2 or not all(math.isfinite(value) for value in point):
                raise GeoFileError("ring %s contains invalid coordinates" % index)
        if any(ring[i] == ring[(i + 1) % len(ring)] for i in range(len(ring))):
            raise GeoFileError("ring %s contains consecutive duplicate points" % index)
        if abs(signed_area(ring)) <= 1e-12:
            raise GeoFileError("ring %s has zero area" % index)
    return rings


def area_ha(rings, crs):
    """Area in ha of the rings (holes have the opposite orientation to their outer ring).
    Returns (area, approximate) - approximate when the coordinates are lon/lat."""
    if not rings:
        return 0.0, False
    validate_rings(rings)
    approx = is_geographic(rings, crs)
    if approx:
        lat0 = sum(y for ring in rings for _x, y in ring) / sum(len(r) for r in rings)
        kx = 111320.0 * math.cos(math.radians(lat0))
        rings = [[(x * kx, y * 110574.0) for x, y in ring] for ring in rings]
    return abs(sum(signed_area(r) for r in rings)) / 10000.0, approx


def to_geojson(rings):
    """Rings as GeoJSON MultiPolygon: each outer ring starts a polygon, holes follow it.
    The outer ring is the one with the larger orientation sign of the first ring."""
    if not rings:
        return False
    validate_rings(rings)
    outer_sign = math.copysign(1, signed_area(rings[0]) or 1)
    polygons = []
    for ring in rings:
        coords = [[round(x, 7), round(y, 7)] for x, y in ring]
        if coords and coords[0] != coords[-1]:
            coords.append(coords[0])
        if not polygons or math.copysign(1, signed_area(ring) or outer_sign) == outer_sign:
            polygons.append([coords])
        else:
            polygons[-1].append(coords)
    return json.dumps({"type": "MultiPolygon", "coordinates": polygons}, separators=(",", ":"))


# ---------------------------------------------------------------------- shapefile
def _read_shp(data):
    if len(data) < 100 or struct.unpack(">i", data[:4])[0] != 9994:
        raise GeoFileError("not a shapefile (.shp)")
    declared_size = struct.unpack(">i", data[24:28])[0] * 2
    if declared_size < 100 or declared_size > len(data):
        raise GeoFileError("shapefile header has an invalid file length")
    shapes = []
    pos = 100
    while pos < declared_size:
        if pos + 8 > declared_size:
            raise GeoFileError("truncated shapefile record header")
        _num, length = struct.unpack(">ii", data[pos:pos + 8])
        if length < 2 or pos + 8 + length * 2 > declared_size:
            raise GeoFileError("shapefile record has an invalid length")
        content = data[pos + 8:pos + 8 + length * 2]
        pos += 8 + length * 2
        shape_type = struct.unpack("<i", content[:4])[0]
        if shape_type == 0:
            shapes.append([])
            continue
        if shape_type not in (5, 15, 25):
            raise GeoFileError("shape type %s is not a polygon" % shape_type)
        if len(content) < 44:
            raise GeoFileError("truncated polygon record")
        num_parts, num_points = struct.unpack("<ii", content[36:44])
        if num_parts < 1 or num_points < 4:
            raise GeoFileError("polygon record has no complete rings")
        start = 44 + 4 * num_parts
        expected_size = start + 16 * num_points
        if expected_size != len(content):
            raise GeoFileError("polygon record has an inconsistent point count")
        parts = list(struct.unpack("<%di" % num_parts, content[44:start]))
        if parts[0] != 0 or any(a >= b for a, b in zip(parts, parts[1:])) or parts[-1] >= num_points:
            raise GeoFileError("polygon record has invalid ring offsets")
        flat = struct.unpack("<%dd" % (2 * num_points), content[start:])
        points = list(zip(flat[0::2], flat[1::2]))
        rings = []
        for i, first in enumerate(parts):
            last = parts[i + 1] if i + 1 < len(parts) else num_points
            ring = points[first:last]
            if len(ring) > 1 and ring[0] == ring[-1]:
                ring = ring[:-1]
            if len(ring) < 3:
                raise GeoFileError("polygon record contains a ring with fewer than three points")
            rings.append(ring)
        validate_rings(rings)
        shapes.append(rings)
    return shapes


_LDID = {0x01: "cp437", 0x02: "cp850", 0x03: "cp1252", 0x57: "cp1252", 0x58: "cp1252", 0x26: "cp866"}


def _codec(cpg, ldid):
    if cpg:
        name = cpg.strip().lower().replace("iso-", "iso").replace("iso8859", "iso8859-")
        if name.isdigit():
            name = "cp%s" % name
        try:
            "".encode(name)
            return name
        except LookupError:
            pass
    return _LDID.get(ldid)


def _read_dbf(data, cpg=None):
    if len(data) < 32:
        raise GeoFileError("not a dBASE file (.dbf)")
    count, header_len, record_len = struct.unpack("<IHH", data[4:12])
    codec = _codec(cpg, data[29])
    fields = []
    pos = 32
    while pos + 32 <= header_len and data[pos] != 0x0D:
        name = data[pos:pos + 11].split(b"\x00")[0].decode("ascii", "replace").strip()
        fields.append((name, chr(data[pos + 11]), data[pos + 16], data[pos + 17]))
        pos += 32

    def text(raw):
        raw = raw.rstrip(b" \x00")
        if codec:
            return raw.decode(codec, "replace")
        try:
            return raw.decode("utf-8")
        except UnicodeDecodeError:
            return raw.decode("cp1252", "replace")

    records = []
    pos = header_len
    for _i in range(count):
        rec = data[pos:pos + record_len]
        pos += record_len
        if len(rec) < record_len:
            break
        if rec[:1] == b"*":
            records.append(None)          # deleted; keep the index in step with the .shp
            continue
        values, offset = {}, 1
        for name, kind, length, decimals in fields:
            raw = rec[offset:offset + length]
            offset += length
            value = text(raw).strip()
            if kind in "NF" and value:
                try:
                    value = float(value) if (decimals or "." in value) else int(value)
                except ValueError:
                    pass
            elif kind == "L":
                value = value[:1].upper() in ("Y", "T", "J") if value else None
            values[name] = value
        records.append(values)
    return records


def read_shapefile_zip(data):
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise GeoFileError("the ZIP file cannot be read") from exc
    if sum(i.file_size for i in archive.infolist()) > MAX_UNZIPPED:
        raise GeoFileError("the ZIP file is too large")
    by_ext = {}
    for info in archive.infolist():
        name = info.filename.lower()
        if info.is_dir() or "__macosx" in name:
            continue
        stem, _dot, ext = name.rpartition(".")
        by_ext.setdefault(stem, {})[ext] = info
    layers = [stem for stem, parts in by_ext.items() if "shp" in parts and "dbf" in parts]
    if not layers:
        raise GeoFileError("the ZIP file contains no shapefile (.shp with .dbf)")
    if len(layers) > 1:
        raise GeoFileError("the ZIP file contains several shapefiles: %s" % ", ".join(sorted(layers)))
    parts = by_ext[layers[0]]
    read = lambda ext: archive.read(parts[ext]) if ext in parts else None  # noqa: E731
    cpg = read("cpg")
    prj = read("prj")
    crs = prj.decode("latin-1").strip() if prj else ""
    return _combine(_read_shp(read("shp")), _read_dbf(read("dbf"), cpg.decode("latin-1") if cpg else None), crs)


def read_dbf(data):
    return [Feature(i + 1, rec, [], "") for i, rec in enumerate(_read_dbf(data)) if rec is not None]


def _combine(shapes, records, crs):
    out = []
    for i, rec in enumerate(records):
        if rec is None:
            continue
        out.append(Feature(i + 1, rec, shapes[i] if i < len(shapes) else [], crs))
    return out


# ---------------------------------------------------------------------- GeoJSON
def read_geojson(data):
    try:
        doc = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise GeoFileError("not a GeoJSON file") from exc
    features = doc.get("features") if doc.get("type") == "FeatureCollection" else [doc]
    crs = ((doc.get("crs") or {}).get("properties") or {}).get("name", "") or "EPSG:4326"
    out = []
    for i, feat in enumerate(features or []):
        geom = feat.get("geometry") or {}
        if geom.get("type") == "Polygon":
            polygons = [geom.get("coordinates") or []]
        elif geom.get("type") == "MultiPolygon":
            polygons = geom.get("coordinates") or []
        else:
            raise GeoFileError("feature %s has unsupported geometry type %s" %
                               (i + 1, geom.get("type") or "null"))
        rings = []
        for poly in polygons:
            for j, ring in enumerate(poly):
                try:
                    pts = [(float(p[0]), float(p[1])) for p in ring]
                except (TypeError, ValueError, IndexError) as exc:
                    raise GeoFileError("feature %s contains invalid coordinates" % (i + 1)) from exc
                if len(pts) > 1 and pts[0] == pts[-1]:
                    pts = pts[:-1]
                # GeoJSON: outer counter-clockwise, holes clockwise - normalise for area()
                if (signed_area(pts) > 0) != (j == 0):
                    pts.reverse()
                rings.append(pts)
        if rings:
            validate_rings(rings)
        out.append(Feature(i + 1, feat.get("properties") or {}, rings, crs))
    return out
