import argparse
import csv
import json
import re
import sys
import time
from collections import Counter
from difflib import SequenceMatcher
from itertools import combinations
from pathlib import Path

import matplotlib.pyplot as plt
import networkx as nx
import requests
from pypdf import PdfReader


BASE_DIR = Path(__file__).resolve().parent
INPUT_CSV = BASE_DIR / "hasil_slr" / "hasil_gabungan.csv"
OUTPUT_DIR = BASE_DIR / "hasil_slr" / "analisis_citation"
PDF_DIRS = [
    BASE_DIR / "hasil_slr" / "pdf_terunduh",
    BASE_DIR.parent / "Hasil" / "hasil",
    BASE_DIR.parent / "Hasil" / "Baru",
]

DOI_RE = re.compile(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", re.IGNORECASE)
REF_HEADER_RE = re.compile(
    r"(?im)^\s*(?:\d+\.\s*)?(references|bibliography|works cited|literatur)\s*$"
)


def norm_text(value):
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def norm_doi(value):
    value = str(value or "").strip()
    value = re.sub(r"^https?://(dx\.)?doi\.org/", "", value, flags=re.I)
    value = re.sub(r"^doi:\s*", "", value, flags=re.I)
    value = re.sub(r"[.,;)\]}>]+$", "", value)
    return value.lower()


def clean_line(line):
    line = re.sub(r"\s+", " ", line or "").strip()
    return re.sub(r"\s+\d{1,4}$", "", line).strip()


def detect_csv_columns(row):
    columns = {str(k).lower().strip(): k for k in row.keys()}

    def pick(names):
        for name in names:
            if name in columns:
                return row.get(columns[name], "") or ""
        return ""

    return {
        "title": pick(["title", "judul", "document title", "article title"]),
        "doi": norm_doi(pick(["doi", "di"])),
        "year": pick(["year", "tahun", "publication year"]),
        "journal": pick(["journal", "source", "publication name"]),
        "authors": pick(["authors", "author", "penulis"]),
    }


def extract_pdf_text(pdf_path):
    reader = PdfReader(str(pdf_path))
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            continue
    return "\n".join(pages)


def extract_reference_section(text):
    matches = list(REF_HEADER_RE.finditer(text))
    if matches:
        return text[matches[-1].start():]

    lines = text.splitlines()
    for i in range(len(lines) - 1, max(-1, len(lines) - 250), -1):
        if re.search(r"(?i)\breferences\b|\bbibliography\b|\bworks cited\b", lines[i]):
            return "\n".join(lines[i:])
    return "\n".join(lines[-220:])


def split_references(section):
    section = re.sub(r"\r", "\n", section)
    section = re.sub(r"\n{3,}", "\n\n", section)

    candidates = re.split(
        r"\n(?=\s*(?:\[\d{1,4}\]|(?:\d{1,4})[.)]|\([0-9]{1,4}\))\s)",
        section,
    )

    refs = []
    for candidate in candidates:
        candidate = re.sub(
            r"^\s*(?:references|bibliography|works cited|literatur)\s*$",
            "",
            candidate,
            flags=re.I,
        )
        lines = [clean_line(line) for line in candidate.splitlines()]
        if lines:
            refs.append(clean_line(" ".join(lines)))

    if len(refs) <= 1:
        refs = []
        current = []
        for line in section.splitlines():
            line = clean_line(line)
            if not line:
                if current:
                    refs.append(" ".join(current))
                    current = []
                continue

            starts_numbered = bool(
                re.match(r"^\s*(?:\[\d{1,4}\]|(?:\d{1,4})[.)]|[0-9]{1,4}\))\s*", line)
            )
            starts_author = bool(
                re.match(r"^[A-Z][A-Za-z\u00c0-\u024f' .-]{1,35},?\s+[A-Z]", line)
            )

            if (starts_numbered or starts_author or DOI_RE.search(line)) and current:
                joined = " ".join(current)
                if len(joined) >= 20:
                    refs.append(joined)
                current = []
            current.append(line)
        if current:
            joined = " ".join(current)
            if len(joined) >= 20:
                refs.append(joined)

    cleaned = []
    for ref in refs:
        ref = re.sub(r"^\s*(?:\[\d{1,4}\]|(?:\d{1,4})[.)]|[0-9]{1,4}\))\s*", "", ref)
        if 20 <= len(ref) <= 1200:
            cleaned.append(ref)
    return cleaned


def get_crossref_metadata(doi, cache, session):
    doi = norm_doi(doi)
    if not doi:
        return {}
    if doi in cache:
        return cache[doi]

    try:
        response = session.get(
            f"https://api.crossref.org/works/{doi}",
            headers={"User-Agent": "SLR-Citation-Analyzer/1.0 (mailto:local-analysis)"},
            timeout=15,
        )
        if response.status_code == 200:
            message = response.json().get("message") or {}
            metadata = {
                "title": " ".join(message.get("title") or []) if message.get("title") else "",
                "journal": " ".join(message.get("container-title") or [])
                if message.get("container-title")
                else "",
                "year": str((message.get("published-print") or message.get("published") or {}).get("date-parts", [[""]])[0][0]),
            }
            cache[doi] = metadata
        else:
            cache[doi] = {}
    except requests.RequestException:
        cache[doi] = {}
    time.sleep(0.15)
    return cache[doi]


def display_label(title, journal="", year=""):
    parts = [title or "Unknown paper"]
    if journal:
        parts.append(journal)
    if year:
        parts.append(str(year))
    return " | ".join(parts)


def save_csv(path, fieldnames, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_dashboard(
    pdf_count,
    reference_count,
    directed_graph,
    cocitation_graph,
    coupling_graph,
    cocitation_ranking,
    coupling_ranking,
    display_journal_names,
):
    template_path = BASE_DIR / "dashboard_citation_template.html"
    if not template_path.exists():
        raise FileNotFoundError(f"Template dashboard tidak ditemukan: {template_path}")

    def graph_data(graph, label_map=None):
        label_map = label_map or {}
        nodes = {
            str(node): {
                "label": label_map.get(str(node), graph.nodes[node].get("label", str(node))),
                "title": graph.nodes[node].get("title", graph.nodes[node].get("label", str(node))),
                "journal": graph.nodes[node].get("journal", ""),
                "local": bool(graph.nodes[node].get("local", False)),
            }
            for node in graph.nodes
        }
        edges = [
            {"source": str(left), "target": str(right), "weight": int(data.get("weight", 1))}
            for left, right, data in graph.edges(data=True)
        ]
        return {"nodes": nodes, "edges": edges}

    cocitation_labels = {
        journal.lower(): journal for journal in display_journal_names.values()
    }
    directed_rank = []
    for node in directed_graph.nodes:
        out_count = directed_graph.out_degree(node)
        if out_count:
            info = directed_graph.nodes[node]
            directed_rank.append({
                "journal": info.get("title") or info.get("label") or str(node),
                "score": int(out_count),
            })
    directed_rank.sort(key=lambda item: item["score"], reverse=True)
    def read_csv_rows(path, limit=None):
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        return rows if limit is None else rows[:limit]

    data = {
        "summary": {
            "pdf_count": pdf_count,
            "reference_count": reference_count,
            "journal_count": max(cocitation_graph.number_of_nodes(), coupling_graph.number_of_nodes()),
            "cocitation_edges": cocitation_graph.number_of_edges(),
        },
        "graphs": {
            "cocitation": graph_data(cocitation_graph, cocitation_labels),
            "coupling": graph_data(coupling_graph),
            "directed": graph_data(directed_graph),
        },
        "rankings": {
            "cocitation": cocitation_ranking,
            "coupling": coupling_ranking,
            "directed": directed_rank,
        },
        "details": {
            "cocitation": read_csv_rows(OUTPUT_DIR / "ranking_cocitation_paper.csv", 50),
            "coupling": read_csv_rows(OUTPUT_DIR / "ranking_bibliographic_coupling_jurnal.csv", 50),
        },
        "tables": {
            "crawled": read_csv_rows(INPUT_CSV),
            "references": read_csv_rows(OUTPUT_DIR / "referensi_ekstrak.csv"),
            "ranking": read_csv_rows(OUTPUT_DIR / "ranking_cocitation_paper.csv", 498),
        },
    }
    serialized = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    serialized = serialized.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    template = template_path.read_text(encoding="utf-8")
    dashboard = template.replace("{{DASHBOARD_DATA}}", serialized)
    (OUTPUT_DIR / "dashboard_citation.html").write_text(dashboard, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(
        description="Ekstrak referensi PDF, buat graph sitasi/co-sitation, dan ranking jurnal."
    )
    parser.add_argument(
        "--resolve-crossref",
        action="store_true",
        help="Lengkapi judul/tahun/jurnal referensi via Crossref (memerlukan internet).",
    )
    args = parser.parse_args()

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    with INPUT_CSV.open("r", encoding="utf-8-sig", newline="") as handle:
        source_rows = list(csv.DictReader(handle))

    local_papers = []
    for index, row in enumerate(source_rows, start=1):
        paper = detect_csv_columns(row)
        paper["row_index"] = index
        paper["node_id"] = f"P{index:04d}"
        local_papers.append(paper)

    title_to_paper = {
        norm_text(paper["title"]): paper for paper in local_papers if paper["title"]
    }
    doi_to_paper = {paper["doi"]: paper for paper in local_papers if paper["doi"]}

    cache_path = OUTPUT_DIR / "crossref_cache.json"
    if cache_path.exists():
        try:
            crossref_cache = json.loads(cache_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            crossref_cache = {}
    else:
        crossref_cache = {}

    pdf_paths = []
    seen = set()
    for folder in PDF_DIRS:
        if not folder.exists():
            continue
        for pdf_path in folder.rglob("*.pdf"):
            resolved = str(pdf_path.resolve())
            if resolved not in seen:
                seen.add(resolved)
                pdf_paths.append(pdf_path)

    session = requests.Session()
    reference_rows = []
    citation_edges = []
    cocitation_counts = Counter()
    cocitation_journals = Counter()
    source_journal_references = {}
    graph = nx.DiGraph()

    for paper in local_papers:
        graph.add_node(
            paper["node_id"],
            title=paper["title"],
            journal=paper["journal"],
            year=paper["year"],
            doi=paper["doi"],
            local=True,
        )

    for pdf_path in sorted(pdf_paths):
        prefix = re.match(r"^(\d{3,4})_", pdf_path.name)
        paper = None

        if prefix:
            row_index = int(prefix.group(1))
            if 1 <= row_index <= len(local_papers):
                paper = local_papers[row_index - 1]

        if paper is None:
            stem_norm = norm_text(pdf_path.stem)
            best_paper = None
            best_score = 0.0
            for candidate in local_papers:
                score = SequenceMatcher(
                    None,
                    stem_norm,
                    norm_text(candidate["title"]),
                ).ratio()
                if score > best_score:
                    best_score = score
                    best_paper = candidate
            if best_score >= 0.72:
                paper = best_paper

        if paper is None:
            continue

        try:
            text = extract_pdf_text(pdf_path)
        except Exception as exc:
            print(f"[SKIP] Tidak dapat membaca PDF: {pdf_path.name}: {exc}", file=sys.stderr)
            continue

        refs = split_references(extract_reference_section(text))
        identities = []

        for ref_number, ref_text in enumerate(refs, start=1):
            doi_match = DOI_RE.search(ref_text)
            doi = norm_doi(doi_match.group(0)) if doi_match else ""

            title = ""
            journal = ""
            year_match = re.search(r"\b(19|20)\d{2}\b", ref_text)
            year = year_match.group(0) if year_match else ""

            if args.resolve_crossref and doi:
                metadata = get_crossref_metadata(doi, crossref_cache, session)
                title = metadata.get("title", "") or ""
                journal = metadata.get("journal", "") or ""
                year = metadata.get("year", "") or year

            identity = f"D:{doi}" if doi else f"T:{norm_text(ref_text[:220])}"
            identities.append(identity)

            if doi in doi_to_paper:
                matched_paper = doi_to_paper[doi]
            else:
                matched_paper = None
                normalized_ref = norm_text(ref_text)
                if not doi and len(normalized_ref) >= 30:
                    for candidate in local_papers:
                        candidate_norm = norm_text(candidate["title"])
                        if candidate_norm and candidate_norm in normalized_ref:
                            matched_paper = candidate
                            break

            target_id = (
                matched_paper["node_id"] if matched_paper else identity
            )
            graph.add_node(
                target_id,
                title=title or (matched_paper["title"] if matched_paper else ref_text[:300]),
                journal=journal or (matched_paper["journal"] if matched_paper else ""),
                year=year or (matched_paper["year"] if matched_paper else ""),
                doi=doi or (matched_paper["doi"] if matched_paper else ""),
                local=bool(matched_paper),
            )
            graph.add_edge(
                paper["node_id"],
                target_id,
                source_pdf=pdf_path.name,
                doi=doi,
            )

            source_journal = str(paper["journal"] or "").strip()
            if source_journal:
                source_journal_references.setdefault(source_journal, set()).add(identity)

            citation_edges.append({
                "source_paper": paper["title"],
                "source_year": paper["year"],
                "source_journal": paper["journal"],
                "source_doi": paper["doi"],
                "reference_number": ref_number,
                "reference_doi": doi,
                "reference_identity": identity,
                "reference_title": title or ref_text,
                "reference_journal": journal,
                "reference_year": year,
                "matched_local_paper": (
                    matched_paper["title"] if matched_paper else ""
                ),
            })
            reference_rows.append({
                "source_pdf": pdf_path.name,
                "source_paper": paper["title"],
                "reference_number": ref_number,
                "doi": doi,
                "title_or_reference": title or ref_text,
                "journal": journal,
                "year": year,
            })

        unique_identity = list(dict.fromkeys(identities))
        for left, right in combinations(sorted(unique_identity), 2):
            cocitation_counts[(left, right)] += 1

            left_meta = graph.nodes.get(left, {})
            right_meta = graph.nodes.get(right, {})
            left_journal = str(left_meta.get("journal") or "")
            right_journal = str(right_meta.get("journal") or "")
            if left_journal and right_journal:
                journal_pair = tuple(sorted([left_journal.lower(), right_journal.lower()]))
                cocitation_journals[journal_pair] += 1

    if args.resolve_crossref:
        cache_path.write_text(
            json.dumps(crossref_cache, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    save_csv(
        OUTPUT_DIR / "referensi_ekstrak.csv",
        ["source_pdf", "source_paper", "reference_number", "doi", "title_or_reference", "journal", "year"],
        reference_rows,
    )
    save_csv(
        OUTPUT_DIR / "edges_paper_ke_referensi.csv",
        [
            "source_paper", "source_year", "source_journal", "source_doi",
            "reference_number", "reference_doi", "reference_identity", "reference_title",
            "reference_journal", "reference_year", "matched_local_paper",
        ],
        citation_edges,
    )

    cocitation_rows = []
    for (left, right), count in cocitation_counts.most_common():
        left_title = graph.nodes.get(left, {}).get("title", left)
        right_title = graph.nodes.get(right, {}).get("title", right)
        cocitation_rows.append({
            "paper_1": left_title,
            "paper_2": right_title,
            "journal_1": graph.nodes.get(left, {}).get("journal", ""),
            "journal_2": graph.nodes.get(right, {}).get("journal", ""),
            "cocitation_count": count,
        })
    save_csv(
        OUTPUT_DIR / "ranking_cocitation_paper.csv",
        ["paper_1", "paper_2", "journal_1", "journal_2", "cocitation_count"],
        cocitation_rows,
    )

    journal_rows = []
    for (left, right), count in cocitation_journals.most_common():
        journal_rows.append({
            "journal_1": left,
            "journal_2": right,
            "cocitation_count": count,
        })
    save_csv(
        OUTPUT_DIR / "ranking_cocitation_jurnal.csv",
        ["journal_1", "journal_2", "cocitation_count"],
        journal_rows,
    )

    journal_total = Counter()
    for (left, right), count in cocitation_journals.items():
        journal_total[left] += count
        journal_total[right] += count
    save_csv(
        OUTPUT_DIR / "ranking_jurnal_berdasarkan_co_citation.csv",
        ["journal", "co_citation_score"],
        [
            {"journal": journal, "co_citation_score": score}
            for journal, score in journal_total.most_common()
        ],
    )

    normalized_source_references = {}
    display_journal_names = {}
    for journal, references in source_journal_references.items():
        key = journal.strip().lower()
        normalized_source_references.setdefault(key, set()).update(references)
        display_journal_names.setdefault(key, journal.strip())

    bibliographic_coupling = Counter()
    for journal_1, journal_2 in combinations(sorted(normalized_source_references), 2):
        shared = len(
            normalized_source_references[journal_1]
            & normalized_source_references[journal_2]
        )
        if shared:
            bibliographic_coupling[(journal_1, journal_2)] = shared

    save_csv(
        OUTPUT_DIR / "ranking_bibliographic_coupling_jurnal.csv",
        ["journal_1", "journal_2", "shared_reference_count"],
        [
            {
                "journal_1": display_journal_names[journal_1],
                "journal_2": display_journal_names[journal_2],
                "shared_reference_count": count,
            }
            for (journal_1, journal_2), count in bibliographic_coupling.most_common()
        ],
    )

    bibliographic_total = Counter()
    for (journal_1, journal_2), count in bibliographic_coupling.items():
        bibliographic_total[journal_1] += count
        bibliographic_total[journal_2] += count
    save_csv(
        OUTPUT_DIR / "ranking_jurnal_berdasarkan_bibliographic_coupling.csv",
        ["journal", "bibliographic_coupling_score"],
        [
            {
                "journal": display_journal_names[journal],
                "bibliographic_coupling_score": score,
            }
            for journal, score in bibliographic_total.most_common()
        ],
    )

    nx.write_graphml(graph, OUTPUT_DIR / "graph_paper_ke_referensi.graphml")

    cocitation_graph = nx.Graph()
    for (left, right), count in cocitation_counts.most_common():
        cocitation_graph.add_node(
            left,
            title=graph.nodes.get(left, {}).get("title", left),
            journal=graph.nodes.get(left, {}).get("journal", ""),
        )
        cocitation_graph.add_node(
            right,
            title=graph.nodes.get(right, {}).get("title", right),
            journal=graph.nodes.get(right, {}).get("journal", ""),
        )
        cocitation_graph.add_edge(left, right, weight=count)
    nx.write_graphml(cocitation_graph, OUTPUT_DIR / "graph_cocitation_paper.graphml")

    cocitation_journal_graph = nx.Graph()
    for (journal_1, journal_2), count in cocitation_journals.most_common():
        if journal_1 == journal_2:
            continue
        cocitation_journal_graph.add_node(journal_1)
        cocitation_journal_graph.add_node(journal_2)
        cocitation_journal_graph.add_edge(journal_1, journal_2, weight=count)
    nx.write_graphml(
        cocitation_journal_graph,
        OUTPUT_DIR / "graph_kositasi_antar_jurnal.graphml",
    )

    bibliographic_coupling_graph = nx.Graph()
    for (journal_1, journal_2), count in bibliographic_coupling.most_common():
        name_1 = display_journal_names[journal_1]
        name_2 = display_journal_names[journal_2]
        bibliographic_coupling_graph.add_node(name_1)
        bibliographic_coupling_graph.add_node(name_2)
        bibliographic_coupling_graph.add_edge(name_1, name_2, weight=count)
    nx.write_graphml(
        bibliographic_coupling_graph,
        OUTPUT_DIR / "graph_kopling_bibliografis_antar_jurnal.graphml",
    )

    write_dashboard(
        len(pdf_paths),
        len(reference_rows),
        graph,
        cocitation_journal_graph,
        bibliographic_coupling_graph,
        [
            {
                "journal": display_journal_names.get(journal, journal),
                "score": score,
            }
            for journal, score in journal_total.most_common()
        ],
        [
            {
                "journal": display_journal_names.get(journal, journal),
                "score": score,
            }
            for journal, score in bibliographic_total.most_common()
        ],
        display_journal_names,
    )

    for graph_obj, output_name, top_n, directed in [
        (graph, "visual_paper_ke_referensi.png", 60, True),
        (cocitation_graph, "visual_cocitation_paper.png", 50, False),
    ]:
        nodes = list(graph_obj.nodes)
        if len(nodes) > top_n:
            if directed:
                degrees = sorted(
                    graph_obj.degree,
                    key=lambda item: item[1],
                    reverse=True,
                )
            else:
                degrees = sorted(
                    graph_obj.degree,
                    key=lambda item: item[1],
                    reverse=True,
                )
            keep = {node for node, _ in degrees[:top_n]}
            graph_obj = graph_obj.subgraph(keep).copy()

        plt.figure(figsize=(16, 10))
        pos = nx.spring_layout(graph_obj, seed=42, k=0.38)
        if directed:
            nx.draw_networkx_edges(graph_obj, pos, alpha=0.25, arrows=True, arrowsize=8)
            nx.draw_networkx_nodes(graph_obj, pos, node_size=60, node_color="#66a3ff", alpha=0.9)
        else:
            weights = [graph_obj[u][v].get("weight", 1) for u, v in graph_obj.edges()]
            nx.draw_networkx_edges(graph_obj, pos, width=[max(0.5, w * 0.5) for w in weights], alpha=0.35)
            nx.draw_networkx_nodes(graph_obj, pos, node_size=90, node_color="#ff9d66", alpha=0.9)
        plt.axis("off")
        plt.tight_layout()
        plt.savefig(OUTPUT_DIR / output_name, dpi=180, bbox_inches="tight")
        plt.close()

    for graph_obj, output_name, title in [
        (
            cocitation_journal_graph,
            "visual_kositasi_antar_jurnal.png",
            "Graph Kositasi Antar Jurnal",
        ),
        (
            bibliographic_coupling_graph,
            "visual_kopling_bibliografis_antar_jurnal.png",
            "Graph Kopling Bibliografis Antar Jurnal",
        ),
    ]:
        if graph_obj.number_of_nodes() > 30:
            degrees = sorted(graph_obj.degree, key=lambda item: item[1], reverse=True)
            keep = {node for node, _ in degrees[:30]}
            graph_obj = graph_obj.subgraph(keep).copy()

        plt.figure(figsize=(18, 12))
        pos = nx.spring_layout(graph_obj, seed=42, k=0.55)
        weights = [graph_obj[u][v].get("weight", 1) for u, v in graph_obj.edges()]
        max_weight = max(weights, default=1)
        nx.draw_networkx_edges(
            graph_obj,
            pos,
            width=[0.8 + 4.0 * w / max_weight for w in weights],
            alpha=0.45,
            edge_color="#667085",
        )
        nx.draw_networkx_nodes(
            graph_obj,
            pos,
            node_size=[300 + 60 * graph_obj.degree(node) for node in graph_obj.nodes()],
            node_color="#ff9d66",
            edgecolors="#ffffff",
            linewidths=0.8,
        )
        labels = {node: str(node).title() for node in graph_obj.nodes()}
        nx.draw_networkx_labels(
            graph_obj,
            pos,
            labels=labels,
            font_size=7,
            font_color="#172033",
        )
        plt.title(title, fontsize=16)
        plt.axis("off")
        plt.tight_layout()
        plt.savefig(OUTPUT_DIR / output_name, dpi=220, bbox_inches="tight")
        plt.close()

    print("=== HASIL ANALISIS SITASI ===")
    print(f"PDF diproses             : {len(pdf_paths)}")
    print(f"Referensi diekstrak      : {len(reference_rows)}")
    print(f"Edge paper-referensi     : {len(citation_edges)}")
    print(f"Pasangan co-citation     : {len(cocitation_counts)}")
    print(f"Folder output            : {OUTPUT_DIR}")
    print(f"Dashboard web            : {OUTPUT_DIR / 'dashboard_citation.html'}")

    if cocitation_rows:
        print("\nTop 10 pasangan paper co-citation:")
        for row in cocitation_rows[:10]:
            message = f"- {row['paper_1']} <-> {row['paper_2']}: {row['cocitation_count']}"
            print(message.encode("ascii", "replace").decode("ascii"))
    if journal_rows:
        print("\nTop 10 pasangan jurnal co-citation:")
        for row in journal_rows[:10]:
            print(f"- {row['journal_1']} <-> {row['journal_2']}: {row['cocitation_count']}")
    if journal_total:
        print("\nTop 10 jurnal berdasarkan co-citation:")
        for journal, score in journal_total.most_common(10):
            print(f"- {journal}: {score}")
    if bibliographic_coupling:
        print("\nTop 10 pasangan jurnal bibliographic coupling:")
        for (journal_1, journal_2), count in bibliographic_coupling.most_common(10):
            print(
                f"- {display_journal_names[journal_1]} <-> "
                f"{display_journal_names[journal_2]}: {count}"
            )
    if bibliographic_total:
        print("\nTop 10 jurnal berdasarkan bibliographic coupling:")
        for journal, score in bibliographic_total.most_common(10):
            print(f"- {display_journal_names[journal]}: {score}")


if __name__ == "__main__":
    main()
