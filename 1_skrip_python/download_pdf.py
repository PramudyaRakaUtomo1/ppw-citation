import csv
import os
import re
import time
import requests

# --- KONFIGURASI ---
INPUT_CSV = os.path.join("hasil_slr", "hasil_gabungan.csv")
OUTPUT_PDF_DIR = os.path.join("hasil_slr", "pdf_terunduh")
FAILED_LOG_CSV = os.path.join("hasil_slr", "pdf_gagal_download.csv")
EMAIL_KONTAK = "210411100058@student.trunojoyo.ac.id"

# Batasi rentang baris jika ingin dibagi antar mahasiswa (misal: MULAI_BARIS = 0, AKHIR_BARIS = 100)
# Set AKHIR_BARIS = None untuk memproses semua baris
MULAI_BARIS = 0
AKHIR_BARIS = None

HEADERS = {
    "User-Agent": (
        f"Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        f"SLR-Downloader/1.0 (mailto:{EMAIL_KONTAK})"
    )
}


def bersihkan_nama_file(teks: str, maks_panjang: int = 90) -> str:
    teks = re.sub(r'[\\/*?:"<>|]', "", str(teks or "")).strip()
    teks = re.sub(r"\s+", "_", teks)
    return teks[:maks_panjang] if teks else "tanpa_judul"


def normalisasi_doi(doi: str) -> str:
    doi = str(doi or "").strip()
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", doi, flags=re.IGNORECASE)
    return doi.strip()


def cari_url_pdf_dari_openalex(doi: str) -> list[str]:
    if not doi:
        return []
    url = f"https://api.openalex.org/works/https://doi.org/{doi}"
    params = {"mailto": EMAIL_KONTAK}
    try:
        resp = requests.get(url, params=params, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            return []
        data = resp.json()

        kandidat_urls = []
        best_oa = data.get("best_oa_location") or {}
        if best_oa.get("pdf_url"):
            kandidat_urls.append(best_oa["pdf_url"])

        for loc in data.get("locations") or []:
            if loc.get("pdf_url"):
                kandidat_urls.append(loc["pdf_url"])

        # oa_url dapat berupa halaman artikel; coba setelah tautan PDF langsung.
        oa = data.get("open_access") or {}
        if oa.get("oa_url"):
            kandidat_urls.append(oa["oa_url"])

        return list(dict.fromkeys(kandidat_urls))
    except requests.RequestException:
        return []


def cari_url_pdf_dari_crossref(doi: str) -> list[str]:
    if not doi:
        return []
    url = f"https://api.crossref.org/works/{doi}"
    try:
        resp = requests.get(url, headers=HEADERS, timeout=20)
        if resp.status_code != 200:
            return []
        message = resp.json().get("message") or {}
        kandidat_urls = []
        for link in message.get("link") or []:
            content_type = (link.get("content-type") or "").split(";", 1)[0].strip().lower()
            if content_type == "application/pdf" and link.get("URL"):
                kandidat_urls.append(link["URL"])
        return list(dict.fromkeys(kandidat_urls))
    except requests.RequestException:
        return []


def coba_unduh_pdf(url: str, tujuan_file: str) -> tuple[bool, str]:
    if not url:
        return False, "Tidak ada URL PDF"
    try:
        with requests.get(url, headers=HEADERS, timeout=30, allow_redirects=True, stream=True) as resp:
            if not 200 <= resp.status_code < 300:
                return False, f"HTTP {resp.status_code}"

            content_type = (resp.headers.get("Content-Type") or "").lower()
            first_chunk = next(resp.iter_content(chunk_size=1024), b"")

            # Jangan simpan halaman HTML hanya karena server mengirim Content-Type PDF.
            is_pdf = b"%PDF-" in first_chunk[:1024]
            if not is_pdf:
                return False, f"Bukan PDF langsung (Content-Type: {content_type or 'tidak diketahui'})"

            with open(tujuan_file, "wb") as f:
                f.write(first_chunk)
                for chunk in resp.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)

        if os.path.getsize(tujuan_file) < 2048:
            os.remove(tujuan_file)
            return False, "Ukuran file terlalu kecil / tidak valid"

        return True, "Berhasil"
    except requests.RequestException as e:
        if os.path.exists(tujuan_file):
            os.remove(tujuan_file)
        return False, f"Error jaringan: {e}"


def deteksi_kolom(baris: dict, kandidat: list[str]) -> str:
    for k in baris.keys():
        if k.lower().strip() in [c.lower() for c in kandidat]:
            return (baris.get(k) or "").strip()
    return ""


def main():
    if not os.path.exists(INPUT_CSV):
        print(f"File tidak ditemukan: {INPUT_CSV}")
        return

    os.makedirs(OUTPUT_PDF_DIR, exist_ok=True)

    with open(INPUT_CSV, mode="r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        semua_baris = list(reader)

    target_baris = semua_baris[MULAI_BARIS:AKHIR_BARIS]
    gagal_list = []
    berhasil_count = 0

    print(f"Memproses {len(target_baris)} referensi dari {INPUT_CSV}...\n")

    for idx, baris in enumerate(target_baris, start=MULAI_BARIS + 1):
        judul = deteksi_kolom(baris, ["title", "judul", "document title", "article title"])
        doi = normalisasi_doi(deteksi_kolom(baris, ["doi", "di"]))
        tahun = deteksi_kolom(baris, ["year", "tahun", "publication year"])
        url_awal = deteksi_kolom(baris, ["url", "link", "pdf_url", "source_url"])

        nama_dasar = f"{idx:04d}_{bersihkan_nama_file(tahun)}_{bersihkan_nama_file(judul, 70)}"
        path_pdf = os.path.join(OUTPUT_PDF_DIR, f"{nama_dasar}.pdf")

        if os.path.exists(path_pdf):
            print(f"[{idx}] Sudah ada, lewati: {nama_dasar}.pdf")
            berhasil_count += 1
            continue

        kandidat_urls = []
        if url_awal:
            kandidat_urls.append(url_awal)

        for oa_pdf in cari_url_pdf_dari_openalex(doi):
            if oa_pdf not in kandidat_urls:
                kandidat_urls.append(oa_pdf)

        for cr_pdf in cari_url_pdf_dari_crossref(doi):
            if cr_pdf not in kandidat_urls:
                kandidat_urls.append(cr_pdf)

        if doi:
            doi_url = f"https://doi.org/{doi}"
            if doi_url not in kandidat_urls:
                kandidat_urls.append(doi_url)

        terunduh = False
        alasan_terakhir = "Tidak dapat mengunduh PDF"

        for u in kandidat_urls:
            sukses, pesan = coba_unduh_pdf(u, path_pdf)
            if sukses:
                terunduh = True
                break
            alasan_terakhir = pesan

        if terunduh:
            berhasil_count += 1
            print(f"[{idx}] OK    -> {nama_dasar}.pdf")
        else:
            print(f"[{idx}] GAGAL -> {judul[:55]} ({alasan_terakhir})")
            gagal_list.append({
                "no_urut": idx,
                "tahun": tahun,
                "judul": judul,
                "doi": doi,
                "link_doi": f"https://doi.org/{doi}" if doi else "",
                "alasan_gagal": alasan_terakhir,
            })

        time.sleep(0.5)

    with open(FAILED_LOG_CSV, mode="w", encoding="utf-8-sig", newline="") as f:
        fieldnames = ["no_urut", "tahun", "judul", "doi", "link_doi", "alasan_gagal"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(gagal_list)

    print("\n=== RINGKASAN UNDUH PDF ===")
    print(f"Berhasil diunduh : {berhasil_count}")
    print(f"Gagal / Perlu cek : {len(gagal_list)}")
    print(f"Folder PDF      : {OUTPUT_PDF_DIR}")
    print(f"Daftar gagal    : {FAILED_LOG_CSV}")


if __name__ == "__main__":
    main()