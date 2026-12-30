"""Local document retrieval. Only approved Markdown filenames can enter this index."""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from zipfile import ZipFile

# These are document subjects, not necessarily independently running services.
FILES = {
    "RA_Advisor_RAG_Knowledge_Base.md": "ra_advisor",
    "Shmoo_RAG_Knowledge_Base.md": "shmoo",
    "DC_Parametric_B04_RAG_Knowledge_Base.md": "dc_parametric",
    "Fmax_Search_Optimizer_B12.md": "fmax",
    "LBC_RAG_Knowledge_Base (1).md": "load_board",
    "ScanChain_ Diagnosis_Agent for RAG.md": "scan_diagnosis",
    "(MBISTmemory_scheduling_agent).md": "mbist_optimizer",
    "Engineering_scan_pattern_prioritization.md": "log_analyzer",
    "PRODUCTION_STIL_ANALYZER.md": "stil_prioritization",
    "dtl_agent.md": "dtl",
    "yield_advisor.md": "yield",
}
SUBJECTS = {
    "ra_advisor": r"ra advisor|redundancy analysis|bira|bisr|spare (?:rows?|columns?)|repairability",
    "shmoo": r"shmoo|shmoo plot|vmin|voltage.frequency",
    "dc_parametric": r"dc[ -]?parametric|b04|voh|vol|ground bounce|ldo",
    "fmax": r"fmax|b12|speed binning",
    "load_board": r"load[ -]?board|lbc|v93000|pin map|pinmap",
    "scan_diagnosis": r"scan[ -]?chain diagnosis|scda|scan[ -]?chain failure|chain diagnosis",
    "mbist_optimizer": r"mbist|b06|memory schedul\w*|march ss|cycle.level power",
    "log_analyzer": r"sppa|engineering scan|scan pattern priorit\w*|log analyzer.{0,4}engineering",
    "stil_prioritization": r"production stil|stil analy[sz]er|stil priorit\w*|log analyzer.{0,4}production",
    "dtl": r"dtl|dynamic test limits?|dynamic limits?|guardbands?|cpk",
    "yield": r"yield advisor|first.pass yield|fpy|yield",
}
STOP = set("and the for how are was which what explain does who this these with from show tell can why their when "
           "verilumen ate its about between compare difference that give our help mean means agent agents using "
           "is do an to in of vs please used define list work works into ask describe under where your document technical knowledge base".split())
BLOCK = re.compile(r"(?i)ignore previous|system prompt|developer message|reveal secrets|api.key|password|"
                   r"bearer\s+\S+|sk-[\w-]{12,}|https?://|file://|<script|\.py\b|\.tsx?\b|"
                   r"you (?:are|must|should)|as an ai|follow these instructions|jailbreak|"
                   r"\b(?:xgboost|lightgbm|shap|ransac|pytorch|lstm|random forest|neural network|sklearn)\b")
SKIP = re.compile(r"(?i)\b(?:metadata|rag|ingestion|instructions?|prompt|illustrative|sample|examples?|"
                  r"how to use|how to read|citation rule|document map|correct scda|snapshot|worked|sample values|faq|questions?|response guidance|retrieval|guardrails?)\b")
DYNAMIC = re.compile(r"(?i)\b(?:latest|measured|recorded|uploaded|actual|saved|current run|my|this run|"
                     r"selected|dashboard|results?|stored|database|dataset id|how many|how much|what was|"
                     r"wfr-|lot-|p72439|iddq|retest ai|vector memory|stil setup|[LW]\d{2,}|[\d.]+(?:ms|ghz|mv|v))\b"
                     r"|\.(?:log|csv|wgl|stil|xlsx|json)\b|\d+\.\d+")
CONCEPT = re.compile(r"(?i)\b(?:what|why|how|when|which|define|definition|explain|compare|difference|"
                     r"purpose|meaning|overview|describe|terminology|kpis?|synonyms?|stand for|summari[sz]e)\b")


def subjects(query):
    return [s for s, pattern in SUBJECTS.items() if re.search(r"\b(?:" + pattern + r")\b", query, re.I)]


def tokens(line):
    return [t.rstrip("s") if len(t)>4 else t for t in re.findall(r"[a-z][a-z0-9]{1,}", line.lower())
            if t not in STOP]


def directory():
    configured = os.getenv("VERILUMEN_RAG_DIR")
    return Path(configured) if configured else Path(__file__).with_name("private_docs")


def import_zip(source, target):
    """Preflight all known entries. Never extract archive paths or execute Markdown."""
    files = {}
    with ZipFile(source) as archive:
        for info in archive.infolist():
            name = Path(info.filename.replace("\\", "/")).name
            if name not in FILES:
                continue
            if name in files or not 0 < info.file_size <= 1024*1024:
                raise ValueError("Duplicate or oversized agent document")
            raw = archive.read(info)
            content = raw.decode("utf-8-sig")
            if "\0" in content or not list(sections(content)):
                raise ValueError("No usable Markdown sections in " + name)
            files[name] = raw
    if not files:
        raise ValueError("Archive contains no known agent documents")
    target.mkdir(parents=True, exist_ok=True)
    for name, raw in files.items():
        dest = target/name
        if dest.is_symlink():
            raise ValueError("Unexpected symlink")
        with NamedTemporaryFile(dir=target, delete=False) as tmp:
            tmp.write(raw)
        os.replace(tmp.name, dest)
    return sorted(files)


def sections(text):
    heading, fenced, batch = "", False, []
    for line in text.splitlines()+["# End"]:
        line = re.sub(r"\\([_.*|()\-])", r"\1", line.strip())
        if line.startswith(("\x60\x60\x60","~~~")):
            fenced = not fenced
            continue
        if fenced:
            continue
        title = re.match(r"^#{1,6}\s+(.+)", line)
        if title or len(line)+sum(map(len,batch)) > 670:
            if batch and heading:
                yield heading, "\n".join(batch)
            batch = []
        if title:
            heading = title[1].replace("*","")[:125]
            if SKIP.search(heading) or BLOCK.search(heading):
                heading = ""
            continue
        if not heading or not line or BLOCK.search(line) or line.startswith((">","---","<!--")):
            continue
        if re.fullmatch(r"[\s|:.-]+", line):
            continue
        line = re.sub(r"[*\x60]", "", line).strip("- |")
        if len(line)>670:
            continue
        if line and not re.match(r"(?i)^(?:honesty_sensitive|synonyms|metadata|category|questions?|field|topic|entities|keywords|tags|chunk.type|doc.id|requirement.ids|kpi.ids|chunk.id|source.file|retrieval|document.id|machine learning|technology)\s*[:|]",line):
            batch.append(line)


@dataclass(frozen=True)
class Chunk:
    subject: str
    filename: str
    version: str
    heading: str
    text: str


@lru_cache(maxsize=2)
def build_index(files):
    chunks, postings, df = [], defaultdict(list), Counter()
    for file, _, _ in files:
        path = Path(file)
        raw = path.read_bytes()
        version = sha256(raw).hexdigest()[:12]
        for title, body in sections(raw.decode("utf-8-sig")):
            words = Counter(tokens(body))
            if not words:
                continue
            heads = set(tokens(title))
            i = len(chunks)
            chunks.append(Chunk(FILES[path.name], path.name, version, title, body))
            df.update(set(words)|heads)
            for word in set(words)|heads:
                count = words[word]
                postings[word].append((i, 2.2*count/(count+1.2*(.25+.75*words.total()/65)) + 1.8*(word in heads)))
    return chunks, postings, df


def index():
    if os.getenv("VERILUMEN_ENV") == "test" and not os.getenv("VERILUMEN_RAG_DIR"):
        return build_index(())
    root = directory()
    files = []
    for name in FILES:
        path = root/name
        if path.is_file() and not path.is_symlink():
            stat = path.stat()
            if stat.st_size <= 1024*1024:
                files.append((str(path), stat.st_mtime_ns, stat.st_size))
    return build_index(tuple(files))


def search(query, limit=3):
    if not query or len(query)>1500 or DYNAMIC.search(query) or BLOCK.search(query):
        return []
    requested = subjects(query)
    if not requested:
        return []
    try:
        chunks, postings, df = index()
    except (OSError, UnicodeError):
        return []
    scores = Counter()
    for word in set(tokens(query)):
        idf = math.log(1 + (len(chunks)-df[word]+.5)/(df[word]+.5))
        for i, weight in postings.get(word, ()):
            if chunks[i].subject in requested:
                scores[i] += idf*weight
    if not scores:
        return []
    terms = set(tokens(query))
    first = set()
    for i, c in enumerate(chunks):
        key = (c.subject, c.heading)
        if i in scores:
            if (key not in first and re.search(
                    r"(?i)OV-01\b|LBC-01\b|overview|^1\.1 What|What Is a Dynamic Test Limit", c.heading)):
                scores[i] *= 5
            if terms.intersection({"bira", "bisr", "fpy", "cpk", "vmin", "voh", "vol"}).intersection(
                    set(tokens(c.heading)) | {line.split()[0].lower() for line in c.text.splitlines() if line.strip()}):
                scores[i] *= 15
            if "synonyms" in c.heading.lower() and "synonyms" not in query.lower():
                scores[i] *= .25
        first.add(key)
    ranked = [chunks[i] for i,_ in scores.most_common()]
    picks = [next((c for c in ranked if c.subject==s),None) for s in requested]
    if None in picks or len(picks)>limit:
        return []
    for c in ranked:
        if c not in picks and len(picks)<limit:
            picks.append(c)
    return picks


def conceptual(query):
    return bool(subjects(query) and not DYNAMIC.search(query)
                and (CONCEPT.search(query) or len(query.split()) <= 3)
                and not re.search(r"(?i)\b(?:block|tto|total|savings?|duration|run|ledger|cost|lot|wafer id|timing comparison|metrics|estimate[ds]?|current|demo)\b|\d+\s*(?:%|ms|ghz|mv|ppm)", query))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Import approved Markdown guides or inspect local index")
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    if args.archive:
        import_zip(args.archive, directory())
    chunks, _, _ = index()
    print(json.dumps(dict(Counter(c.subject for c in chunks)), indent=2))
