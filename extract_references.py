#!/usr/bin/env python3
"""
extract_references.py — Ekstraksi daftar referensi (sitasi keluar) dari masing-masing
jurnal/artikel hasil crawling di hasil_slr/hasil_gabungan.csv menggunakan OpenAlex & Crossref API.

Output di folder hasil_referensi/:
  - jurnal_crawled.csv        : Daftar artikel hasil crawling + jumlah referensi yang berhasil diekstrak
  - referensi_per_jurnal.csv  : Tabel detail seluruh referensi yang dikutip masing-masing artikel
  - citation_network_data.json: Data simpul & relasi siap pakai untuk pembangunan graf & PageRank
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import re
import time
from pathlib import Path

import requests
import urllib3

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

HEADERS = {
    "User-Agent": "tugas-jurnal-citation-extractor/1.0 (mailto:240411100140@student.trunojoyo.ac.id)",
    "Accept": "application/json",
}


def log(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {msg}", flush=True)


def norm_doi(doi: str) -> str:
    if not doi:
        return ""
    doi = doi.strip().lower()
    doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi)
    return doi.strip("/.")


def norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (title or "").lower())


def parse_openalex_authors(data: dict) -> str:
    auths = []
    for a in data.get("authorships", []):
        name = (a.get("author") or {}).get("display_name", "")
        if name:
            auths.append(name)
    if len(auths) > 3:
        return ", ".join(auths[:3]) + " et al."
    return ", ".join(auths) if auths else "-"


def parse_openalex_work(data: dict) -> dict:
    raw_id = data.get("id") or ""
    clean_id = raw_id.replace("https://openalex.org/", "")
    doi = norm_doi(data.get("doi") or "")
    journal = (
        ((data.get("primary_location") or {}).get("source") or {}).get("display_name")
        or "-"
    )
    refs = [
        r.replace("https://openalex.org/", "")
        for r in (data.get("referenced_works") or [])
        if r
    ]
    return {
        "id": clean_id,
        "doi": doi,
        "title": (data.get("title") or "Tanpa Judul").strip(),
        "authors": parse_openalex_authors(data),
        "year": str(data.get("publication_year") or "-"),
        "journal": journal,
        "cited_by_count": int(data.get("cited_by_count") or 0),
        "referenced_works": refs,
    }


def lookup_openalex_paper(session: requests.Session, doi: str, title: str) -> dict | None:
    if doi:
        try:
            r = session.get(f"https://api.openalex.org/works/doi:{doi}", headers=HEADERS, timeout=15)
            if r.status_code == 200:
                return parse_openalex_work(r.json())
        except Exception:
            pass

    if title:
        try:
            r = session.get(
                "https://api.openalex.org/works",
                params={"search": title, "per-page": 3},
                headers=HEADERS,
                timeout=15,
            )
            if r.status_code == 200:
                target_norm = norm_title(title)
                for item in r.json().get("results") or []:
                    cand_norm = norm_title(item.get("title") or "")
                    if cand_norm and (cand_norm == target_norm or target_norm[:40] in cand_norm or cand_norm[:40] in target_norm):
                        return parse_openalex_work(item)
        except Exception:
            pass

    return None


def fetch_crossref_references(session: requests.Session, doi: str) -> list[dict]:
    """Fallback mengambil daftar referensi dari Crossref API jika OpenAlex tidak lengkap."""
    if not doi:
        return []
    try:
        r = session.get(f"https://api.crossref.org/works/{doi}", headers=HEADERS, timeout=15)
        if r.status_code != 200:
            return []
        refs = (r.json().get("message") or {}).get("reference") or []
        out = []
        for idx, ref in enumerate(refs, start=1):
            ref_doi = norm_doi(ref.get("DOI") or "")
            ref_title = (
                ref.get("article-title")
                or ref.get("volume-title")
                or ref.get("unstructured")
                or ""
            ).strip()
            if not ref_title and not ref_doi:
                continue
            node_id = f"doi:{ref_doi}" if ref_doi else f"cr:{norm_title(ref_title)[:50] or idx}"
            out.append({
                "id": node_id,
                "doi": ref_doi,
                "title": ref_title[:220] or f"DOI: {ref_doi}",
                "authors": (ref.get("author") or "-").strip(),
                "year": str(ref.get("year") or "-"),
                "journal": (ref.get("journal-title") or ref.get("series-title") or "-").strip(),
                "cited_by_count": 0,
                "referenced_works": [],
            })
        return out
    except Exception:
        return []


def fetch_openalex_batch(session: requests.Session, openalex_ids: list[str]) -> dict[str, dict]:
    """Ambil metadata banyak paper sekaligus dalam batch 50 ID."""
    results: dict[str, dict] = {}
    clean_ids = list(dict.fromkeys(i.replace("https://openalex.org/", "").strip() for i in openalex_ids if i))
    for i in range(0, len(clean_ids), 50):
        chunk = clean_ids[i:i + 50]
        filter_str = "|".join(chunk)
        try:
            r = session.get(
                "https://api.openalex.org/works",
                params={"filter": f"openalex:{filter_str}", "per-page": 50},
                headers=HEADERS,
                timeout=20,
            )
            if r.status_code == 200:
                for item in r.json().get("results") or []:
                    parsed = parse_openalex_work(item)
                    results[parsed["id"]] = parsed
        except Exception:
            pass
        time.sleep(0.15)
    return results


def main() -> None:
    base_dir = Path(__file__).resolve().parent
    in_csv = base_dir / "hasil_slr" / "hasil_gabungan.csv"
    out_dir = base_dir / "hasil_referensi"
    out_dir.mkdir(parents=True, exist_ok=True)

    if not in_csv.exists():
        raise SystemExit(f"File tidak ditemukan: {in_csv}")

    with open(in_csv, "r", encoding="utf-8-sig", newline="") as f:
        crawled_rows = list(csv.DictReader(f))

    log(f"Memulai ekstraksi referensi untuk {len(crawled_rows)} jurnal/artikel hasil crawling...")
    session = requests.Session()

    nodes_map: dict[str, dict] = {}
    crawled_meta: list[dict] = []
    raw_edges: list[tuple[str, str, str]] = []  # (src_id, dst_id, source_api)
    all_ref_openalex_ids: list[str] = []

    # 1. Resolve setiap artikel hasil crawling & kumpulkan ID referensinya
    pending_cr_fallbacks: list[tuple[str, str]] = []
    crawled_node_ids: set[str] = set()

    for idx, row in enumerate(crawled_rows, start=1):
        doi = norm_doi(row.get("doi") or "")
        title = (row.get("title") or "").strip()
        oa_work = lookup_openalex_paper(session, doi, title)
        time.sleep(0.15)

        if oa_work and oa_work["id"]:
            src_id = oa_work["id"]
            node_obj = {
                "id": src_id,
                "title": title or oa_work["title"],
                "authors": row.get("authors") or oa_work["authors"],
                "year": str(row.get("year") or oa_work["year"]),
                "journal": row.get("journal") or oa_work["journal"],
                "doi": doi or oa_work["doi"],
                "source_db": row.get("source") or "",
                "is_crawled": True,
                "cited_by_global": oa_work["cited_by_count"],
                "referenced_works": oa_work["referenced_works"],
            }
            refs = oa_work["referenced_works"]
            if not refs and doi:
                pending_cr_fallbacks.append((src_id, doi))
            else:
                all_ref_openalex_ids.extend(refs)
                for rid in refs:
                    raw_edges.append((src_id, rid, "OpenAlex"))
        else:
            src_id = f"doi:{doi}" if doi else f"crawled_{idx:02d}"
            node_obj = {
                "id": src_id,
                "title": title,
                "authors": row.get("authors") or "-",
                "year": str(row.get("year") or "-"),
                "journal": row.get("journal") or "-",
                "doi": doi,
                "source_db": row.get("source") or "",
                "is_crawled": True,
                "cited_by_global": 0,
                "referenced_works": [],
            }
            if doi:
                pending_cr_fallbacks.append((src_id, doi))

        nodes_map[src_id] = node_obj
        crawled_node_ids.add(src_id)
        crawled_meta.append({"no": idx, "src_id": src_id, "row": row})
        log(f"[{idx:02d}/{len(crawled_rows):02d}] {title[:55]}... -> {len(node_obj['referenced_works'])} ref OpenAlex")

    # 2. Fallback Crossref untuk artikel yang belum punya referensi di OpenAlex
    if pending_cr_fallbacks:
        log(f"Mengecek fallback Crossref untuk {len(pending_cr_fallbacks)} artikel...")
        for src_id, doi in pending_cr_fallbacks:
            cr_refs = fetch_crossref_references(session, doi)
            if cr_refs:
                for ref_obj in cr_refs:
                    # Jika referensi punya DOI, cek apakah sama dengan node yang sudah ada
                    matched_id = None
                    if ref_obj["doi"]:
                        for eid, enode in nodes_map.items():
                            if enode.get("doi") == ref_obj["doi"]:
                                matched_id = eid
                                break
                    rid = matched_id or ref_obj["id"]
                    if rid not in nodes_map:
                        nodes_map[rid] = {
                            **ref_obj,
                            "id": rid,
                            "source_db": "Crossref Reference",
                            "is_crawled": False,
                            "cited_by_global": 0,
                        }
                    raw_edges.append((src_id, rid, "Crossref"))
                log(f"  Crossref fallback ({doi}): +{len(cr_refs)} referensi")
            time.sleep(0.15)

    # 3. Ambil metadata lengkap seluruh referensi OpenAlex secara batch
    missing_oa_ids = [rid for rid in all_ref_openalex_ids if rid not in nodes_map]
    log(f"Mengunduh metadata {len(set(missing_oa_ids))} referensi unik secara batch dari OpenAlex...")
    batch_meta = fetch_openalex_batch(session, missing_oa_ids)

    for rid, pdata in batch_meta.items():
        if rid not in nodes_map:
            nodes_map[rid] = {
                **pdata,
                "source_db": "OpenAlex Reference",
                "is_crawled": False,
                "cited_by_global": pdata["cited_by_count"],
            }

    # 4. Deteksi sitasi silang antar-semua paper di dalam nodes_map (Cross-Citations!)
    existing_edge_set = {(u, v) for u, v, _ in raw_edges}
    cross_count = 0
    all_node_ids = set(nodes_map.keys())
    for nid, ndata in list(nodes_map.items()):
        for target_id in ndata.get("referenced_works") or []:
            if target_id in all_node_ids and target_id != nid and (nid, target_id) not in existing_edge_set:
                raw_edges.append((nid, target_id, "Sitasi Silang Internal"))
                existing_edge_set.add((nid, target_id))
                cross_count += 1
    log(f"Sitasi silang antar-referensi terdeteksi: {cross_count} relasi tambahan")

    # 5. Deduplikasi edges & susun output CSV / JSON
    final_edges: list[dict] = []
    seen_edges: set[tuple[str, str]] = set()
    ref_count_by_src: dict[str, int] = {}

    for u, v, api_src in raw_edges:
        if u == v or u not in nodes_map or v not in nodes_map:
            continue
        if (u, v) in seen_edges:
            continue
        seen_edges.add((u, v))
        ref_count_by_src[u] = ref_count_by_src.get(u, 0) + 1
        final_edges.append({
            "source_id": u,
            "target_id": v,
            "extraction_source": api_src,
        })

    # Simpan jurnal_crawled.csv
    crawled_out_rows = []
    for item in crawled_meta:
        sid = item["src_id"]
        n = nodes_map[sid]
        crawled_out_rows.append({
            "No": item["no"],
            "Database_Sumber": n.get("source_db", ""),
            "Judul_Jurnal": n.get("title", ""),
            "Penulis": n.get("authors", ""),
            "Tahun": n.get("year", ""),
            "Nama_Penerbit_Jurnal": n.get("journal", ""),
            "DOI": n.get("doi", ""),
            "Jumlah_Referensi_Terekstrak": ref_count_by_src.get(sid, 0),
            "Sitasi_Global_OpenAlex": n.get("cited_by_global", 0),
        })

    with open(out_dir / "jurnal_crawled.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(crawled_out_rows[0].keys()))
        w.writeheader()
        w.writerows(crawled_out_rows)

    # Simpan referensi_per_jurnal.csv
    ref_out_rows = []
    for e in final_edges:
        src = nodes_map[e["source_id"]]
        dst = nodes_map[e["target_id"]]
        ref_out_rows.append({
            "Judul_Jurnal_Asal": src.get("title", ""),
            "Tahun_Asal": src.get("year", ""),
            "DOI_Asal": src.get("doi", ""),
            "Judul_Referensi_Dikutip": dst.get("title", ""),
            "Penulis_Referensi": dst.get("authors", ""),
            "Tahun_Referensi": dst.get("year", ""),
            "Wadah_Jurnal_Referensi": dst.get("journal", ""),
            "DOI_Referensi": dst.get("doi", ""),
            "Sumber_Ekstraksi": e["extraction_source"],
        })

    with open(out_dir / "referensi_per_jurnal.csv", "w", encoding="utf-8-sig", newline="") as f:
        fieldnames = [
            "Judul_Jurnal_Asal", "Tahun_Asal", "DOI_Asal",
            "Judul_Referensi_Dikutip", "Penulis_Referensi", "Tahun_Referensi",
            "Wadah_Jurnal_Referensi", "DOI_Referensi", "Sumber_Ekstraksi",
        ]
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(ref_out_rows)

    # Simpan citation_network_data.json untuk build_citation_graph.py
    serializable_nodes = {}
    for nid, ndata in nodes_map.items():
        copy_n = dict(ndata)
        copy_n.pop("referenced_works", None)
        serializable_nodes[nid] = copy_n

    payload = {
        "generated_at": dt.datetime.now().isoformat(),
        "total_crawled": len(crawled_meta),
        "total_nodes": len(serializable_nodes),
        "total_edges": len(final_edges),
        "nodes": serializable_nodes,
        "edges": final_edges,
    }
    (out_dir / "citation_network_data.json").write_text(
        json.dumps(payload, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )

    log("=" * 60)
    log("SELESAI EKSTRAKSI REFERENSI")
    log(f"  Jurnal hasil crawling : {len(crawled_meta)}")
    log(f"  Total simpul unik     : {len(serializable_nodes)}")
    log(f"  Total relasi sitasi   : {len(final_edges)}")
    log(f"  File output           : {out_dir}")


if __name__ == "__main__":
    main()
