# =============================================================================
# kueri.py — Kueri pencarian SLR (dibaca otomatis oleh slr_fetch.py)
# SUMBER KATA KUNCI: file "Kata Kunci baru.txt" (3 kelompok kata kunci, digabung dengan AND)
# Tulis kueri seperti biasa: tanda kutip ganda di dalam kueri TIDAK perlu di-escape.
# Setiap baris diapit tanda kutip tunggal '...', dan baris-baris itu otomatis tersambung.
# Jangan lupa spasi di akhir baris (sebelum tanda kutip penutup) agar kata tidak menempel.
# =============================================================================

TAHUN_MULAI = 2016
TAHUN_AKHIR = 2026

# --- Scopus (LIMIT-TO tidak berlaku di API; pakai DOCTYPE() dan LANGUAGE()) ---
SCOPUS = (
    'TITLE-ABS-KEY((“Augmented Reality” OR “3D Visualization” OR “Interactive Learning Media” OR “Mobile Learning”) '
    'AND (“Circulatory System” OR “Cardiovascular System” OR “Heart Anatomy” OR heart) '
    'AND (“Educational Technology” OR “Biology Learning” OR “Learning Assessment” OR “Evaluation Quiz” '
    'OR education OR learning OR teaching OR quiz OR assessment)) '
    'AND (DOCTYPE(ar) OR DOCTYPE(cp)) AND LANGUAGE(english)'
).replace('“', '"').replace('”', '"')

# --- Web of Science (TS = Topic) ---
WOS = (
    'TS=(“Augmented Reality” OR “3D Visualization” OR “Interactive Learning Media”) '
    'AND TS=(“Circulatory System” OR “Cardiovascular System” OR “Heart Anatomy” OR heart) '
    'AND TS=(“Educational Technology” OR “Biology Learning” OR “Learning Assessment” OR “Evaluation Quiz” '
    'OR education OR learning OR teaching OR quiz OR assessment)'
).replace('“', '"').replace('”', '"')

# --- ScienceDirect: API hanya punya field "title" (judul) dan "qs" (isi lengkap),
#     masing-masing maks 250 karakter, jadi 5 kelompok kata kunci dibagi ke 2 kueri.
#     Hasil kedua kueri digabung dan duplikatnya dihapus otomatis.
SCIENCEDIRECT = [
    {   # Kueri 1: judul memuat pendekatan AR/edukasi dan isi memuat materi serta asesmen
        "title": (
            '“Augmented Reality” OR “3D Visualization”'
        ).replace('“', '"').replace('”', '"'),
        "qs": (
            '(“Circulatory System” OR “Cardiovascular System” OR “Heart Anatomy” OR heart) '
            'AND (education OR learning OR teaching OR quiz OR assessment)'
        ).replace('“', '"').replace('”', '"'),
    },
    {   # Kueri 2: judul memuat materi biologi dan isi memuat pendekatan, visualisasi, asesmen
        "title": (
            '“Circulatory System” OR “Cardiovascular System” OR “Heart Anatomy” OR heart'
        ).replace('“', '"').replace('”', '"'),
        "qs": (
            '(“Augmented Reality” OR “3D Visualization” OR “Interactive Learning Media” '
            'OR “Educational Technology”) '
            'AND (education OR learning OR teaching OR quiz OR assessment)'
        ).replace('“', '"').replace('”', '"'),
    },
]
