"""Stage 0: build the corpus: find open-access hippocampus and memory papers on PMC, then download them.

A rebuild of scripts/collect_corpus.py (first commit 86df20e), for understanding the workflow.
Two phases, with a human check in between:

    python workflow_RAG/step1_collect.py search     # PMC search -> workflow_RAG/data/candidates.csv
    (open the CSV, set keep=no on rows you don't want)
    python workflow_RAG/step1_collect.py download   # keep=yes rows -> workflow_RAG/data/raw/PMCxxxx.pdf

Where the data comes from:
  - the search: NCBI E-utilities, the public API behind PubMed Central's search box;
  - the files: PMC's Open Access bucket on AWS S3, where every open-access article has a small
    metadata JSON (title, citation, licence, link to its PDF, the PDF's MD5 checksum) and the PDF.

Everything is written under workflow_RAG/data/, so the project's real catalog (data/candidates.csv,
with its 52 kept papers) and PDFs (data/raw/) are never overwritten.
"""
import argparse                     # the "search" / "download" sub-commands
import csv                          # candidates.csv: one row per paper
import hashlib                      # MD5 of a downloaded PDF, compared with PMC's checksum
import re                           # pulling the metadata file names out of S3's XML listing
from pathlib import Path

import requests                     # every HTTP call: E-utilities and S3

HERE = Path(__file__).parent
CANDIDATES_CSV = HERE / "data" / "candidates.csv"   # phase 1 writes it, you edit it, phase 2 reads it
RAW_DIR = HERE / "data" / "raw"                     # downloaded PDFs, named <pmcid>.pdf

ESEARCH_URL = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"   # PMC search API
BUCKET_URL = "https://pmc-oa-opendata.s3.amazonaws.com"                     # PMC open-access files

# [title]: both words must be in the title, so the paper is *about* hippocampus and memory;
# "open access"[filter]: only papers whose licence allows processing and quoting;
# NOT review[title]: primary research, so answers rest on findings, not summaries of them
QUERY = 'hippocampus[title] AND memory[title] AND "open access"[filter] NOT review[title]'
N_HITS = 70        # how many search results to consider (the original run gave 66 usable candidates)
TIMEOUT = 30       # seconds per HTTP call

CSV_FIELDS = ["keep", "pmcid", "title", "citation", "license", "pdf_url", "pdf_md5"]


def search_pmc(query: str, n: int) -> list[str]:
    """Asks PubMed Central's search for the query and returns up to n PMC ids, most relevant first.

    One GET to NCBI E-utilities' esearch with:
      db=pmc            search PubMed Central (full-text articles), not PubMed (abstracts only);
      term=query        the search, in PubMed's syntax ([title] = in the title, [filter] = a facet);
      retmax=n          how many ids to return;
      sort=relevance    best matches first, so taking the first n keeps the most on-topic ones;
      retmode=json      a JSON reply instead of XML.
    The reply looks like {"esearchresult": {"count": "312", "idlist": ["3854211", "9011342", ...]}}:
    the ids come without the "PMC" prefix, so it is added.

    No API key is needed (NCBI allows 3 requests a second without one; this is a single request).

    Args: query, e.g. QUERY; n, e.g. 70.
    Returns: e.g. ["PMC3854211", "PMC9011342", ...], at most n.
    Raises: requests.HTTPError on a non-200 answer; requests.RequestException on a network error
      or after TIMEOUT seconds.
    """
    response = requests.get(
        ESEARCH_URL,
        params={"db": "pmc", "term": query, "retmax": n, "sort": "relevance", "retmode": "json"},
        timeout=TIMEOUT,
    )
    response.raise_for_status()
    return ["PMC" + uid for uid in response.json()["esearchresult"]["idlist"]]


def fetch_metadata(pmcid: str) -> dict | None:
    """Gets an article's metadata from PMC's open-access bucket on S3; None if it isn't there.

    Every open-access article has a small JSON file in the bucket, one per version:
      metadata/PMC3854211.1.json, metadata/PMC3854211.2.json, ...
    Steps:
      1. List the bucket's keys starting with "metadata/<pmcid>." (S3's list-objects-v2 API,
         ?list-type=2&prefix=...). The trailing "." matters: without it, PMC3854211 would also
         match PMC38542110. The listing is XML; the file names sit in <Key>...</Key>.
      2. No key: the article is not in the open-access bucket (not open access, or not yet
         processed) -> None, and the caller skips it.
      3. Take the highest version number (the "2" in PMC3854211.2.json): the latest correction.
      4. Download that JSON and return it.

    Args: pmcid, e.g. "PMC3854211".
    Returns: the metadata dict, e.g. {"title": "Resistance exercise improves hippocampus-dependent
      memory", "citation": "Braz J Med Biol Res. 2012 ...", "license_code": "CC BY-NC",
      "is_retracted": False, "pdf_url": "s3://pmc-oa-opendata/PMC3854211.1/PMC3854211.1.pdf?md5=27eb...",
      ...}; or None.
    Raises: requests.HTTPError or requests.RequestException, as search_pmc.
    """
    listing = requests.get(
        BUCKET_URL,
        params={"list-type": "2", "prefix": f"metadata/{pmcid}."},
        timeout=TIMEOUT,
    )
    listing.raise_for_status()
    keys = re.findall(r"<Key>(metadata/[^<]+\.json)</Key>", listing.text)
    if not keys:
        return None
    latest = max(keys, key=lambda k: int(k.rsplit(".", 2)[1]))   # "metadata/PMC3854211.2.json" -> 2
    response = requests.get(f"{BUCKET_URL}/{latest}", timeout=TIMEOUT)
    response.raise_for_status()
    return response.json()


def s3_to_https(s3_url: str) -> tuple[str, str | None]:
    """Turns the metadata's S3 address into a normal download link, and pulls out the PDF's MD5.

    The metadata gives the PDF as an s3:// address with the checksum appended:
      s3://pmc-oa-opendata/PMC3854211.1/PMC3854211.1.pdf?md5=27ebd3294b4b153fb0b6bd6f14dafd47
    Steps:
      1. Drop "s3://pmc-oa-opendata/" -> "PMC3854211.1/PMC3854211.1.pdf?md5=27eb...".
      2. Split once on "?md5=" -> the file path, and the checksum (or "" if there is none).
      3. Put the path after BUCKET_URL: the same file over plain HTTPS, which requests can
         download without any AWS tools or account (the bucket is public).

    Args: s3_url, as in the metadata's "pdf_url".
    Returns: e.g. ("https://pmc-oa-opendata.s3.amazonaws.com/PMC3854211.1/PMC3854211.1.pdf",
      "27ebd3294b4b153fb0b6bd6f14dafd47"); the MD5 is None when the address has none.
    """
    path, _, md5 = s3_url.removeprefix("s3://pmc-oa-opendata/").partition("?md5=")
    return f"{BUCKET_URL}/{path}", md5 or None


def cmd_search(query: str, n: int) -> None:
    """Phase 1: search PMC, get each hit's metadata, and write the candidates for a human to check.

    Steps:
      1. search_pmc(query, n): up to n PMC ids, most relevant first.
      2. For each id, fetch_metadata(id), then skip it (with the reason printed at the end) if:
         - None: not in the open-access bucket, so we may not process it;
         - "is_retracted" is true: the journal withdrew it, its findings are unreliable;
         - no "pdf_url": there is no PDF to parse.
      3. Every other paper becomes one row, with keep="yes" by default:
         {"keep": "yes", "pmcid": "PMC3854211", "title": ..., "citation": ..., "license": "CC BY-NC",
          "pdf_url": "https://pmc-oa-opendata.s3.amazonaws.com/...pdf", "pdf_md5": "27eb..."}.
      4. Write all rows to CANDIDATES_CSV (creating workflow_RAG/data/ if needed), print the skipped
         ids and the count, and stop: the human check comes next, by hand.

    Why stop here: a title search still returns papers that aren't really about hippocampal memory
    (or that you don't want for other reasons); a person reads the list and sets keep=no on those
    before anything is downloaded. In the original run: 66 candidates, 14 set to keep=no, 52 kept.

    About one second per paper (two S3 requests each), so about a minute for 70.
    Args: query, the PMC search (QUERY); n, how many hits to consider (N_HITS).
    """
    ids = search_pmc(query, n)
    print(f"search returned {len(ids)} ids; fetching metadata...")

    rows, skipped = [], []
    for pmcid in ids:
        meta = fetch_metadata(pmcid)
        if meta is None:
            skipped.append((pmcid, "not in the open-access bucket"))
        elif meta.get("is_retracted"):
            skipped.append((pmcid, "retracted"))
        elif not meta.get("pdf_url"):
            skipped.append((pmcid, "no PDF"))
        else:
            pdf_url, md5 = s3_to_https(meta["pdf_url"])
            rows.append({"keep": "yes", "pmcid": pmcid, "title": meta["title"], "citation": meta["citation"],
                         "license": meta["license_code"], "pdf_url": pdf_url, "pdf_md5": md5})

    CANDIDATES_CSV.parent.mkdir(parents=True, exist_ok=True)
    with CANDIDATES_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    for pmcid, reason in skipped:
        print(f"  skipped {pmcid}: {reason}")
    print(f"wrote {len(rows)} candidates to {CANDIDATES_CSV}")
    print("next: open it, set keep=no on the rows you don't want, then run: download")


def cmd_download() -> None:
    """Phase 2: download the PDF of every keep=yes row, saving it only if its MD5 matches PMC's.

    Steps:
      1. Read CANDIDATES_CSV; keep the rows with keep = "yes" (any case, spaces ignored). Stops with
         a message if the file doesn't exist (run "search" first).
      2. For each row:
         - RAW_DIR/<pmcid>.pdf already exists -> skipped, so a re-run only fetches what is missing;
         - GET the pdf_url; the whole file is held in memory (response.content), not yet on disk;
         - MD5 #2 = hashlib.md5(the bytes received); compared with MD5 #1, the pdf_md5 column
           (PMC's checksum, saved by "search"). Different -> not saved, recorded as failed: a cut-off
           download or an error page would otherwise become a "PDF" that parses to the wrong text;
         - same (or no checksum given) -> written to RAW_DIR/<pmcid>.pdf; its size is printed.
      3. Failures are listed at the end and the script exits with an error, so you know to re-run.

    The MD5 proves the file is exactly PMC's; it can't prove PMC's own file is a good paper. That
    is checked later, by GROBID failing to parse it or by comparing its text with PMC's XML (stage 1).
    """
    if not CANDIDATES_CSV.is_file():
        raise SystemExit(f"{CANDIDATES_CSV} not found: run `search` first")
    with CANDIDATES_CSV.open(newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["keep"].strip().lower() == "yes"]

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    failed = []
    for i, row in enumerate(rows, start=1):
        dest = RAW_DIR / f"{row['pmcid']}.pdf"
        if dest.exists():
            print(f"[{i}/{len(rows)}] {dest.name} already here")
            continue
        response = requests.get(row["pdf_url"], timeout=TIMEOUT)
        response.raise_for_status()
        received = hashlib.md5(response.content).hexdigest()        # MD5 #2: what we got
        if row["pdf_md5"] and received != row["pdf_md5"]:            # MD5 #1: what PMC published
            failed.append(row["pmcid"])
            print(f"[{i}/{len(rows)}] {dest.name}: checksum mismatch, not saved")
            continue
        dest.write_bytes(response.content)
        print(f"[{i}/{len(rows)}] {dest.name} ({len(response.content) // 1024} KB)")

    if failed:
        raise SystemExit(f"{len(failed)} downloads failed, run download again: {failed}")
    print(f"done: {len(rows)} PDFs in {RAW_DIR}")


def main() -> None:
    """Runs one phase, chosen on the command line: "search" (phase 1) or "download" (phase 2).

    argparse turns "python workflow_RAG/step1_collect.py search" into args.phase == "search"; a missing
    or unknown phase prints the usage and exits.
    """
    parser = argparse.ArgumentParser(description="Collect the corpus: search PMC, then download the kept PDFs.")
    parser.add_argument("phase", choices=["search", "download"])
    args = parser.parse_args()
    if args.phase == "search":
        cmd_search(QUERY, N_HITS)
    else:
        cmd_download()


if __name__ == "__main__":
    main()
