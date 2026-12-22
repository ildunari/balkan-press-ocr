# National Library of Montenegro (`dlib.me`) — 19 Complete Issues (98 Pages)

Complete dual-layer Vision OCR transcriptions (Schema `1.1`, dialect-faithful) and untruncated full-sequence baseline comparisons for 19 historical Montenegrin newspaper issues (*Глас Црногорца*, *Слободна мисао*, *Зета*, 1875–1940).

- **Total clean words:** **203,969** (1,262,281 Unicode characters)
- **Baseline comparison (full-sequence Levenshtein vs. Vision transcript, not human ground truth):** multiset word overlap **74.43%** (25.57% unmatched), character disagreement **71.48%**, word disagreement **94.79%**
- **Mixed-script / alphanumeric noise:** reduced **98.43%** (`0.467%` → **`0.007%`**; 163 genuine Russian/archaic tokens tracked separately)
- **Full searchable Unicode PDFs (`v1.1.0`, 98/98 exact 3-mode `pdftotext` parity, 100.00% recovery, 0 OOB):** [Download from GitHub Releases](https://github.com/ildunari/balkan-press-ocr/releases/latest)

| Slug | Title | Pages | Words | Overlap | Char Diff | Mixed Old→New | PDF Rec. | Files |
|---|---|---:|---:|---:|---:|---:|---:|---|
| `gc-1875-04-28` | Glas Crnogorca (Cetinje, Apr 28, 1875 OS) | 4 | 7,120 | 0.0% | 100.0% | 0.00% → 0.000% | 100.00% | [TXT](gc-1875-04-28/gc-1875-04-28_full_text.txt) · [JSON](gc-1875-04-28/gc-1875-04-28_ocr.json) |
| `gc-1879-01-27` | Glas Crnogorca (Cetinje, Jan 27, 1879 OS — Year VIII, No. 3) | 4 | 7,260 | 54.8% | 73.7% | 1.24% → 0.000% | 100.00% | [TXT](gc-1879-01-27/gc-1879-01-27_full_text.txt) · [JSON](gc-1879-01-27/gc-1879-01-27_ocr.json) |
| `gc-1880-02-23` | Glas Crnogorca (Cetinje, Feb 23, 1880 OS) | 4 | 10,732 | 48.9% | 80.1% | 0.71% → 0.000% | 100.00% | [TXT](gc-1880-02-23/gc-1880-02-23_full_text.txt) · [JSON](gc-1880-02-23/gc-1880-02-23_ocr.json) |
| `gc-1890-03-18` | Glas Crnogorca (Cetinje, Mar 18, 1890 OS — Year XIX, No. 12) | 4 | 8,057 | 76.1% | 54.4% | 0.68% → 0.074% | 100.00% | [TXT](gc-1890-03-18/gc-1890-03-18_full_text.txt) · [JSON](gc-1890-03-18/gc-1890-03-18_ocr.json) |
| `gc-1903-01-11` | Glas Crnogorca (Cetinje, Jan 11, 1903 OS — Year XXXII, No. 3) | 4 | 7,692 | 83.7% | 59.5% | 0.35% → 0.000% | 100.00% | [TXT](gc-1903-01-11/gc-1903-01-11_full_text.txt) · [JSON](gc-1903-01-11/gc-1903-01-11_ocr.json) |
| `gc-1903-03-15` | Glas Crnogorca (Cetinje, Mar 15, 1903 OS) | 4 | 9,738 | 80.7% | 60.9% | 0.28% → 0.000% | 100.00% | [TXT](gc-1903-03-15/gc-1903-03-15_full_text.txt) · [JSON](gc-1903-03-15/gc-1903-03-15_ocr.json) |
| `gc-1910-06-19` | Glas Crnogorca (Cetinje, Jun 19, 1910 OS — Year XXXIX, No. 27) | 6 | 13,251 | 87.9% | 56.1% | 0.73% → 0.068% | 100.00% | [TXT](gc-1910-06-19/gc-1910-06-19_full_text.txt) · [JSON](gc-1910-06-19/gc-1910-06-19_ocr.json) |
| `gc-1915-02-28` | Glas Crnogorca (Cetinje, Feb 28, 1915 OS) | 4 | 8,745 | 89.2% | 77.1% | 0.43% → 0.000% | 100.00% | [TXT](gc-1915-02-28/gc-1915-02-28_full_text.txt) · [JSON](gc-1915-02-28/gc-1915-02-28_ocr.json) |
| `sm-1922-09-25` | Slobodna misao (Nikšić, Sep 25, 1922 — Year I, No. 2) | 4 | 5,540 | 84.8% | 61.5% | 0.27% → 0.000% | 100.00% | [TXT](sm-1922-09-25/sm-1922-09-25_full_text.txt) · [JSON](sm-1922-09-25/sm-1922-09-25_ocr.json) |
| `sm-1929-04-07` | Slobodna misao (Nikšić, Apr 7, 1929 — Year VIII, No. 344) | 6 | 8,045 | 55.1% | 64.0% | 0.63% → 0.000% | 100.00% | [TXT](sm-1929-04-07/sm-1929-04-07_full_text.txt) · [JSON](sm-1929-04-07/sm-1929-04-07_ocr.json) |
| `zeta-1930-10-26` | Zeta (Podgorica, Oct 26, 1930 — No. 23) | 6 | 5,999 | 88.2% | 32.9% | 0.38% → 0.000% | 100.00% | [TXT](zeta-1930-10-26/zeta-1930-10-26_full_text.txt) · [JSON](zeta-1930-10-26/zeta-1930-10-26_ocr.json) |
| `sm-1931-01-18` | Slobodna misao (Nikšić, Jan 18, 1931 — No. 3) | 6 | 12,704 | 77.1% | 70.0% | 0.31% → 0.000% | 100.00% | [TXT](sm-1931-01-18/sm-1931-01-18_full_text.txt) · [JSON](sm-1931-01-18/sm-1931-01-18_ocr.json) |
| `sm-1932-07-24` | Slobodna misao (Nikšić, Jul 24, 1932 — Year XI, No. 28) | 6 | 13,157 | 80.2% | 75.9% | 0.32% → 0.000% | 100.00% | [TXT](sm-1932-07-24/sm-1932-07-24_full_text.txt) · [JSON](sm-1932-07-24/sm-1932-07-24_ocr.json) |
| `sm-1933-03-26` | Slobodna misao (Nikšić, Mar 26, 1933 — No. 12) | 6 | 13,907 | 77.9% | 78.0% | 0.41% → 0.000% | 100.00% | [TXT](sm-1933-03-26/sm-1933-03-26_full_text.txt) · [JSON](sm-1933-03-26/sm-1933-03-26_ocr.json) |
| `sm-1933-08-06` | Slobodna misao (Nikšić, Aug 6, 1933 — No. 29) | 6 | 14,320 | 77.2% | 75.2% | 0.33% → 0.000% | 100.00% | [TXT](sm-1933-08-06/sm-1933-08-06_full_text.txt) · [JSON](sm-1933-08-06/sm-1933-08-06_ocr.json) |
| `sm-1934-01-28` | Slobodna misao (Nikšić, Jan 28, 1934 — No. 4) | 6 | 13,987 | 80.0% | 76.6% | 0.34% → 0.000% | 100.00% | [TXT](sm-1934-01-28/sm-1934-01-28_full_text.txt) · [JSON](sm-1934-01-28/sm-1934-01-28_ocr.json) |
| `sm-1936-01-19` | Slobodna misao (Nikšić, Jan 19, 1936 — No. 3) | 6 | 14,674 | 80.4% | 77.0% | 0.32% → 0.000% | 100.00% | [TXT](sm-1936-01-19/sm-1936-01-19_full_text.txt) · [JSON](sm-1936-01-19/sm-1936-01-19_ocr.json) |
| `sm-1936-05-03` | Slobodna misao (Nikšić, May 3, 1936 — Year XV, No. 18) | 6 | 14,434 | 81.4% | 77.4% | 0.26% → 0.000% | 100.00% | [TXT](sm-1936-05-03/sm-1936-05-03_full_text.txt) · [JSON](sm-1936-05-03/sm-1936-05-03_ocr.json) |
| `sm-1940-12-15` | Slobodna misao (Nikšić, Dec 15, 1940 — Year XVIII, No. 43) | 6 | 14,607 | 77.4% | 79.2% | 0.62% → 0.000% | 100.00% | [TXT](sm-1940-12-15/sm-1940-12-15_full_text.txt) · [JSON](sm-1940-12-15/sm-1940-12-15_ocr.json) |
