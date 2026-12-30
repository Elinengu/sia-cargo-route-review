"""Download the DOT summary tables and BTS T-100 extracts. Keep raw files local."""

import argparse
import csv
import re
import subprocess
import tempfile
import zipfile
from pathlib import Path
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/raw"
TABLES = {
    "departures": ("innc-gbgc", 289055),
    "freight": ("u4sg-r5vg", 141396),
    "seats": ("bpdu-tujd", 226608),
    "passengers": ("xgub-n9bw", 218310),
}
T100 = "https://www.transtats.bts.gov/DL_SelectFields.aspx?gnoyr_VQ=FJE&QO_fu146_anzr=Nv4%20Pn44vr45"
MEMBER = "T_T100I_SEGMENT_ALL_CARRIER.csv"
FIELDS = (
    "DEPARTURES_PERFORMED PAYLOAD SEATS PASSENGERS FREIGHT MAIL UNIQUE_CARRIER "
    "AIRLINE_ID CARRIER ORIGIN DEST AIRCRAFT_TYPE AIRCRAFT_CONFIG YEAR MONTH CLASS"
).split()


def curl(*args, body=None):
    return subprocess.run(
        [
            "curl",
            "-fsSL",
            "--compressed",
            "--retry-all-errors",
            "--retry",
            "4",
            "--retry-delay",
            "4",
            "--max-time",
            "240",
            *args,
        ],
        input=body,
        stdout=subprocess.PIPE,
        check=True,
    ).stdout


def summary_file(table_id, expected, path):
    query = urlencode(
        {"$where": "year >= 2019 AND (year < 2026 OR (year = 2026 AND month <= 6))", "$limit": 500000}
    )
    curl(f"https://data.transportation.gov/resource/{table_id}.csv?{query}", "-o", str(path))
    with path.open(newline="") as stream:
        count = sum(1 for _ in csv.reader(stream)) - 1
    if count != expected:
        raise ValueError(f"{table_id}: expected {expected} rows, received {count}. Check for revisions.")


def segment_file(year, path):
    # Submit the public TranStats field-selection form with its current hidden fields.
    cookie = str(path.with_suffix(".cookies"))
    page = curl("-c", cookie, T100).decode()
    form = dict(re.findall(r'type="hidden" name="(__\w+)"[^>]*value="([^"]*)"', page))
    if "__VIEWSTATE" not in form:
        raise ValueError("TranStats form unavailable. See README for manual download steps.")
    form.update(cboGeography="All", cboYear=year, cboPeriod="All", btnDownload="Download")
    form.update(dict.fromkeys(FIELDS, "on"))
    curl(
        "-b",
        cookie,
        "-e",
        T100,
        "--data-binary",
        "@-",
        T100,
        "-o",
        str(path),
        body=urlencode(form).encode(),
    )
    with zipfile.ZipFile(path) as archive, archive.open(MEMBER) as stream:
        if stream.readline().decode().strip().split(",") != FIELDS or archive.testzip():
            raise ValueError(f"Unexpected T-100 archive for {year}")


def download(refresh=False, summary_only=False, destination=RAW):
    destination.mkdir(parents=True, exist_ok=True)
    files = [(f"us_{code}.csv", summary_file, (code, n)) for code, n in TABLES.values()]
    if not summary_only:
        files.extend((f"t100_{y}.zip", segment_file, (y,)) for y in range(2024, 2027))
    with tempfile.TemporaryDirectory(dir=destination) as tmp:
        for name, fetch, args in files:
            output = destination / name
            if output.exists() and not refresh:
                continue
            print(f"Fetching {name}", flush=True)
            part = Path(tmp) / name
            fetch(*args, part)
            part.replace(output)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--refresh", action="store_true", help="Replace existing inputs after validation."
    )
    parser.add_argument("--summary-only", action="store_true", help="Skip the optional T-100 extracts.")
    download(**vars(parser.parse_args()))
