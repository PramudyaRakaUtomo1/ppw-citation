# Ketentuan Proyek Web Crawling dan Analisis PageRank

## 1. Tujuan

Membangun aplikasi web yang dapat mengambil halaman dari sebuah website awal, mengekstrak dan mengunjungi tautan di dalamnya sesuai batas kedalaman, membentuk graf hubungan antarhalaman, menghitung PageRank setiap halaman, dan menampilkan 10 halaman dengan nilai PageRank tertinggi.

Website Universitas Trunojoyo Madura dapat digunakan sebagai website awal pengujian. URL awal dimasukkan oleh pengguna dan tidak ditanam permanen di aplikasi.

## 2. Alur penggunaan

1. Pengguna memasukkan URL awal website.
2. Pengguna menentukan kedalaman crawling.
3. Sistem memeriksa URL dan kebijakan `robots.txt` website.
4. Sistem mengambil halaman HTML awal dan mengekstrak tautan.
5. Sistem mengunjungi semua tautan unik yang memenuhi aturan dan mengekstrak tautan kembali hingga antrean habis atau batas kedalaman tercapai.
6. Sistem menyusun graf berarah dari halaman yang berhasil dikunjungi dan hubungan tautannya.
7. Sistem menghitung PageRank, mengurutkan halaman, lalu menampilkan 10 halaman dengan skor tertinggi.
8. Pengguna dapat melihat graf serta mengekspor hasilnya.

## 3. Ketentuan fungsional

### KF-01 — URL awal

- Pengguna harus memasukkan URL lengkap dengan skema `http://` atau `https://`.
- Sistem harus menolak URL tidak valid dan alamat yang tidak aman untuk diakses crawler.
- Website awal boleh diganti tanpa mengubah kode aplikasi.

### KF-02 — Kedalaman crawling

- Pengguna dapat menentukan kedalaman crawling.
- Kedalaman `0` berarti hanya halaman awal; kedalaman `1` berarti halaman awal dan tautan langsungnya; kedalaman berikutnya mengikuti aturan yang sama.
- Tidak ada batas jumlah halaman; sistem memproses semua tautan unik yang ditemukan dalam kedalaman yang dipilih.
- Crawling berhenti ketika antrean tautan habis atau kedalaman maksimum tercapai.

### KF-03 — Ekstraksi tautan

- Sistem mengekstrak tautan dari dokumen HTML.
- Tautan relatif harus diselesaikan menjadi URL yang lengkap.
- Fragmen URL seperti `#bagian` diabaikan dan URL duplikat tidak dikunjungi berulang.
- Halaman non-HTML, tautan rusak, dan kegagalan HTTP dicatat sebagai kendala; sistem tetap memproses halaman lain yang dapat diakses.
- Cakupan crawling meliputi domain terdaftar website awal beserta semua subdomainnya, berdasarkan daftar public suffix (termasuk suffix privat). Tautan ke domain lain tidak diikuti.

### KF-04 — Pembentukan graf

- Setiap halaman HTML yang berhasil dikunjungi menjadi simpul (*node*).
- Setiap tautan dari satu halaman ke halaman lain yang juga berhasil dikunjungi menjadi sisi berarah (*edge*).
- Graf harus menunjukkan hubungan halaman sumber dan halaman tujuan.
- Sistem menampilkan jumlah halaman dan jumlah hubungan yang berhasil dipetakan.

### KF-05 — Perhitungan PageRank

- Sistem menghitung PageRank dari graf hasil crawling, bukan dari seluruh tautan internet.
- Perhitungan menggunakan damping factor `0,85` dan berhenti setelah konvergen atau mencapai batas iterasi.
- Halaman tanpa tautan keluar diperlakukan sebagai simpul *dangling* dengan bobotnya dibagikan merata ke seluruh halaman pada graf.
- Skor seluruh halaman dinormalisasi agar jumlah skornya mendekati `1`.

### KF-06 — Peringkat 10 teratas

- Sistem mengurutkan halaman berdasarkan skor PageRank tertinggi.
- Sistem menampilkan maksimal 10 halaman, berurutan dari peringkat 1 sampai 10.
- Setiap baris peringkat menampilkan nomor, judul halaman, URL, dan skor PageRank.
- Jika jumlah halaman kurang dari 10, sistem menampilkan semua halaman yang tersedia.
- Jika skor sama, urutan dibuat konsisten dengan mengurutkan URL secara alfabetis.

### KF-07 — Visualisasi dan ekspor

- Graf menampilkan simpul halaman dan sisi tautan.
- Pengguna dapat mencari halaman dan mengubah tata letak graf.
- Pengguna dapat mengekspor graf untuk analisis lanjutan, sekurang-kurangnya dalam format GEXF.

### KF-08 — Status dan kendala

- Sistem menampilkan status/progres crawling.
- Sistem menampilkan pesan yang dapat dipahami jika URL ditolak, crawling gagal, atau website membatasi akses.
- Kegagalan pada satu halaman tidak boleh menghapus hasil halaman lain yang telah berhasil diproses.

## 4. Ketentuan etika dan keselamatan crawling

- Sistem wajib memeriksa dan mematuhi `robots.txt`.
- Sistem memberi jeda setidaknya satu detik antarpermintaan halaman, atau jeda lebih lama jika ditentukan oleh `robots.txt`.
- Sistem hanya mengambil konten yang diperlukan untuk ekstraksi tautan dan analisis.
- Sistem tidak mencoba melewati login, CAPTCHA, paywall, atau pembatasan akses website.
- Crawling harus dihentikan jika website menolak permintaan atau meminta penghentian.

## 5. Ketentuan deployment

- Aplikasi dapat dijalankan pada server laboratorium dan diakses melalui jaringan yang ditentukan.
- Port aplikasi hanya dibuka untuk jaringan yang memerlukan akses.
- Untuk penggunaan di luar jaringan internal, aplikasi harus diletakkan di belakang HTTPS dan kontrol akses.
- Admin server bertanggung jawab memastikan server, firewall, dan proses aplikasi berjalan saat demonstrasi/pengumpulan.

## 6. Kriteria penerimaan

Proyek dinyatakan memenuhi ketentuan apabila:

1. Pengguna dapat memasukkan URL awal dan menentukan kedalaman crawling.
2. Crawler mengambil semua halaman yang ditemukan dalam kedalaman tersebut tanpa batas jumlah halaman.
3. Tautan yang diekstrak menghasilkan graf dengan node dan edge yang sesuai.
4. PageRank dapat dihitung untuk setiap node; jumlah skor mendekati `1`.
5. Hasil menampilkan peringkat maksimal 10 URL dengan skor tertinggi dan nilai PageRank-nya.
6. Graf dan hasil peringkat tetap tersedia ketika sebagian halaman gagal diakses.
7. Crawling mengikuti `robots.txt`, jeda permintaan, dan pembatasan akses yang ditetapkan.
8. Aplikasi dapat dijalankan di server laboratorium dan dibuka dari perangkat pada jaringan yang diizinkan.

## 7. Asumsi dan batasan awal

- Unit analisis pada tahap pertama adalah halaman/URL, bukan pemeringkatan seluruh domain di internet.
- Cakupan awal adalah satu domain terdaftar beserta subdomainnya; tautan eksternal tidak dirayapi.
- Hasil PageRank bergantung pada halaman yang berhasil dikunjungi dan batas crawling yang dipilih.
- Halaman yang dirender sepenuhnya oleh JavaScript mungkin tidak menyediakan tautan dalam HTML yang diterima crawler.
- Peringkat PageRank adalah kepentingan relatif dalam graf hasil crawling, bukan penilaian mutu atau kebenaran isi website.
