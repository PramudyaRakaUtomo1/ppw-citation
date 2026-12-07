# Web Crawling & Analisis PageRank

Aplikasi web untuk mengambil tautan pada website, menggambarkan hubungan antarhalaman, dan mengurutkan halaman menggunakan PageRank.

Ketentuan dan kriteria penerimaan proyek tersedia di [KETENTUAN_PROYEK.md](./KETENTUAN_PROYEK.md).

## Menjalankan di komputer

Pastikan Python 3.10 atau lebih baru tersedia. Dari folder proyek, instal dependensi lalu jalankan:

```powershell
py -m pip install -r requirements.txt
py server.py
```

Buka `http://127.0.0.1:8000` di browser.

## Menjalankan pada server lab

Untuk akses dari perangkat lain di jaringan lab, atur alamat bind dan port sebelum menjalankan:

```powershell
py -m pip install -r requirements.txt
$env:HOST = "0.0.0.0"
$env:PORT = "8000"
py server.py
```

Izinkan port tersebut hanya pada firewall jaringan lab, lalu akses `http://<alamat-server>:8000`. Server ini belum memiliki autentikasi atau TLS; jangan publikasikan ke internet atau jaringan yang tidak tepercaya. Untuk deployment permanen, letakkan di belakang reverse proxy dengan TLS dan kontrol akses.

## Menggunakan aplikasi

1. Masukkan URL lengkap `http://` atau `https://`.
2. Pilih kedalaman tautan (maksimum 3); jumlah halaman tidak dibatasi.
3. Jalankan crawling. Hasil menampilkan graf tautan, PageRank, dan maksimal 10 halaman dengan skor tertinggi. Arahkan kursor ke node untuk menampilkan judul, menandai node tetangga, dan menegaskan tautan yang terhubung. Klik node untuk detail PageRank.
4. Geser graf dengan menarik area kosong atau garis. Zoom dengan roda mouse atau tombol `+`/`−`; tombol `Reset` mengembalikan skala ke 100%.
5. Graf bergerak dengan animasi ringan; animasi otomatis dinonaktifkan jika pengaturan perangkat meminta pengurangan gerakan.

Crawler mengikuti semua tautan unik pada domain terdaftar awal beserta subdomainnya (mengacu pada public suffix list) hingga kedalaman yang dipilih; tautan ke domain lain tidak diikuti. Crawler hanya mengakses alamat IP publik melalui port HTTP/HTTPS standar, membaca kebijakan `robots.txt` untuk setiap host, memberi jeda minimal satu detik antarhalaman per host, dan membatasi ukuran dokumen. Jumlah halaman tidak dibatasi sehingga situs besar atau kedalaman tinggi dapat membutuhkan waktu lama. Catatan tautan non-HTML, tautan yang diblokir, atau kegagalan HTTP dapat dibuka dari ringkasan di kiri bawah hasil graf.

PageRank dihitung pada halaman HTML yang berhasil dikunjungi, dengan damping factor 0.85 dan pembagian bobot merata untuk halaman tanpa tautan keluar.

## Pengujian

```powershell
py -m unittest discover -s tests
```
