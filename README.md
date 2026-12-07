# Dashboard Analisis Sitasi dan Referensi

Proyek ini mengekstrak referensi dari PDF artikel hasil SLR, membentuk jaringan sitasi, dan menyajikan hasilnya dalam dashboard web interaktif.

## Fitur

- Visualisasi jaringan ko-sitasi jurnal.
- Visualisasi bibliographic coupling.
- Visualisasi sitasi berarah dari paper sumber ke referensi.
- Pencarian jurnal dan referensi, pengaturan jumlah simpul dan batas kekuatan hubungan.
- Tabel detail analisis serta tabel jurnal hasil crawling, referensi, dan peringkat graf.
- Unduh hasil tabel sebagai CSV.

## Struktur utama

```text
.
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── 1_skrip_python/
│   ├── analisis_citation.py
│   ├── dashboard_citation_template.html
│   └── hasil_slr/
│       ├── hasil_gabungan.csv
│       ├── pdf_terunduh/
│       └── analisis_citation/
└── 2_template_PRISMA/
```

Dashboard yang dijalankan Docker berasal dari:
`1_skrip_python/hasil_slr/analisis_citation/dashboard_citation.html`.

## Analisis data lokal

Gunakan Python 3.10 atau lebih baru. Dari root proyek, pasang dependensi:

```powershell
python -m pip install -r requirements.txt
```

Jalankan analisis dari folder skrip:

```powershell
Set-Location .\1_skrip_python
python .\analisis_citation.py --resolve-crossref
```

Opsi `--resolve-crossref` melengkapi metadata jurnal referensi yang memiliki DOI. Opsi ini memerlukan koneksi internet dan menggunakan cache lokal jika tersedia. PDF yang dianalisis dibaca dari `1_skrip_python/hasil_slr/pdf_terunduh/`.

Hasil analisis disimpan di `1_skrip_python/hasil_slr/analisis_citation/`, termasuk dashboard HTML, tabel CSV, graf GraphML, dan visualisasi.

Untuk melihat dashboard tanpa Docker:

```powershell
Set-Location .\1_skrip_python\hasil_slr\analisis_citation
python -m http.server 8503
```

Buka <http://localhost:8503/dashboard_citation.html>.

## Menjalankan dengan Docker

Pastikan Docker Desktop aktif. Jalankan perintah berikut dari root proyek:

```powershell
docker compose up -d --build
```

Buka <http://localhost:8503>. Docker menyajikan dashboard HTML yang sudah dibuat; analisis PDF tidak dijalankan ulang saat container dimulai.

### Menggunakan port host lain

Port container tetap `8503`. Untuk menghindari bentrok dengan aplikasi atau mahasiswa lain, ganti port host melalui environment variable:

```powershell
$env:DASHBOARD_PORT = "8504"
docker compose up -d --build
```

Dashboard kemudian tersedia di <http://localhost:8504>. Variabel tersebut hanya berlaku untuk sesi PowerShell saat ini.

Lihat log container:

```powershell
docker compose logs -f
```

Hentikan container:

```powershell
docker compose down
```

## Dependensi dan kredensial

`requirements.txt` berisi dependensi Python untuk skrip analisis dan aplikasi pendukung. Image dashboard statis menggunakan server HTTP bawaan Python sehingga tidak perlu memanggil layanan API ketika dijalankan.

Untuk crawling SLR, isi API key melalui environment variable PowerShell; jangan menaruh key di source code:

```powershell
$env:SCOPUS_API_KEY = "key-anda"
$env:WOS_API_KEY = "key-anda"
$env:OPENALEX_EMAIL = "email-anda"
```

PDF artikel dan cache diabaikan oleh Git melalui `.gitignore`. Pastikan kredensial dan data yang tidak boleh dibagikan tidak dimasukkan ke commit.
