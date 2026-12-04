# Tool pembasmi judi

Dua tool dalam satu menu terminal:

- `tools2_carijudi` mengumpulkan kandidat domain (blocklist publik atau pencarian Bing).
- `tools_cekjudi` memeriksa satu atau banyak domain, lalu menilai indikasinya.

## Jalankan di windows powershell

```powershell
git clone https://github.com/frizzzyz/tool-pembasmi-judi
cd tool_pembasmi_judi
python menu.py
```

Kebutuhan: Python 3.10+. Untuk pemeriksaan, `httpx` dan `beautifulsoup4` (menu
menawarkan pemasangan otomatis). Render JavaScript mendukung pilihan browser
`auto`, `firefox`, `chrome`, dan `edge` (opsi `--browser` pada `cek_judi.py` atau
lewat menu/GUI). Khusus **Firefox**, diperlukan library `selenium` (menu juga
menawarkan pemasangan otomatis).

## Alur

1. **Cek domain**: tempel domain atau URL, satu per baris, baris kosong untuk selesai.
2. **Cek dari file**: satu domain per baris.
3. **Cari website, simpan ke TXT**: kata kunci dikirim ke Bing, hasil disimpan ke
   file TXT yang kamu tentukan (default `kandidat-YYYY-MM-DD.txt`).
4. **Perbarui blocklist**: unduh ulang daftar rujukan publik.
5. **Cari, simpan ke TXT, lalu cek**: pencarian disimpan dulu, lalu ditanya mau
   langsung diperiksa atau tidak.

Setelah pemeriksaan, ringkasan menampilkan jumlah per verdict dan 15 domain
dengan skor tertinggi. Hasil lengkap tersimpan sebagai CSV.

## Batas

Skor adalah triase, bukan bukti. Situs dengan proteksi bot bisa gagal dibaca.
Keputusan hukum tetap di otoritas.

## disclaimer

ini adalah tool opensource yang kalian juga bisa ikut kembangkan agar nantinya bisa lebih baik lagi
