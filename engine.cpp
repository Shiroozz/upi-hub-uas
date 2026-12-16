/*
 * engine.cpp — Core Academic Engine untuk UPI-Hub UAS (Pemrograman Dasar C++)
 *
 * Mengimplementasikan seluruh konsep Pemrograman Dasar secara nyata:
 *  1. Variabel, Tipe Data, Operator
 *  2. Percabangan (if, if-else, switch-case)
 *  3. Perulangan (for, while, do-while)
 *  4. Array 1D, Array 2D, dan Array Multidimensi
 *  5. Fungsi, Prosedur, dan String (termasuk pemotongan UTF-8 aman)
 *  6. Rekursif (Backtracking, Merge Sort, Binary Search, Levenshtein, DFS, Fuzzy Match)
 *  7. Pointer (struct pointer, swap pointer, passing baris array 2D tanpa mutasi)
 *
 * Mode eksekusi engine.exe:
 *  - engine.exe --json <file.tsv> [query]                  : Analisis penuh JSON untuk engine_bridge.py
 *  - engine.exe --whatif <file.tsv> <id> <+H> <+TH>        : Simulasi absen What-If via simulasiAbsenRow()
 *  - engine.exe [file.tsv]                                 : Mode CLI interaktif (otomatis muat data demo jika kosong)
 */

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

static const int MAX_MATKUL    = 40;
static const int MAX_PERTEMUAN = 24;
static const int MAX_TUGAS     = 512;
static const int MAX_MATERI    = 1024;
static const int MAX_SIM       = 10000;
static const int START_HOUR    = 7;   // Kuliah UPI mulai jam 07:00
static const int MAX_SLOTS     = 13;  // 07:00 s.d. 19:00 (13 slot jam)

// Urutan nilai UPI (A..E)
static const char* GRADE_NAMES[7] = {"A", "AB", "B", "BC", "C", "D", "E"};
static const char* DAY_NAMES[7]   = {"Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"};

// ------------------------------------------------------------------
// Struct Data Utama (diakses via Pointer)
// ------------------------------------------------------------------
struct Course {
    std::string id;
    std::string kode;
    std::string nama;
    int sks = 0;
    int min_pct = 75;
    int planned = 16;
    std::string grade;
    double komponen[4] = {90.0, 80.0, 75.0, 0.0}; // [0]=Absen, [1]=Tugas, [2]=UTS, [3]=UAS
    double bobot[4]    = {10.0, 25.0, 30.0, 35.0}; // default: 10, 25, 30, 35
    char meetings[MAX_PERTEMUAN];

    Course() {
        for (int i = 0; i < MAX_PERTEMUAN; i++) meetings[i] = '-';
    }
};

struct Tugas {
    std::string id;
    std::string judul;
    std::string course;
    int sks = 0;
    double hours_left = 0.0;
    int est_hours = 3;
    int done = 0;
    int week_idx = 0; // 0..15
    double priority_score = 0.0;
};

struct Materi {
    std::string judul;
    std::string course;
    std::string pertemuan;
    std::string url;
    std::string deskripsi;
};

struct GraphNode {
    int id;
    double x, y;
    double vx, vy;
    int degree;
};

static double finiteOr(double v, double fallback = 0.0) {
    return std::isfinite(v) ? v : fallback;
}

static char normalizeMeetingChar(char raw) {
    char c = (char)std::tolower((unsigned char)raw);
    if (c == 'h') return 'h';
    if (c == 'a' || c == 'i' || c == 's') return 'a';
    return '-';
}

// ------------------------------------------------------------------
// Fungsi & Prosedur Dasar: Konversi Nilai (switch-case), String, UTF-8
// ------------------------------------------------------------------
double gradeToPoints(const std::string& g) {
    std::string u;
    for (char c : g) u.push_back((char)std::toupper((unsigned char)c));
    if (u == "A")  return 4.0;
    if (u == "AB") return 3.5;
    if (u == "B")  return 3.0;
    if (u == "BC") return 2.5;
    if (u == "C")  return 2.0;
    if (u == "D")  return 1.0;
    if (u == "E")  return 0.0;
    return -1.0;
}

double gradeIndexToPoints(int idx) {
    switch (idx) {
        case 0: return 4.0; // A
        case 1: return 3.5; // AB
        case 2: return 3.0; // B
        case 3: return 2.5; // BC
        case 4: return 2.0; // C
        case 5: return 1.0; // D
        case 6: return 0.0; // E
        default: return 0.0;
    }
}

std::string scoreToGrade(double skor) {
    if (!std::isfinite(skor) || skor < 0.0) skor = 0.0;
    if (skor > 100.0) skor = 100.0;
    int bucket = (int)(skor / 5.0);
    switch (bucket) {
        case 20: case 19: case 18: case 17: return "A";   // >= 85
        case 16: case 15:                   return "AB";  // 75..84.9
        case 14: case 13:                   return "B";   // 65..74.9
        case 12:                            return "BC";  // 60..64.9
        case 11: case 10:                   return "C";   // 50..59.9
        case 9:  case 8:                    return "D";   // 40..49.9
        default:                            return "E";   // < 40
    }
}

double gradeTargetMinScore(const std::string& g) {
    char c1 = g.empty() ? 'E' : (char)std::toupper((unsigned char)g[0]);
    char c2 = g.size() > 1 ? (char)std::toupper((unsigned char)g[1]) : '\0';
    switch (c1) {
        case 'A': return (c2 == 'B') ? 75.0 : 85.0;
        case 'B': return (c2 == 'C') ? 60.0 : 65.0;
        case 'C': return 50.0;
        case 'D': return 40.0;
        default:  return 0.0;
    }
}

std::string toLowerStr(const std::string& s) {
    std::string out;
    out.reserve(s.size());
    for (char c : s) {
        out.push_back((char)std::tolower((unsigned char)c));
    }
    return out;
}

std::string trimStr(const std::string& s) {
    size_t a = 0;
    while (a < s.size() && std::isspace((unsigned char)s[a])) a++;
    size_t b = s.size();
    while (b > a && std::isspace((unsigned char)s[b - 1])) b--;
    return s.substr(a, b - a);
}

// Potong string UTF-8 secara aman di batas codepoint (tidak pernah membelah multi-byte UTF-8)
std::string utf8Truncate(const std::string& s, size_t maxBytes) {
    if (s.size() <= maxBytes) return s;
    size_t len = maxBytes;
    while (len > 0 && (((unsigned char)s[len] & 0xC0) == 0x80)) {
        len--;
    }
    return s.substr(0, len);
}

std::string jsonEscape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 8);
    for (unsigned char c : s) {
        switch (c) {
            case '"':  out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n";  break;
            case '\r': out += "\\r";  break;
            case '\t': out += "\\t";  break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    std::snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out.push_back((char)c);
                }
        }
    }
    return out;
}

static std::string cleanAlnumToken(const std::string& raw) {
    std::string tok;
    tok.reserve(raw.size());
    for (unsigned char ch : raw) {
        if (std::isalnum(ch)) tok.push_back((char)std::tolower(ch));
    }
    return tok;
}

// ------------------------------------------------------------------
// 1. GPA & SKS Target Optimizer (Backtracking Rekursif + Array 2D + Pointer)
// ------------------------------------------------------------------
struct ComboResult {
    int grades[MAX_MATKUL];
    double ipk;
    int effort; // jumlah poin usaha (A=6, AB=5, ..., E=0)
};

static void cariKombinasiRekursif(
    Course* courses,
    int n,
    int idx,
    double skenario[MAX_MATKUL][7],
    double histPoints,
    int histSks,
    double targetIpk,
    int currentGrades[MAX_MATKUL],
    double curPoints,
    int curSks,
    int curEffort,
    std::vector<ComboResult>& results,
    int maxResults
) {
    if ((int)results.size() >= maxResults) return;

    if (idx == n) {
        int totSks = histSks + curSks;
        if (totSks <= 0) return;
        double ipk = (histPoints + curPoints) / (double)totSks;
        if (ipk + 1e-6 >= targetIpk) {
            ComboResult r;
            for (int i = 0; i < n; i++) r.grades[i] = currentGrades[i];
            r.ipk = std::round(ipk * 100.0) / 100.0;
            r.effort = curEffort;
            results.push_back(r);
        }
        return;
    }

    Course* c = courses + idx; // pointer arithmetic
    double knownPts = gradeToPoints(c->grade);
    if (knownPts >= 0.0) {
        int gIdx = 2;
        for (int g = 0; g < 7; g++) {
            if (std::fabs(gradeIndexToPoints(g) - knownPts) < 0.01) { gIdx = g; break; }
        }
        currentGrades[idx] = gIdx;
        cariKombinasiRekursif(
            courses, n, idx + 1, skenario, histPoints, histSks, targetIpk,
            currentGrades, curPoints + knownPts * c->sks, curSks + c->sks,
            curEffort, results, maxResults
        );
        return;
    }

    // Prune: cek total SKS > 0 sebelum pembagian untuk cegah NaN & rekursi 5^n
    double maxRemPts = 0.0;
    int remSks = 0;
    for (int j = idx; j < n; j++) {
        double p = gradeToPoints((courses + j)->grade);
        int s = std::max(0, (courses + j)->sks);
        maxRemPts += ((p >= 0.0) ? p : 4.0) * s;
        remSks += s;
    }
    int totPossibleSks = histSks + curSks + remSks;
    if (totPossibleSks <= 0) return;
    if ((histPoints + curPoints + maxRemPts) / (double)totPossibleSks + 1e-6 < targetIpk) {
        return;
    }

    // Matkul 0 SKS tidak memengaruhi IPK; hindari percabangan 5x sia-sia
    if (c->sks <= 0) {
        currentGrades[idx] = 2; // B default
        cariKombinasiRekursif(
            courses, n, idx + 1, skenario, histPoints, histSks, targetIpk,
            currentGrades, curPoints, curSks, curEffort, results, maxResults
        );
        return;
    }

    // Coba dari nilai paling ringan (C..A -> indeks 4 turun ke 0)
    for (int g = 4; g >= 0; g--) {
        currentGrades[idx] = g;
        double addPts = skenario[idx][g];
        int effortCost = (6 - g) * c->sks;
        cariKombinasiRekursif(
            courses, n, idx + 1, skenario, histPoints, histSks, targetIpk,
            currentGrades, curPoints + addPts, curSks + c->sks,
            curEffort + effortCost, results, maxResults
        );
        if ((int)results.size() >= maxResults) return;
    }
}

// ------------------------------------------------------------------
// 2. Kalkulator Minimal Nilai UAS (Struct Pointer m->komponen & m->bobot + Switch)
// ------------------------------------------------------------------
struct GradeBreakdownOut {
    double current_weighted;
    double needed_uas_A;
    double needed_uas_AB;
    double needed_uas_B;
    double needed_uas_BC;
    double needed_uas_C;
    double bobot[4];
    std::string projected_grade;
};

static double resolveEffectiveBobot(const Course* m, double effBobot[4]) {
    static const double DEF_BOBOT[4] = {10.0, 25.0, 30.0, 35.0};
    double sumBobot = 0.0;
    if (m) {
        for (int i = 0; i < 4; i++) {
            double b = (!std::isfinite(m->bobot[i]) || m->bobot[i] < 0.0) ? 0.0 : m->bobot[i];
            effBobot[i] = b;
            sumBobot += b;
        }
    }
    if (sumBobot <= 1e-9) {
        sumBobot = 0.0;
        for (int i = 0; i < 4; i++) {
            effBobot[i] = DEF_BOBOT[i];
            sumBobot += DEF_BOBOT[i];
        }
    }
    return sumBobot;
}

double hitungMinimalUAS(const Course* m, double targetSkor) {
    if (!m) return 0.0;
    double effBobot[4];
    double sumBobot = resolveEffectiveBobot(m, effBobot);

    double w03 = 0.0;
    for (int i = 0; i < 3; i++) {
        w03 += finiteOr(m->komponen[i], 0.0) * (effBobot[i] / sumBobot);
    }
    double wUas = effBobot[3] / sumBobot;
    // Jika bobot UAS == 0, UAS tidak memengaruhi nilai akhir (cegah pembagian nol)
    if (wUas <= 1e-9) {
        return (w03 + 1e-9 >= targetSkor) ? 0.0 : 999.0;
    }
    return finiteOr((targetSkor - w03) / wUas, 0.0);
}

GradeBreakdownOut hitungBreakdownNilai(const Course* m) {
    GradeBreakdownOut out = {0.0, 0.0, 0.0, 0.0, 0.0, 0.0, {10.0, 25.0, 30.0, 35.0}, "E"};
    if (!m) return out;

    double effBobot[4];
    double sumBobot = resolveEffectiveBobot(m, effBobot);

    double weighted = 0.0;
    for (int i = 0; i < 4; i++) {
        out.bobot[i] = finiteOr(effBobot[i], 0.0);
        weighted += finiteOr(m->komponen[i], 0.0) * (effBobot[i] / sumBobot);
    }

    out.current_weighted = finiteOr(weighted, 0.0);
    out.needed_uas_A  = hitungMinimalUAS(m, gradeTargetMinScore("A"));
    out.needed_uas_AB = hitungMinimalUAS(m, gradeTargetMinScore("AB"));
    out.needed_uas_B  = hitungMinimalUAS(m, gradeTargetMinScore("B"));
    out.needed_uas_BC = hitungMinimalUAS(m, gradeTargetMinScore("BC"));
    out.needed_uas_C  = hitungMinimalUAS(m, gradeTargetMinScore("C"));
    out.projected_grade = scoreToGrade(out.current_weighted);
    return out;
}

// ------------------------------------------------------------------
// 3. Task Prioritizer (Merge Sort Rekursif + Pointer Swap + Array 2D Beban)
// ------------------------------------------------------------------
void swapTugas(Tugas* a, Tugas* b) {
    Tugas tmp = *a;
    *a = *b;
    *b = tmp;
}

static void mergeTugas(Tugas* arr, int l, int m, int r) {
    int n1 = m - l + 1;
    int n2 = r - m;
    std::vector<Tugas> L(n1), R(n2);
    for (int i = 0; i < n1; i++) L[i] = *(arr + l + i);
    for (int j = 0; j < n2; j++) R[j] = *(arr + m + 1 + j);

    int i = 0, j = 0, k = l;
    while (i < n1 && j < n2) {
        if (L[i].priority_score >= R[j].priority_score) {
            *(arr + k++) = L[i++];
        } else {
            *(arr + k++) = R[j++];
        }
    }
    while (i < n1) *(arr + k++) = L[i++];
    while (j < n2) *(arr + k++) = R[j++];
}

void mergeSortTugasRekursif(Tugas* arr, int l, int r) {
    if (l >= r) return;
    if (r - l == 1) {
        if ((arr + l)->priority_score < (arr + r)->priority_score) {
            swapTugas(arr + l, arr + r);
        }
        return;
    }
    int m = l + (r - l) / 2;
    mergeSortTugasRekursif(arr, l, m);
    mergeSortTugasRekursif(arr, m + 1, r);
    mergeTugas(arr, l, m, r);
}

// Tie-breaker menggunakan swapTugas: untuk skor identik, tenggat lebih dekat didahulukan
static void sortTugasWithTieBreak(Tugas* arr, int n) {
    if (n <= 1) return;
    mergeSortTugasRekursif(arr, 0, n - 1);
    for (int pass = 0; pass < n - 1; pass++) {
        bool swapped = false;
        for (int i = 0; i < n - 1 - pass; i++) {
            if (std::fabs(arr[i].priority_score - arr[i + 1].priority_score) < 1e-6 &&
                arr[i].hours_left > arr[i + 1].hours_left) {
                swapTugas(&arr[i], &arr[i + 1]);
                swapped = true;
            }
        }
        if (!swapped) break;
    }
}

// ------------------------------------------------------------------
// 4. Smart Materi Explorer (Levenshtein Rekursif + Binary Search Rekursif + Fuzzy Match Rekursif)
// ------------------------------------------------------------------
static int levenshteinMemo(const std::string& a, const std::string& b, int i, int j, int memo[32][32]) {
    if (i == 0) return j;
    if (j == 0) return i;
    if (i < 32 && j < 32 && memo[i][j] != -1) return memo[i][j];
    int cost = (a[i - 1] == b[j - 1]) ? 0 : 1;
    int res = std::min({
        levenshteinMemo(a, b, i - 1, j, memo) + 1,
        levenshteinMemo(a, b, i, j - 1, memo) + 1,
        levenshteinMemo(a, b, i - 1, j - 1, memo) + cost
    });
    if (i < 32 && j < 32) memo[i][j] = res;
    return res;
}

int levenshteinRekursif(const std::string& a, const std::string& b) {
    int n = std::min((int)a.size(), 31);
    int m = std::min((int)b.size(), 31);
    int memo[32][32];
    for (int i = 0; i < 32; i++)
        for (int j = 0; j < 32; j++)
            memo[i][j] = -1;
    return levenshteinMemo(a, b, n, m, memo);
}

int binarySearchRekursif(const std::string* sortedArr, int l, int r, const std::string& key) {
    if (l > r) return -1;
    int mid = l + (r - l) / 2;
    if (*(sortedArr + mid) == key) return mid;
    if (*(sortedArr + mid) > key) return binarySearchRekursif(sortedArr, l, mid - 1, key);
    return binarySearchRekursif(sortedArr, mid + 1, r, key);
}

// Fuzzy subsequence match rekursif (mis. "algflw" cocok "Algoritma Flowchart")
bool fuzzyMatchRekursif(const char* pat, const char* txt) {
    if (*pat == '\0') return true;
    if (*txt == '\0') return false;
    if (std::tolower((unsigned char)*pat) == std::tolower((unsigned char)*txt)) {
        return fuzzyMatchRekursif(pat + 1, txt + 1);
    }
    return fuzzyMatchRekursif(pat, txt + 1);
}

// ------------------------------------------------------------------
// 5. Simulasi Kehadiran Hadir / Tidak Hadir (Pointer baris Array 2D absen[N][24])
// ------------------------------------------------------------------
struct AbsenSimResult {
    int held;
    int planned;
    int hadir;
    int tidak_hadir;
    double pct;
    int max_absent_left;
    bool safe;
};

AbsenSimResult simulasiAbsenRow(const char (*row)[MAX_PERTEMUAN], int planned, int min_pct, int add_h, int add_a) {
    int effMin = (min_pct > 0 && min_pct <= 100) ? min_pct : 75;
    int basePlanned = (planned > 0) ? planned : 16;
    add_h = std::max(0, add_h);
    add_a = std::max(0, add_a);

    // Salin & normalisasi baris array 2D melalui pointer tanpa memutasi data asli
    // Data lama 'i' / 's' otomatis dinormalisasi sebagai 'a' (tidak hadir)
    char copyRow[MAX_PERTEMUAN];
    for (int k = 0; k < MAX_PERTEMUAN; k++) {
        copyRow[k] = normalizeMeetingChar((*row)[k]);
    }

    // Isi slot kosong ('-') terlebih dahulu, lalu catat overflow jika melebihi MAX_PERTEMUAN slot
    int remH = add_h, remA = add_a;
    for (int k = 0; k < MAX_PERTEMUAN; k++) {
        if (copyRow[k] == '-') {
            if (remH > 0)      { copyRow[k] = 'h'; remH--; }
            else if (remA > 0) { copyRow[k] = 'a'; remA--; }
            else break;
        }
    }

    AbsenSimResult r = {0, basePlanned, 0, 0, 100.0, 0, true};
    for (int k = 0; k < MAX_PERTEMUAN; k++) {
        switch (copyRow[k]) {
            case 'h': r.hadir++;       r.held++; break;
            case 'a': r.tidak_hadir++; r.held++; break;
            default: break;
        }
    }
    // Tambahkan skenario di luar MAX_PERTEMUAN slot (mis. simulasi pada matkul yang sudah penuh)
    r.hadir       += remH;
    r.tidak_hadir += remA;
    r.held        += (remH + remA);
    r.planned      = std::max(basePlanned, r.held);

    double rawPct = (r.held > 0) ? (100.0 * (double)r.hadir / (double)r.held) : 100.0;
    r.pct = finiteOr(std::round(rawPct * 10.0) / 10.0, 0.0);
    // Perbandingan float langsung — tidak pernah membulatkan 84.6% menjadi safe=true untuk min_pct=85
    r.safe = (r.held == 0) ? true : (rawPct + 1e-9 >= (double)effMin);

    // Hitung sisa jatah tidak hadir berbasis total pertemuan terencana (planned) bila held < planned
    int missed = r.tidak_hadir;
    if (r.held < r.planned) {
        int minHadirNeeded = (r.planned * effMin + 99) / 100; // ceil(planned * min_pct / 100)
        int maxTotalMissed = r.planned - minHadirNeeded;
        int remMeetings = r.planned - r.held;
        r.max_absent_left = std::max(0, std::min(remMeetings, maxTotalMissed - missed));
    } else if (r.held > 0 && r.safe) {
        int allowed = (r.hadir * 100) / effMin - r.held;
        r.max_absent_left = std::max(0, allowed);
    } else {
        r.max_absent_left = 0;
    }
    return r;
}

// ------------------------------------------------------------------
// 6. Doomsday Simulator (Monte Carlo 10.000 iterasi + Pointer + Array 2D)
// ------------------------------------------------------------------
struct DoomsdayCourse {
    std::string nama;
    double pass_prob;
    double attendance_fail_prob;
};

// ------------------------------------------------------------------
// 7. Knowledge Graph (Adjacency Matrix 2D + DFS Rekursif + Force-Directed Physics)
// ------------------------------------------------------------------
static void dfsGraphRekursif(int u, int n, const double* adjFlat, bool* visited, int* compIds, int compId) {
    visited[u] = true;
    compIds[u] = compId;
    for (int v = 0; v < n; v++) {
        if (!visited[v] && *(adjFlat + (size_t)u * (size_t)n + (size_t)v) > 0.15) {
            dfsGraphRekursif(v, n, adjFlat, visited, compIds, compId);
        }
    }
}

// ------------------------------------------------------------------
// Parser Input Sederhana (format TSV dari engine_bridge.py)
// ------------------------------------------------------------------
static std::vector<std::string> splitTab(const std::string& line) {
    std::vector<std::string> out;
    std::string cur;
    for (char c : line) {
        if (c == '\t') { out.push_back(cur); cur.clear(); }
        else cur.push_back(c);
    }
    out.push_back(cur);
    return out;
}

struct ScheduleEntry {
    int day = 0;
    int start_h = 8;
    int end_h = 10;
    std::string course;
};

struct EngineState {
    Course courses[MAX_MATKUL];
    int n_courses = 0;
    Tugas tugas[MAX_TUGAS];
    int n_tugas = 0;
    Materi materi[MAX_MATERI];
    int n_materi = 0;
    double hist_points = 0.0;
    int hist_sks = 0;
    double target_ipk = 3.50;
    int max_combos = 30;
    bool classBusy[7][MAX_SLOTS] = {{false}};
    bool studyBusy[7][MAX_SLOTS] = {{false}};
    std::vector<ScheduleEntry> classEntries;
    std::vector<ScheduleEntry> userStudyEntries;
};

static bool loadInputFile(const std::string& path, EngineState* st) {
    std::ifstream in(path);
    if (!in.is_open()) return false;
    int droppedCourses = 0, droppedTugas = 0, droppedMateri = 0;
    std::string line;
    while (std::getline(in, line)) {
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        auto cols = splitTab(line);
        if (cols[0] == "PROFILE" && cols.size() >= 4) {
            st->hist_sks    = std::max(0, std::atoi(cols[1].c_str()));
            st->hist_points = finiteOr(std::atof(cols[2].c_str()), 0.0);
            st->target_ipk  = finiteOr(std::atof(cols[3].c_str()), 3.50);
            if (st->target_ipk < 0.0) st->target_ipk = 0.0;
            if (cols.size() >= 5) {
                int mc = std::atoi(cols[4].c_str());
                st->max_combos = std::max(1, std::min(100, mc > 0 ? mc : 30));
            }
        } else if (cols[0] == "COURSE" && cols.size() >= 8) {
            if (st->n_courses >= MAX_MATKUL) {
                droppedCourses++;
                continue;
            }
            Course* c = &st->courses[st->n_courses++];
            c->id      = cols[1];
            c->kode    = cols[2];
            c->nama    = cols[3];
            c->sks     = std::max(0, std::atoi(cols[4].c_str()));
            int mp     = std::atoi(cols[5].c_str());
            c->min_pct = (mp > 0 && mp <= 100) ? mp : 75;
            int pl     = std::atoi(cols[6].c_str());
            c->planned = (pl > 0) ? pl : 16;
            c->grade   = cols[7];
            std::string mt = (cols.size() >= 9) ? cols[8] : "";
            for (int i = 0; i < MAX_PERTEMUAN; i++) {
                char rawCh = (i < (int)mt.size() && mt[i] != '_') ? mt[i] : '-';
                c->meetings[i] = normalizeMeetingChar(rawCh);
            }
            c->komponen[0] = (cols.size() >= 10) ? finiteOr(std::atof(cols[9].c_str()), 90.0) : 90.0;
            c->komponen[1] = (cols.size() >= 11) ? finiteOr(std::atof(cols[10].c_str()), 80.0) : 80.0;
            c->komponen[2] = (cols.size() >= 12) ? finiteOr(std::atof(cols[11].c_str()), 75.0) : 75.0;
            c->komponen[3] = (cols.size() >= 13) ? finiteOr(std::atof(cols[12].c_str()), 0.0) : 0.0;
            if (cols.size() >= 17) {
                double bSum = 0.0;
                for (int bi = 0; bi < 4; bi++) {
                    double bv = finiteOr(std::atof(cols[13 + bi].c_str()), 0.0);
                    c->bobot[bi] = (bv < 0.0) ? 0.0 : bv;
                    bSum += c->bobot[bi];
                }
                if (bSum <= 1e-9) {
                    c->bobot[0] = 10.0; c->bobot[1] = 25.0; c->bobot[2] = 30.0; c->bobot[3] = 35.0;
                }
            } else {
                c->bobot[0] = 10.0; c->bobot[1] = 25.0; c->bobot[2] = 30.0; c->bobot[3] = 35.0;
            }
        } else if (cols[0] == "TUGAS" && cols.size() >= 8) {
            if (st->n_tugas >= MAX_TUGAS) {
                droppedTugas++;
                continue;
            }
            Tugas* t = &st->tugas[st->n_tugas++];
            t->id         = cols[1];
            t->judul      = cols[2];
            t->course     = cols[3];
            t->sks        = std::max(0, std::atoi(cols[4].c_str()));
            t->hours_left = finiteOr(std::atof(cols[5].c_str()), 120.0);
            t->est_hours  = std::max(1, std::atoi(cols[6].c_str()));
            t->done       = std::atoi(cols[7].c_str()) ? 1 : 0;
            t->week_idx   = (cols.size() >= 9) ? std::atoi(cols[8].c_str()) : 0;
            double urg = (t->hours_left <= 0.0) ? 100.0 : std::max(1.0, 200.0 / (t->hours_left + 1.0));
            t->priority_score = t->done ? 0.0 : finiteOr(urg + t->sks * 4.0 + t->est_hours * 2.0, 0.0);
        } else if (cols[0] == "MATERI" && cols.size() >= 6) {
            if (st->n_materi >= MAX_MATERI) {
                droppedMateri++;
                continue;
            }
            Materi* m = &st->materi[st->n_materi++];
            m->course      = cols[1];
            m->pertemuan   = cols[2];
            m->judul       = cols[3];
            m->url         = cols[4];
            m->deskripsi   = cols[5];
        } else if (cols[0] == "CLASS" && cols.size() >= 4) {
            int d = std::atoi(cols[1].c_str());
            int sh = std::atoi(cols[2].c_str());
            int eh = std::atoi(cols[3].c_str());
            std::string cname = (cols.size() >= 5) ? trimStr(cols[4]) : "";
            if (d >= 0 && d < 7) {
                for (int h = sh - START_HOUR; h < eh - START_HOUR; h++) {
                    if (h >= 0 && h < MAX_SLOTS) st->classBusy[d][h] = true;
                }
                if (!cname.empty()) {
                    st->classEntries.push_back({d, sh, eh, cname});
                }
            }
        } else if (cols[0] == "STUDY" && cols.size() >= 4) {
            int d = std::atoi(cols[1].c_str());
            int sh = std::atoi(cols[2].c_str());
            int eh = std::atoi(cols[3].c_str());
            std::string cname = (cols.size() >= 5) ? trimStr(cols[4]) : "";
            if (d >= 0 && d < 7) {
                for (int h = sh - START_HOUR; h < eh - START_HOUR; h++) {
                    if (h >= 0 && h < MAX_SLOTS) st->studyBusy[d][h] = true;
                }
                st->userStudyEntries.push_back({d, sh, eh, cname});
            }
        }
    }
    if (droppedCourses > 0 || droppedTugas > 0 || droppedMateri > 0) {
        std::cerr << "[PERINGATAN] Batas kapasitas tercapai (dilewati: "
                  << droppedCourses << " matkul, "
                  << droppedTugas << " tugas, "
                  << droppedMateri << " materi).\n";
    }
    return true;
}

// ------------------------------------------------------------------
// Helper Lookup Matkul Terurut menggunakan binarySearchRekursif
// ------------------------------------------------------------------
struct CourseKeyIndex {
    std::string key;
    int courseIdx;
};

static int findCourseByFieldBinarySearch(const EngineState* st, const std::string& rawQuery, int fieldMode) {
    // fieldMode: 0=id, 1=kode (lowercase), 2=nama (lowercase)
    if (!st || st->n_courses <= 0 || rawQuery.empty()) return -1;
    std::string target = (fieldMode == 0) ? rawQuery : toLowerStr(trimStr(rawQuery));
    std::vector<CourseKeyIndex> pairs;
    pairs.reserve(st->n_courses);
    for (int i = 0; i < st->n_courses; i++) {
        std::string k;
        if (fieldMode == 0)      k = st->courses[i].id;
        else if (fieldMode == 1) k = toLowerStr(trimStr(st->courses[i].kode));
        else                     k = toLowerStr(trimStr(st->courses[i].nama));
        pairs.push_back({k, i});
    }
    std::sort(pairs.begin(), pairs.end(), [](const CourseKeyIndex& a, const CourseKeyIndex& b) {
        if (a.key != b.key) return a.key < b.key;
        return a.courseIdx < b.courseIdx;
    });
    std::vector<std::string> keys(pairs.size());
    for (size_t i = 0; i < pairs.size(); i++) keys[i] = pairs[i].key;
    int pos = binarySearchRekursif(keys.data(), 0, (int)keys.size() - 1, target);
    return (pos >= 0) ? pairs[pos].courseIdx : -1;
}

// ------------------------------------------------------------------
// Helper Smart Materi Search (dipakai bersama oleh mode JSON & CLI Menu 2)
// ------------------------------------------------------------------
struct SearchHit {
    int dist;
    int rank_score;
    int idx;
    std::string matched;
    std::string match_type; // "exact", "typo", "fuzzy"
};

static std::vector<SearchHit> searchMateri(const EngineState* st, const std::string& query) {
    std::vector<SearchHit> searchHits;
    std::string qLow = toLowerStr(trimStr(query));
    if (!st || qLow.empty()) return searchHits;

    // Pecah query menjadi token alfanumerik (mendukung query 1 kata maupun multi-kata)
    std::vector<std::string> qTokens;
    {
        std::istringstream qss(qLow);
        std::string qt;
        while (qss >> qt) {
            std::string clean = cleanAlnumToken(qt);
            if (!clean.empty()) qTokens.push_back(clean);
        }
    }
    if (qTokens.empty()) return searchHits;

    int qLen = (int)qLow.size();
    int singleMaxDist = (qLen <= 3) ? 0 : ((qLen <= 5) ? 1 : 2);

    for (int i = 0; i < st->n_materi; i++) {
        std::string hay = toLowerStr(
            st->materi[i].judul + " " + st->materi[i].deskripsi + " " +
            st->materi[i].course + " " + st->materi[i].pertemuan
        );
        if (hay.find(qLow) != std::string::npos) {
            searchHits.push_back({0, 0, i, qLow, "exact"});
            continue;
        }

        // Tokenisasi haystack sekali per materi
        std::vector<std::string> hTokens;
        {
            std::istringstream iss(hay);
            std::string rawTok;
            while (iss >> rawTok) {
                std::string tok = cleanAlnumToken(rawTok);
                if (!tok.empty()) hTokens.push_back(tok);
            }
        }

        bool matched = false;
        if (qTokens.size() == 1 && singleMaxDist > 0) {
            const std::string& qt = qTokens[0];
            int bestDist = 99;
            std::string bestTok;
            for (const auto& tok : hTokens) {
                if (std::abs((int)tok.size() - (int)qt.size()) > singleMaxDist) continue;
                int d = levenshteinRekursif(qt, tok);
                if (d < bestDist) {
                    bestDist = d;
                    bestTok = tok;
                }
            }
            if (bestDist <= singleMaxDist) {
                searchHits.push_back({bestDist, 10 + bestDist, i, bestTok, "typo"});
                matched = true;
            }
        } else if (qTokens.size() > 1) {
            // Pencarian multi-kata: setiap token query harus cocok (exact / Levenshtein / fuzzy subsequence)
            int totalDist = 0;
            int maxTokDist = 0;
            bool allMatched = true;
            bool usedFuzzy = false;
            std::string matchedSummary;
            std::string titleCourse = toLowerStr(st->materi[i].judul + " " + st->materi[i].course);

            for (const auto& qt : qTokens) {
                int tMax = ((int)qt.size() <= 3) ? 0 : (((int)qt.size() <= 5) ? 1 : 2);
                int bestDist = 99;
                std::string bestTok;
                for (const auto& tok : hTokens) {
                    if (tok.find(qt) != std::string::npos) {
                        bestDist = 0;
                        bestTok = tok;
                        break;
                    }
                    if (tMax > 0 && std::abs((int)tok.size() - (int)qt.size()) <= tMax) {
                        int d = levenshteinRekursif(qt, tok);
                        if (d < bestDist) {
                            bestDist = d;
                            bestTok = tok;
                        }
                    }
                }
                if (bestDist <= tMax) {
                    totalDist += bestDist;
                    if (bestDist > maxTokDist) maxTokDist = bestDist;
                } else if (qt.size() >= 4 && fuzzyMatchRekursif(qt.c_str(), titleCourse.c_str())) {
                    // Fallback fuzzy subsequence per token untuk singkatan >= 4 huruf (mis. "algflw rekursif")
                    usedFuzzy = true;
                    totalDist += 3;
                    bestTok = qt;
                } else {
                    allMatched = false;
                    break;
                }
                if (!matchedSummary.empty()) matchedSummary += " ";
                matchedSummary += bestTok;
            }

            if (allMatched) {
                if (usedFuzzy) {
                    searchHits.push_back({3, 100 + totalDist, i, matchedSummary, "fuzzy"});
                } else if (totalDist == 0) {
                    searchHits.push_back({0, 1, i, matchedSummary, "exact"});
                } else {
                    searchHits.push_back({std::min(2, std::max(maxTokDist, 1)), 10 + totalDist, i, matchedSummary, "typo"});
                }
                matched = true;
            }
        }

        // Fallback subsequence fuzzy match rekursif untuk keseluruhan query >= 4 huruf (mis. "algflw")
        if (!matched && qLen >= 4) {
            std::string compactQ;
            for (unsigned char ch : qLow) {
                if (std::isalnum(ch)) compactQ.push_back((char)ch);
            }
            if (compactQ.size() >= 4) {
                std::string titleCourse = toLowerStr(st->materi[i].judul + " " + st->materi[i].course);
                if (fuzzyMatchRekursif(compactQ.c_str(), titleCourse.c_str())) {
                    searchHits.push_back({3, 120, i, compactQ, "fuzzy"});
                }
            }
        }
    }

    std::sort(searchHits.begin(), searchHits.end(), [](const SearchHit& a, const SearchHit& b) {
        if (a.rank_score != b.rank_score) return a.rank_score < b.rank_score;
        return a.idx < b.idx;
    });
    return searchHits;
}

// ------------------------------------------------------------------
// Helper Study Scheduler Anti-Bentrok & Beban 2D (dipakai JSON & CLI Menu 3)
// ------------------------------------------------------------------
static void buildWeeklyLoad2D(const EngineState* st, int beban2d[7][3]) {
    for (int d = 0; d < 7; d++)
        for (int s = 0; s < 3; s++)
            beban2d[d][s] = 0;
    for (int i = 0; i < st->n_tugas; i++) {
        if (!st->tugas[i].done) {
            int day = (int)std::max(0.0, std::min(6.0, st->tugas[i].hours_left / 24.0));
            int slot = i % 3; // 0=Pagi, 1=Siang, 2=Malam
            beban2d[day][slot]++;
        }
    }
}

static int studyHourComfortScore(int hour) {
    switch (hour) {
        case 19: return 42;
        case 16: return 34;
        case 15:
        case 18: return 28;
        case 10:
        case 14: return 24;
        case 13:
        case 17: return 20;
        case 11: return 18;
        case 9:  return 12;
        case 12: return 10;
        case 8:  return -10;
        default: return -25;
    }
}

static void buildStudySchedule(
    const EngineState* st,
    const char absen[MAX_MATKUL][MAX_PERTEMUAN],
    std::string jadwal[7][MAX_SLOTS],
    std::string reasons[7][MAX_SLOTS] = nullptr
) {
    for (int d = 0; d < 7; d++) {
        for (int h = 0; h < MAX_SLOTS; h++) {
            jadwal[d][h].clear();
            if (reasons) reasons[d][h].clear();
        }
    }
    if (!st || st->classEntries.empty()) return;

    struct SchedCourse {
        std::string nama;
        std::string key;
        std::vector<ScheduleEntry> lectures;
        int priority;
    };

    // Kumpulkan hanya mata kuliah yang benar-benar ada di Jadwal Kuliah user
    std::vector<SchedCourse> candidates;
    for (const auto& ce : st->classEntries) {
        std::string k = toLowerStr(trimStr(ce.course));
        if (k.empty()) continue;
        bool found = false;
        for (auto& sc : candidates) {
            if (sc.key == k) {
                sc.lectures.push_back(ce);
                found = true;
                break;
            }
        }
        if (!found) {
            candidates.push_back({ce.course, k, {ce}, 100});
        }
    }
    if (candidates.empty()) return;

    // Hitung mata kuliah yang sudah punya sesi di Jadwal Belajar user & beban harian
    int dayStudyCount[7] = {0};
    int dayClassHours[7] = {0};
    for (int d = 0; d < 7; d++) {
        for (int h = 0; h < MAX_SLOTS; h++) {
            if (st->classBusy[d][h]) dayClassHours[d]++;
        }
    }
    std::vector<std::string> alreadyScheduledKeys;
    for (const auto& se : st->userStudyEntries) {
        if (se.day >= 0 && se.day < 7) dayStudyCount[se.day]++;
        std::string k = toLowerStr(trimStr(se.course));
        if (!k.empty()) alreadyScheduledKeys.push_back(k);
    }

    // Saring matkul yang belum dijadwalkan di Jadwal Belajar, lalu urutkan prioritasnya
    std::vector<SchedCourse> toPlan;
    for (auto& sc : candidates) {
        bool covered = false;
        for (const auto& ak : alreadyScheduledKeys) {
            if (ak == sc.key) { covered = true; break; }
        }
        if (covered) continue;

        int ci = findCourseByFieldBinarySearch(st, sc.nama, 2);
        int prio = 50;
        if (ci >= 0 && ci < st->n_courses) {
            AbsenSimResult ra = simulasiAbsenRow(&absen[ci], st->courses[ci].planned, st->courses[ci].min_pct, 0, 0);
            prio = std::max(0, 20 - ra.max_absent_left) * 5 + st->courses[ci].sks * 3;
        }
        for (int ti = 0; ti < st->n_tugas; ti++) {
            if (!st->tugas[ti].done && toLowerStr(trimStr(st->tugas[ti].course)) == sc.key) {
                prio += 15;
            }
        }
        sc.priority = prio;
        toPlan.push_back(sc);
    }
    if (toPlan.empty()) return;

    std::sort(toPlan.begin(), toPlan.end(), [](const SchedCourse& a, const SchedCourse& b) {
        if (a.priority != b.priority) return a.priority > b.priority;
        return a.nama < b.nama;
    });

    for (const auto& sc : toPlan) {
        int bestD = -1, bestH = -1;
        int bestScore = -1000000;
        std::string bestReason;

        for (int d = 0; d < 7; d++) {
            bool hasClassSameDay = false;
            int maxClassEndSameDay = -1;
            bool hasClassNextDay = false;
            bool hasClassPrevDay = false;
            for (const auto& lec : sc.lectures) {
                if (lec.day == d) {
                    hasClassSameDay = true;
                    if (lec.end_h > maxClassEndSameDay) maxClassEndSameDay = lec.end_h;
                }
                if (lec.day == (d + 1) % 7) hasClassNextDay = true;
                if (lec.day == (d + 6) % 7) hasClassPrevDay = true;
            }

            for (int h = 0; h < MAX_SLOTS; h++) {
                // Hard anti-bentrok untuk durasi belajar 1,5 jam (slot h dan h+1 bebas kuliah, bebas belajar user, bebas rekomen lain)
                if (st->classBusy[d][h] || st->studyBusy[d][h] || !jadwal[d][h].empty()) continue;
                if (h + 1 < MAX_SLOTS && (st->classBusy[d][h + 1] || st->studyBusy[d][h + 1] || !jadwal[d][h + 1].empty())) continue;
                if (h > 0 && !jadwal[d][h - 1].empty()) continue;

                int hour = START_HOUR + h;
                int score = studyHourComfortScore(hour);
                std::string reason = "Slot luang anti-bentrok";

                if (hasClassNextDay) {
                    score += 36;
                    reason = std::string("Persiapan H-1 kuliah ") + DAY_NAMES[(d + 1) % 7];
                } else if (hasClassSameDay && hour >= maxClassEndSameDay + 1) {
                    score += 32;
                    reason = std::string("Review setelah kuliah ") + DAY_NAMES[d];
                } else if (hasClassPrevDay) {
                    score += 24;
                    reason = std::string("Ulasan H+1 kuliah ") + DAY_NAMES[(d + 6) % 7];
                } else if (dayClassHours[d] == 0) {
                    score += 18;
                    reason = "Hari luang tanpa kuliah";
                } else {
                    score += 6;
                }

                // Sebar sesi belajar ke hari yang berbeda & lebih ringan
                score -= dayStudyCount[d] * 48;
                score -= dayClassHours[d] * 4;

                // Beri jeda istirahat minimal 1 jam sebelum/sesudah kuliah atau sesi belajar lain
                if ((h > 0 && st->classBusy[d][h - 1]) || (h + 2 < MAX_SLOTS && st->classBusy[d][h + 2])) {
                    score -= 14;
                }
                if ((h > 0 && st->studyBusy[d][h - 1]) || (h + 2 < MAX_SLOTS && st->studyBusy[d][h + 2])) {
                    score -= 16;
                }

                if (score > bestScore) {
                    bestScore = score;
                    bestD = d;
                    bestH = h;
                    bestReason = reason;
                }
            }
        }

        if (bestD >= 0 && bestH >= 0) {
            jadwal[bestD][bestH] = sc.nama;
            if (reasons) reasons[bestD][bestH] = bestReason;
            dayStudyCount[bestD]++;
        }
    }
}

// ------------------------------------------------------------------
// Mode What-If Tunggal (--whatif <tsv> <course_id> <add_h> <add_a> [atau <add_i> <add_a>])
// ------------------------------------------------------------------
static int runWhatIfJson(EngineState* st, const std::string& courseKey, int add_h, int add_a) {
    char absen[MAX_MATKUL][MAX_PERTEMUAN];
    for (int i = 0; i < st->n_courses; i++) {
        for (int p = 0; p < MAX_PERTEMUAN; p++) {
            absen[i][p] = st->courses[i].meetings[p];
        }
    }

    int idx = findCourseByFieldBinarySearch(st, courseKey, 0); // cari by id via binarySearchRekursif
    if (idx < 0) idx = findCourseByFieldBinarySearch(st, courseKey, 1); // fallback by kode
    if (idx < 0) idx = findCourseByFieldBinarySearch(st, courseKey, 2); // fallback by nama
    if (idx < 0) {
        std::cerr << "Error: mata kuliah '" << courseKey << "' tidak ditemukan.\n";
        std::cout << "{\"ok\":false,\"error\":\"Mata kuliah tidak ditemukan\"}\n";
        return 1;
    }

    AbsenSimResult r = simulasiAbsenRow(
        &absen[idx], st->courses[idx].planned, st->courses[idx].min_pct,
        add_h, add_a
    );
    std::cout << "{"
              << "\"ok\":true"
              << ",\"id\":\"" << jsonEscape(st->courses[idx].id) << "\""
              << ",\"nama\":\"" << jsonEscape(st->courses[idx].nama) << "\""
              << ",\"hadir\":" << r.hadir
              << ",\"tidak_hadir\":" << r.tidak_hadir
              << ",\"alpa\":" << r.tidak_hadir
              << ",\"held\":" << r.held
              << ",\"planned\":" << r.planned
              << ",\"pct\":" << std::fixed << std::setprecision(1) << finiteOr(r.pct, 0.0)
              << ",\"min_pct\":" << st->courses[idx].min_pct
              << ",\"safe\":" << (r.safe ? "true" : "false")
              << ",\"max_absent_left\":" << r.max_absent_left
              << ",\"max_alpha_left\":" << r.max_absent_left
              << ",\"engine\":\"C++17\""
              << "}\n";
    return 0;
}

// ------------------------------------------------------------------
// Mode Analisis Penuh -> Output JSON untuk engine_bridge.py & UI PySide6
// ------------------------------------------------------------------
static void runFullJson(EngineState* st, const std::string& query) {
    // 1. Matriks 2D skenario[MAX_MATKUL][7] & absen[MAX_MATKUL][16]
    double skenario[MAX_MATKUL][7];
    char absen[MAX_MATKUL][MAX_PERTEMUAN];
    for (int i = 0; i < st->n_courses; i++) {
        for (int g = 0; g < 7; g++) {
            skenario[i][g] = gradeIndexToPoints(g) * st->courses[i].sks;
        }
        for (int p = 0; p < MAX_PERTEMUAN; p++) {
            absen[i][p] = st->courses[i].meetings[p];
        }
    }

    // GPA Optimizer (Rekursif Backtracking — jumlah kombinasi maks N diatur user: 1..100)
    int curGrades[MAX_MATKUL] = {0};
    std::vector<ComboResult> combos;
    int maxOut = std::max(1, std::min(100, st->max_combos));
    if (st->n_courses > 0) {
        cariKombinasiRekursif(
            st->courses, st->n_courses, 0, skenario,
            st->hist_points, st->hist_sks, st->target_ipk,
            curGrades, 0.0, 0, 0, combos, std::max(2000, maxOut * 20)
        );
        std::sort(combos.begin(), combos.end(), [](const ComboResult& a, const ComboResult& b) {
            if (a.effort != b.effort) return a.effort < b.effort;
            return a.ipk > b.ipk;
        });
        if ((int)combos.size() > maxOut) combos.resize((size_t)maxOut);
    }

    // 2. Task Prioritizer (Merge Sort Rekursif + Pointer Swap) + Beban 2D beban2d[7][3]
    sortTugasWithTieBreak(st->tugas, st->n_tugas);
    int beban2d[7][3] = {{0}};
    buildWeeklyLoad2D(st, beban2d);

    // 3. Smart Study & Attendance Scheduler (Array 2D jadwal[7][MAX_SLOTS], dinamis dari Jadwal Kuliah & Belajar)
    std::string jadwal[7][MAX_SLOTS];
    std::string jadwalReason[7][MAX_SLOTS];
    buildStudySchedule(st, absen, jadwal, jadwalReason);

    // 4. Hell-Week Radar (Array 2D minggu[16][MAX_MATKUL], pakai binarySearchRekursif & skip done)
    int minggu[16][MAX_MATKUL] = {{0}};
    int weekUnmapped[16] = {0};
    for (int i = 0; i < st->n_tugas; i++) {
        if (st->tugas[i].done) continue;
        int w = std::max(0, std::min(15, st->tugas[i].week_idx));
        int ci = findCourseByFieldBinarySearch(st, st->tugas[i].course, 2);
        if (ci >= 0 && ci < MAX_MATKUL) {
            minggu[w][ci]++;
        } else {
            weekUnmapped[w]++;
        }
    }

    // 5. Doomsday Simulator (Monte Carlo 10.000 iterasi — precompute absensi & alokasi heap aman!)
    std::srand(42);
    std::vector<AbsenSimResult> baseAbsen(st->n_courses);
    for (int c = 0; c < st->n_courses; c++) {
        baseAbsen[c] = simulasiAbsenRow(&absen[c], st->courses[c].planned, st->courses[c].min_pct, 0, 0);
    }
    std::vector<DoomsdayCourse> doom;
    int allPassCount = 0;
    const size_t nCoursesSz = (size_t)std::max(1, st->n_courses);
    std::vector<int> simMatrix((size_t)MAX_SIM * nCoursesSz, 0);
    for (int s = 0; s < MAX_SIM; s++) {
        bool allOk = true;
        for (int c = 0; c < st->n_courses; c++) {
            const AbsenSimResult& ar = baseAbsen[c];
            int effPlanned = ar.planned;
            int rem = std::max(0, effPlanned - ar.held);
            int extraH = 0;
            double pAttend = (ar.held > 0) ? (double)ar.hadir / ar.held : 0.85;
            pAttend = std::max(0.55, std::min(0.98, pAttend));
            for (int r = 0; r < rem; r++) {
                if (((double)std::rand() / RAND_MAX) < pAttend) extraH++;
            }
            double finalRawPct = (effPlanned > 0)
                ? (100.0 * (ar.hadir + extraH) / (double)effPlanned)
                : 100.0;
            bool pass = (finalRawPct + 1e-9 >= (double)st->courses[c].min_pct);
            simMatrix[(size_t)s * nCoursesSz + (size_t)c] = pass ? 1 : 0;
            if (!pass) allOk = false;
        }
        if (allOk) allPassCount++;
    }
    for (int c = 0; c < st->n_courses; c++) {
        int ok = 0;
        for (int s = 0; s < MAX_SIM; s++) ok += simMatrix[(size_t)s * nCoursesSz + (size_t)c];
        DoomsdayCourse dc;
        dc.nama = st->courses[c].nama;
        dc.pass_prob = finiteOr(std::round((100.0 * ok / MAX_SIM) * 10.0) / 10.0, 0.0);
        dc.attendance_fail_prob = finiteOr(std::round((100.0 - dc.pass_prob) * 10.0) / 10.0, 0.0);
        doom.push_back(dc);
    }

    // 6. Knowledge Graph (Adjacency Matrix 2D simetris di heap + DFS Rekursif + Force-Directed Physics)
    int nm = std::min(st->n_materi, MAX_MATERI);
    std::vector<double> adj((size_t)nm * (size_t)nm, 0.0);
    std::vector<std::vector<std::string>> tokens(nm);
    for (int i = 0; i < nm; i++) {
        std::istringstream iss(st->materi[i].judul + " " + st->materi[i].course);
        std::string raw;
        while (iss >> raw) {
            std::string w = cleanAlnumToken(raw);
            if (w.size() >= 4 && w != "pertemuan" && w != "pengenalan" && w != "konsep" && w != "dasar") {
                tokens[i].push_back(w);
            }
        }
        std::sort(tokens[i].begin(), tokens[i].end());
        tokens[i].erase(std::unique(tokens[i].begin(), tokens[i].end()), tokens[i].end());
    }
    for (int i = 0; i < nm; i++) {
        adj[(size_t)i * (size_t)nm + (size_t)i] = 0.0;
        for (int j = i + 1; j < nm; j++) {
            int shared = 0;
            size_t pi = 0, pj = 0;
            while (pi < tokens[i].size() && pj < tokens[j].size()) {
                if (tokens[i][pi] == tokens[j][pj]) { shared++; pi++; pj++; }
                else if (tokens[i][pi] < tokens[j][pj]) pi++;
                else pj++;
            }
            int denom = (int)std::max<size_t>(1, std::min(tokens[i].size(), tokens[j].size()));
            double simScore = (double)shared / (double)denom;
            double weight = (shared >= 2 || simScore >= 0.35) ? std::min(1.0, simScore) : 0.0;
            adj[(size_t)i * (size_t)nm + (size_t)j] = weight;
            adj[(size_t)j * (size_t)nm + (size_t)i] = weight; // jamin simetris
        }
    }
    bool visited[MAX_MATERI] = {false};
    int compIds[MAX_MATERI] = {0};
    int compCount = 0;
    for (int i = 0; i < nm; i++) {
        if (!visited[i]) {
            dfsGraphRekursif(i, nm, adj.data(), visited, compIds, compCount++);
        }
    }
    std::vector<GraphNode> nodes(nm);
    for (int i = 0; i < nm; i++) {
        double angle = (nm > 0) ? (6.28318 * i / nm) : 0.0;
        nodes[i] = {i, 240.0 + 160.0 * std::cos(angle), 180.0 + 120.0 * std::sin(angle), 0.0, 0.0, 0};
        for (int j = 0; j < nm; j++) if (adj[(size_t)i * (size_t)nm + (size_t)j] > 0.15) nodes[i].degree++;
    }
    // 25 iterasi force-directed physics via pointer
    for (int it = 0; it < 25; it++) {
        for (int i = 0; i < nm; i++) {
            GraphNode* a = &nodes[i];
            for (int j = i + 1; j < nm; j++) {
                GraphNode* b = &nodes[j];
                double dx = b->x - a->x;
                double dy = b->y - a->y;
                double dist = std::sqrt(dx * dx + dy * dy) + 1.0;
                double rep = 350.0 / (dist * dist);
                double fx = (dx / dist) * rep;
                double fy = (dy / dist) * rep;
                if (adj[(size_t)i * (size_t)nm + (size_t)j] > 0.15) {
                    double att = (dist - 55.0) * 0.03;
                    fx -= (dx / dist) * att;
                    fy -= (dy / dist) * att;
                }
                a->vx -= fx; a->vy -= fy;
                b->vx += fx; b->vy += fy;
            }
            a->x = std::max(24.0, std::min(456.0, a->x + a->vx * 0.4));
            a->y = std::max(24.0, std::min(336.0, a->y + a->vy * 0.4));
            a->vx *= 0.6; a->vy *= 0.6;
        }
    }

    // 7. Smart Materi Search (exact + multi-word Levenshtein + fuzzyMatchRekursif)
    std::vector<SearchHit> searchHits = searchMateri(st, query);

    // 8. UPI-Hub Wrapped Stats
    int totSks = 0, totHadir = 0, totHeld = 0, totTidakHadir = 0;
    for (int i = 0; i < st->n_courses; i++) {
        totSks += st->courses[i].sks;
        totHadir      += baseAbsen[i].hadir;
        totHeld       += baseAbsen[i].held;
        totTidakHadir += baseAbsen[i].tidak_hadir;
    }
    double overallAttend = totHeld > 0 ? (100.0 * totHadir / totHeld) : 100.0;
    std::string persona = "Steady Scholar";
    if (totHeld > 0 && overallAttend >= 95.0) persona = "Absensi Sultan (Anti-Bolos)";
    else if (totTidakHadir >= 3)              persona = "Survivor Zona 75%";
    else if (st->n_materi >= 60)              persona = "Kolektor Materi SPOT";

    // Output JSON
    std::cout << "{\n";
    std::cout << "  \"engine\": \"C++17 Core Engine\",\n";
    std::cout << "  \"gpa_combos\": [\n";
    for (size_t i = 0; i < combos.size(); i++) {
        std::cout << "    {\"ipk\": " << std::fixed << std::setprecision(2) << finiteOr(combos[i].ipk, 0.0)
                  << ", \"effort\": " << combos[i].effort << ", \"grades\": [";
        for (int c = 0; c < st->n_courses; c++) {
            std::cout << "\"" << GRADE_NAMES[combos[i].grades[c]] << "\"" << (c + 1 < st->n_courses ? "," : "");
        }
        std::cout << "]}" << (i + 1 < combos.size() ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"grade_breakdown\": [\n";
    for (int i = 0; i < st->n_courses; i++) {
        GradeBreakdownOut gb = hitungBreakdownNilai(&st->courses[i]);
        std::cout << "    {\"nama\": \"" << jsonEscape(st->courses[i].nama) << "\""
                  << ", \"projected\": \"" << gb.projected_grade << "\""
                  << ", \"need_A\": " << std::fixed << std::setprecision(1) << finiteOr(gb.needed_uas_A, 0.0)
                  << ", \"need_AB\": " << finiteOr(gb.needed_uas_AB, 0.0)
                  << ", \"need_B\": " << finiteOr(gb.needed_uas_B, 0.0)
                  << ", \"need_BC\": " << finiteOr(gb.needed_uas_BC, 0.0)
                  << ", \"need_C\": " << finiteOr(gb.needed_uas_C, 0.0)
                  << ", \"bobot\": [" << finiteOr(gb.bobot[0], 0.0) << "," << finiteOr(gb.bobot[1], 0.0)
                  << "," << finiteOr(gb.bobot[2], 0.0) << "," << finiteOr(gb.bobot[3], 0.0) << "]}"
                  << (i + 1 < st->n_courses ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"prioritized_tasks\": [\n";
    for (int i = 0; i < st->n_tugas; i++) {
        std::cout << "    {\"id\": \"" << jsonEscape(st->tugas[i].id) << "\""
                  << ", \"judul\": \"" << jsonEscape(st->tugas[i].judul) << "\""
                  << ", \"course\": \"" << jsonEscape(st->tugas[i].course) << "\""
                  << ", \"score\": " << std::fixed << std::setprecision(1) << finiteOr(st->tugas[i].priority_score, 0.0)
                  << ", \"done\": " << (st->tugas[i].done ? "true" : "false") << "}"
                  << (i + 1 < st->n_tugas ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"weekly_load_2d\": [\n";
    for (int d = 0; d < 7; d++) {
        int totDay = beban2d[d][0] + beban2d[d][1] + beban2d[d][2];
        std::cout << "    {\"day_offset\": " << d
                  << ", \"pagi\": " << beban2d[d][0]
                  << ", \"siang\": " << beban2d[d][1]
                  << ", \"malam\": " << beban2d[d][2]
                  << ", \"total\": " << totDay << "}"
                  << (d < 6 ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"study_schedule\": [\n";
    bool firstSched = true;
    for (int d = 0; d < 7; d++) {
        for (int h = 0; h < MAX_SLOTS; h++) {
            if (!jadwal[d][h].empty()) {
                if (!firstSched) std::cout << ",\n";
                firstSched = false;
                std::cout << "    {\"day\": \"" << DAY_NAMES[d] << "\", \"slot\": \""
                          << (START_HOUR + h) << ":00\", \"course\": \""
                          << jsonEscape(jadwal[d][h]) << "\", \"reason\": \""
                          << jsonEscape(jadwalReason[d][h]) << "\"}";
            }
        }
    }
    std::cout << "\n  ],\n";

    std::cout << "  \"hell_weeks\": [";
    for (int w = 0; w < 16; w++) {
        int sumW = weekUnmapped[w];
        for (int c = 0; c < st->n_courses; c++) sumW += minggu[w][c];
        std::cout << sumW << (w < 15 ? "," : "");
    }
    std::cout << "],\n";

    std::cout << "  \"doomsday\": {\"overall_pass_pct\": " << std::fixed << std::setprecision(1)
              << finiteOr(100.0 * allPassCount / MAX_SIM, 0.0) << ", \"courses\": [\n";
    for (size_t i = 0; i < doom.size(); i++) {
        std::cout << "    {\"nama\": \"" << jsonEscape(doom[i].nama) << "\", \"pass_pct\": " << finiteOr(doom[i].pass_prob, 0.0)
                  << ", \"fail_pct\": " << finiteOr(doom[i].attendance_fail_prob, 0.0) << "}"
                  << (i + 1 < doom.size() ? "," : "") << "\n";
    }
    std::cout << "  ]},\n";

    std::cout << "  \"knowledge_graph\": {\"components\": " << compCount << ", \"nodes\": [\n";
    for (int i = 0; i < nm; i++) {
        std::cout << "    {\"id\": " << i
                  << ", \"label\": \"" << jsonEscape(utf8Truncate(st->materi[i].judul, 48)) << "\""
                  << ", \"course\": \"" << jsonEscape(st->materi[i].course) << "\""
                  << ", \"url\": \"" << jsonEscape(st->materi[i].url) << "\""
                  << ", \"x\": " << std::fixed << std::setprecision(1) << finiteOr(nodes[i].x, 240.0)
                  << ", \"y\": " << finiteOr(nodes[i].y, 180.0)
                  << ", \"comp\": " << compIds[i]
                  << ", \"degree\": " << nodes[i].degree << "}"
                  << (i + 1 < nm ? "," : "") << "\n";
    }
    std::cout << "  ], \"edges\": [\n";
    bool firstEdge = true;
    for (int i = 0; i < nm; i++) {
        for (int j = i + 1; j < nm; j++) {
            double w = adj[(size_t)i * (size_t)nm + (size_t)j];
            if (w > 0.15) {
                if (!firstEdge) std::cout << ",\n";
                firstEdge = false;
                std::cout << "    {\"a\": " << i << ", \"b\": " << j << ", \"w\": "
                          << std::fixed << std::setprecision(2) << finiteOr(w, 0.0) << "}";
            }
        }
    }
    std::cout << "\n  ]},\n";

    std::cout << "  \"materi_search\": [\n";
    for (size_t i = 0; i < searchHits.size() && i < 20; i++) {
        const Materi& m = st->materi[searchHits[i].idx];
        std::cout << "    {\"course\": \"" << jsonEscape(m.course)
                  << "\", \"pertemuan\": \"" << jsonEscape(m.pertemuan)
                  << "\", \"judul\": \"" << jsonEscape(m.judul)
                  << "\", \"deskripsi\": \"" << jsonEscape(m.deskripsi)
                  << "\", \"matched\": \"" << jsonEscape(searchHits[i].matched)
                  << "\", \"match_type\": \"" << searchHits[i].match_type
                  << "\", \"url\": \"" << jsonEscape(m.url)
                  << "\", \"dist\": " << searchHits[i].dist << "}"
                  << (i + 1 < searchHits.size() && i + 1 < 20 ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"wrapped\": {\n"
              << "    \"total_courses\": " << st->n_courses << ",\n"
              << "    \"total_sks\": " << totSks << ",\n"
              << "    \"total_materi\": " << st->n_materi << ",\n"
              << "    \"tot_held\": " << totHeld << ",\n"
              << "    \"attendance_pct\": " << std::fixed << std::setprecision(1) << finiteOr(overallAttend, 0.0) << ",\n"
              << "    \"total_tidak_hadir\": " << totTidakHadir << ",\n"
              << "    \"total_alpa\": " << totTidakHadir << ",\n"
              << "    \"persona\": \"" << jsonEscape(persona) << "\"\n"
              << "  }\n";
    std::cout << "}\n";
}

// ------------------------------------------------------------------
// Data Demo Akademis Bawaan (agar Demo CLI Tanpa Argumen Tidak Pernah Kosong)
// ------------------------------------------------------------------
static void loadDemoData(EngineState* st) {
    st->hist_sks = 0;
    st->hist_points = 0.0;
    st->target_ipk = 3.50;
    st->n_courses = 0;
    st->n_tugas = 0;
    st->n_materi = 0;

    auto addCourse = [&](const std::string& id, const std::string& kode, const std::string& nama,
                         int sks, int minPct, int planned, const std::string& mt,
                         double k0, double k1, double k2, double k3) {
        if (st->n_courses >= MAX_MATKUL) return;
        Course* c = &st->courses[st->n_courses++];
        c->id = id; c->kode = kode; c->nama = nama;
        c->sks = sks; c->min_pct = minPct; c->planned = planned;
        c->grade = "";
        for (int i = 0; i < MAX_PERTEMUAN; i++) {
            char rawCh = (i < (int)mt.size() && mt[i] != '_') ? mt[i] : '-';
            c->meetings[i] = normalizeMeetingChar(rawCh);
        }
        c->komponen[0] = k0; c->komponen[1] = k1; c->komponen[2] = k2; c->komponen[3] = k3;
        c->bobot[0] = 10.0; c->bobot[1] = 25.0; c->bobot[2] = 30.0; c->bobot[3] = 35.0;
    };

    addCourse("demo_1", "TR200", "PEMROGRAMAN DASAR",              4, 75, 16, "hhhhhhhhhh______", 95, 88, 84, 0);
    addCourse("demo_2", "TR102", "MATEMATIKA DISKRIT",             4, 75, 16, "hhhhhhhhhaa_____", 88, 82, 76, 0);
    addCourse("demo_3", "TR101", "FISIKA",                         3, 75, 15, "hhhhhhhhhaaa___",  80, 78, 72, 0);
    addCourse("demo_4", "PT400", "KETERAMPILAN BERBAHASA INGGRIS", 3, 75, 16, "hhhhhhhhhh______", 90, 84, 80, 0);
    addCourse("demo_5", "KU100", "PENDIDIKAN AGAMA ISLAM",         2, 75, 16, "hhhhhhhhhh______", 92, 85, 80, 0);
    addCourse("demo_6", "KU110", "PENDIDIKAN PANCASILA",           2, 75, 16, "hhhhhhhhh_______", 89, 83, 78, 0);
    addCourse("demo_7", "KU106", "PENDIDIKAN BAHASA INDONESIA",    2, 75, 16, "hhhhhhhhh_______", 90, 84, 79, 0);

    auto addTugas = [&](const std::string& id, const std::string& judul, const std::string& course,
                        int sks, double hrs, int est, int done, int wk) {
        if (st->n_tugas >= MAX_TUGAS) return;
        Tugas* t = &st->tugas[st->n_tugas++];
        t->id = id; t->judul = judul; t->course = course;
        t->sks = sks; t->hours_left = hrs; t->est_hours = est; t->done = done; t->week_idx = wk;
        double urg = (t->hours_left <= 0) ? 100.0 : std::max(1.0, 200.0 / (t->hours_left + 1.0));
        t->priority_score = t->done ? 0.0 : (urg + t->sks * 4.0 + t->est_hours * 2.0);
    };

    addTugas("dt1", "Proyek UAS Core Engine C++",  "PEMROGRAMAN DASAR",              4, 18.0,  6, 0, 0);
    addTugas("dt2", "Latihan Induksi & Graf",      "MATEMATIKA DISKRIT",             4, 48.0,  3, 0, 0);
    addTugas("dt3", "Laporan Praktikum Mekanika",  "FISIKA",                         3, 96.0,  4, 0, 1);
    addTugas("dt4", "Reading Comprehension Essay", "KETERAMPILAN BERBAHASA INGGRIS", 3, 120.0, 2, 0, 1);
    addTugas("dt5", "Esai Kaidah PUEBI",           "PENDIDIKAN BAHASA INDONESIA",    2, 140.0, 2, 1, 1);

    auto addMateri = [&](const std::string& course, const std::string& pert,
                         const std::string& judul, const std::string& desk) {
        if (st->n_materi >= MAX_MATERI) return;
        Materi* m = &st->materi[st->n_materi++];
        m->course = course; m->pertemuan = pert; m->judul = judul;
        m->url = "https://spot.upi.edu/mhs"; m->deskripsi = desk;
    };

    addMateri("PEMROGRAMAN DASAR",              "Pertemuan 1",  "Algoritma & Flowchart Dasar",   "Pengantar algoritma, pseudocode, dan flowchart.");
    addMateri("PEMROGRAMAN DASAR",              "Pertemuan 8",  "Fungsi Rekursif & Backtracking","Implementasi algoritma rekursif, merge sort, dan backtracking di C++.");
    addMateri("PEMROGRAMAN DASAR",              "Pertemuan 10", "Pointer Struct & Array 2D",     "Manipulasi pointer memori dan matriks 2 dimensi.");
    addMateri("MATEMATIKA DISKRIT",             "Pertemuan 6",  "Teori Graf & Pencarian DFS",    "Adjacency matrix, lintasan graf, dan depth-first search.");
    addMateri("FISIKA",                         "Pertemuan 4",  "Kinematika & Dinamika Partikel","Hukum Newton dan simulasi gerak partikel.");
    addMateri("KETERAMPILAN BERBAHASA INGGRIS", "Pertemuan 5",  "Academic Reading & Summarizing","Strategi memahami teks akademik dan parafrasa ilmiah.");
    addMateri("PENDIDIKAN AGAMA ISLAM",         "Pertemuan 3",  "Etika Akademik & Integritas",   "Nilai etika mahasiswa dan kejujuran ilmiah.");
    addMateri("PENDIDIKAN PANCASILA",           "Pertemuan 4",  "Pancasila sebagai Sistem Etika","Penerapan nilai Pancasila dalam kehidupan bermasyarakat.");

    // Jadwal kuliah UPI contoh termasuk jam 07:00 (slot 0)
    st->classBusy[0][0] = true; st->classBusy[0][1] = true; st->classBusy[0][2] = true; // Senin 07:00-10:00 (Matdis)
    st->classBusy[0][3] = true; st->classBusy[0][4] = true;                             // Senin 10:00-12:00 (Pancasila)
    st->classBusy[3][2] = true; st->classBusy[3][3] = true; st->classBusy[3][4] = true; // Kamis 09:00-12:00 (Pemdas)
    st->classEntries.push_back({0, 7, 10, "MATEMATIKA DISKRIT"});
    st->classEntries.push_back({0, 10, 12, "PENDIDIKAN PANCASILA"});
    st->classEntries.push_back({3, 9, 12, "PEMROGRAMAN DASAR"});
}

// ------------------------------------------------------------------
// Helper Input Aman CLI (std::cin.clear + std::cin.ignore)
// ------------------------------------------------------------------
static void flushCinLine() {
    std::cin.clear();
    std::cin.ignore(std::numeric_limits<std::streamsize>::max(), '\n');
}

static bool readIntSafe(const std::string& prompt, int& outVal) {
    while (true) {
        std::cout << prompt;
        if (std::cin >> outVal) {
            flushCinLine();
            return true;
        }
        if (std::cin.eof()) return false;
        flushCinLine();
        std::cout << "  [!] Input harus berupa bilangan bulat. Coba lagi.\n";
    }
}

static bool readDoubleSafe(const std::string& prompt, double& outVal) {
    while (true) {
        std::cout << prompt;
        std::string raw;
        if (!std::getline(std::cin, raw)) return false;
        raw = trimStr(raw);
        if (raw.empty()) {
            std::cout << "  [!] Input kosong. Masukkan angka (mis. 3.50).\n";
            continue;
        }
        // Tolak koma desimal secara ramah atau konversi setelah memberitahu user?
        // Ganti ',' menjadi '.' supaya input lokal "3,5" tidak merusak loop!
        for (char& ch : raw) {
            if (ch == ',') ch = '.';
        }
        std::istringstream iss(raw);
        double v = 0.0;
        char extra = '\0';
        if ((iss >> v) && !(iss >> extra)) {
            outVal = v;
            return true;
        }
        std::cin.clear();
        std::cout << "  [!] Input angka tidak valid ('" << raw << "'). Coba lagi.\n";
    }
}

static void printCourseList(const EngineState* st) {
    std::cout << "\n  No | Kode   | Mata Kuliah                      | SKS | Hadir/Held | Min\n";
    std::cout << "  ---+--------+----------------------------------+-----+------------+-----\n";
    char absen[MAX_MATKUL][MAX_PERTEMUAN];
    for (int i = 0; i < st->n_courses; i++) {
        for (int p = 0; p < MAX_PERTEMUAN; p++) absen[i][p] = st->courses[i].meetings[p];
        AbsenSimResult ar = simulasiAbsenRow(&absen[i], st->courses[i].planned, st->courses[i].min_pct, 0, 0);
        std::cout << "  " << std::setw(2) << (i + 1) << " | "
                  << std::left << std::setw(6) << st->courses[i].kode << " | "
                  << std::setw(32) << utf8Truncate(st->courses[i].nama, 32) << " | "
                  << std::right << std::setw(3) << st->courses[i].sks << " | "
                  << std::setw(4) << ar.hadir << "/" << std::left << std::setw(5) << ar.held << " | "
                  << std::right << st->courses[i].min_pct << "%\n";
    }
}

static int pickCourseInteractive(const EngineState* st, const std::string& label) {
    printCourseList(st);
    std::cout << "\n" << label << " (masukkan nomor 1-" << st->n_courses << " atau KODE matkul, mis. TR200): ";
    std::string raw;
    if (!std::getline(std::cin, raw)) return -1;
    raw = trimStr(raw);
    if (raw.empty()) return -1;

    // Cek jika semua digit -> pilih berdasarkan nomor urut
    bool allDigits = true;
    for (unsigned char ch : raw) {
        if (!std::isdigit(ch)) { allDigits = false; break; }
    }
    if (allDigits) {
        int num = std::atoi(raw.c_str());
        if (num >= 1 && num <= st->n_courses) return num - 1;
        std::cout << "  [!] Nomor di luar rentang 1.." << st->n_courses << ".\n";
        return -1;
    }

    // Jika bukan angka -> cari kode matkul memakai binarySearchRekursif
    int idx = findCourseByFieldBinarySearch(st, raw, 1);
    if (idx < 0) idx = findCourseByFieldBinarySearch(st, raw, 0);
    if (idx < 0) {
        std::cout << "  [!] Kode matkul '" << raw << "' tidak ditemukan.\n";
    } else {
        std::cout << "  [BinarySearch] Ditemukan: " << st->courses[idx].kode
                  << " - " << st->courses[idx].nama << "\n";
    }
    return idx;
}

// ------------------------------------------------------------------
// Mode CLI Interaktif (Siap Demo Langsung ke Dosen Pemdas!)
// ------------------------------------------------------------------
static void runInteractiveCli(EngineState* st) {
    if (st->n_courses == 0) {
        loadDemoData(st);
        std::cout << "[INFO] Tidak ada file TSV diberikan — memuat data demo akademis UPI bawaan ("
                  << st->n_courses << " matkul, " << st->n_tugas << " tugas, "
                  << st->n_materi << " materi).\n";
    }

    int choice = -1;
    do {
        std::cout << "\n=============================================================\n"
                  << "  UPI-HUB C++17 CORE ENGINE — PEMROGRAMAN DASAR (TR200)\n"
                  << "  Data aktif: " << st->n_courses << " matkul | "
                  << st->n_tugas << " tugas | " << st->n_materi << " materi\n"
                  << "=============================================================\n"
                  << "  1. Optimizer Target IPK (Backtracking Rekursif)\n"
                  << "  2. Cari Materi Toleran Typo & Fuzzy (Levenshtein + Fuzzy Rekursif)\n"
                  << "  3. Prioritas Tugas, Beban 2D & Jadwal Belajar (MergeSort + Swap)\n"
                  << "  4. Simulasi Absen What-If (Pointer Baris Array 2D + BinarySearch)\n"
                  << "  5. Kalkulator Minimal Nilai UAS (Struct Pointer + Switch-Case)\n"
                  << "  0. Keluar\n"
                  << "-------------------------------------------------------------\n";
        if (!readIntSafe("Pilih menu [0-5]: ", choice)) break;

        switch (choice) {
            case 1: {
                double target = st->target_ipk;
                if (!readDoubleSafe("Target IPK (contoh 3.50): ", target)) { choice = 0; break; }
                int maxN = st->max_combos;
                if (!readIntSafe("Jumlah maksimal kombinasi N (1-100, contoh 10): ", maxN)) { choice = 0; break; }
                maxN = std::max(1, std::min(100, maxN));
                double skenario[MAX_MATKUL][7];
                for (int i = 0; i < st->n_courses; i++)
                    for (int g = 0; g < 7; g++)
                        skenario[i][g] = gradeIndexToPoints(g) * st->courses[i].sks;
                int cg[MAX_MATKUL] = {0};
                std::vector<ComboResult> res;
                cariKombinasiRekursif(
                    st->courses, st->n_courses, 0, skenario,
                    st->hist_points, st->hist_sks, target, cg, 0.0, 0, 0, res, std::max(2000, maxN * 20)
                );
                std::sort(res.begin(), res.end(), [](const ComboResult& a, const ComboResult& b) {
                    if (a.effort != b.effort) return a.effort < b.effort;
                    return a.ipk > b.ipk;
                });
                if ((int)res.size() > maxN) res.resize((size_t)maxN);

                if (res.empty()) {
                    std::cout << "\n  [!] Tidak ada kombinasi nilai yang mencapai IPK "
                              << std::fixed << std::setprecision(2) << target << ".\n";
                } else {
                    std::cout << "\n  Top " << res.size() << " Skenario Target IPK >= "
                              << std::fixed << std::setprecision(2) << target
                              << " (diurutkan dari effort paling ringan):\n";
                    for (size_t s = 0; s < res.size(); s++) {
                        std::cout << "\n  Skenario #" << (s + 1)
                                  << " | IPK Proyeksi: " << std::fixed << std::setprecision(2) << res[s].ipk
                                  << " | Effort: " << res[s].effort << "\n";
                        for (int i = 0; i < st->n_courses; i++) {
                            std::cout << "    - " << std::left << std::setw(32)
                                      << utf8Truncate(st->courses[i].nama, 32)
                                      << " (" << st->courses[i].sks << " SKS) -> "
                                      << GRADE_NAMES[res[s].grades[i]] << "\n";
                        }
                    }
                }
                break;
            }
            case 2: {
                std::string q;
                std::cout << "Kata kunci materi (typo/singkatan didukung, mis. 'algortima' atau 'algflw'): ";
                if (!std::getline(std::cin, q)) { choice = 0; break; }
                auto hits = searchMateri(st, q);
                if (hits.empty()) {
                    std::cout << "  Tidak ada materi yang cocok untuk '" << trimStr(q) << "'.\n";
                } else {
                    std::cout << "\n  Ditemukan " << hits.size() << " materi (menampilkan maks. 15):\n";
                    for (size_t i = 0; i < hits.size() && i < 15; i++) {
                        const Materi& m = st->materi[hits[i].idx];
                        std::cout << "  " << std::setw(2) << (i + 1) << ". [" << hits[i].match_type
                                  << ", d=" << hits[i].dist << "] [" << m.course << " | " << m.pertemuan << "] "
                                  << m.judul << "\n";
                    }
                }
                break;
            }
            case 3: {
                sortTugasWithTieBreak(st->tugas, st->n_tugas);
                std::cout << "\n  === A. PRIORITAS TUGAS (Merge Sort Rekursif + swapTugas) ===\n";
                if (st->n_tugas == 0) {
                    std::cout << "  (Belum ada data tugas)\n";
                } else {
                    std::cout << "  No | Skor  | Status  | Sisa Jam | Mata Kuliah          | Judul Tugas\n";
                    std::cout << "  ---+-------+---------+----------+----------------------+--------------------------\n";
                    for (int i = 0; i < st->n_tugas; i++) {
                        const Tugas& t = st->tugas[i];
                        std::cout << "  " << std::right << std::setw(2) << (i + 1) << " | "
                                  << std::setw(5) << std::fixed << std::setprecision(1) << t.priority_score << " | "
                                  << std::left << std::setw(7) << (t.done ? "SELESAI" : "AKTIF") << " | "
                                  << std::right << std::setw(7) << std::fixed << std::setprecision(1) << t.hours_left << "j | "
                                  << std::left << std::setw(20) << utf8Truncate(t.course, 20) << " | "
                                  << utf8Truncate(t.judul, 30) << "\n";
                    }
                }

                int beban2d[7][3] = {{0}};
                buildWeeklyLoad2D(st, beban2d);
                std::cout << "\n  === B. MATRIKS BEBAN TUGAS 2D (beban2d[7][3]: Hari x Sesi) ===\n";
                std::cout << "  Hari+ | Pagi | Siang | Malam | Total\n";
                std::cout << "  ------+------+-------+-------+------\n";
                for (int d = 0; d < 7; d++) {
                    int tot = beban2d[d][0] + beban2d[d][1] + beban2d[d][2];
                    std::cout << "   H+" << d << "  | "
                              << std::right << std::setw(4) << beban2d[d][0] << " | "
                              << std::setw(5) << beban2d[d][1] << " | "
                              << std::setw(5) << beban2d[d][2] << " | "
                              << std::setw(5) << tot << "\n";
                }

                char absen[MAX_MATKUL][MAX_PERTEMUAN];
                for (int i = 0; i < st->n_courses; i++)
                    for (int p = 0; p < MAX_PERTEMUAN; p++)
                        absen[i][p] = st->courses[i].meetings[p];
                std::string jadwal[7][MAX_SLOTS];
                buildStudySchedule(st, absen, jadwal);
                std::cout << "\n  === C. JADWAL BELAJAR ANTI-BENTROK (Slot mulai 07:00) ===\n";
                std::cout << "  Hari   | Jam   | Mata Kuliah Prioritas\n";
                std::cout << "  -------+-------+-----------------------------------\n";
                for (int d = 0; d < 7; d++) {
                    for (int h = 0; h < MAX_SLOTS; h++) {
                        if (!jadwal[d][h].empty()) {
                            std::cout << "  " << std::left << std::setw(6) << DAY_NAMES[d] << " | "
                                      << std::right << std::setw(2) << (START_HOUR + h) << ":00 | "
                                      << jadwal[d][h] << "\n";
                        }
                    }
                }
                break;
            }
            case 4: {
                int idx = pickCourseInteractive(st, "Pilih matkul untuk simulasi absen");
                if (idx < 0) break;
                int addH = 0, addA = 0;
                if (!readIntSafe("Tambahan Hadir (+H, >=0): ", addH)) { choice = 0; break; }
                if (!readIntSafe("Tambahan Tidak Hadir (+TH, >=0): ", addA)) { choice = 0; break; }

                char absen[MAX_MATKUL][MAX_PERTEMUAN];
                for (int i = 0; i < st->n_courses; i++)
                    for (int p = 0; p < MAX_PERTEMUAN; p++)
                        absen[i][p] = st->courses[i].meetings[p];

                AbsenSimResult r = simulasiAbsenRow(
                    &absen[idx], st->courses[idx].planned, st->courses[idx].min_pct,
                    addH, addA
                );
                std::cout << "\n  === HASIL SIMULASI ABSEN WHAT-IF (simulasiAbsenRow) ===\n"
                          << "  Mata Kuliah            : " << st->courses[idx].kode << " - " << st->courses[idx].nama << "\n"
                          << "  Skenario               : +" << std::max(0, addH) << " Hadir, +"
                          << std::max(0, addA) << " Tidak Hadir\n"
                          << "  Rincian                : Hadir=" << r.hadir << " | Tidak Hadir=" << r.tidak_hadir << "\n"
                          << "  Terlaksana             : " << r.held << " / " << r.planned << " pertemuan\n"
                          << "  Persentase             : " << std::fixed << std::setprecision(1) << r.pct
                          << "% (Batas min " << st->courses[idx].min_pct << "%)\n"
                          << "  Status                 : " << (r.safe ? "AMAN (Memenuhi syarat UAS)" : "BAHAYA (Di bawah batas minimum!)") << "\n"
                          << "  Sisa Jatah Tidak Hadir : " << r.max_absent_left << "x lagi\n";
                break;
            }
            case 5: {
                int idx = pickCourseInteractive(st, "Pilih matkul untuk kalkulator minimal UAS");
                if (idx < 0) break;
                Course tmp = st->courses[idx];
                std::cout << "  (Default saat ini: Absen=" << tmp.komponen[0]
                          << ", Tugas=" << tmp.komponen[1] << ", UTS=" << tmp.komponen[2] << ")\n";
                if (!readDoubleSafe("Nilai Absen (0-100): ", tmp.komponen[0])) { choice = 0; break; }
                if (!readDoubleSafe("Nilai Tugas (0-100): ", tmp.komponen[1])) { choice = 0; break; }
                if (!readDoubleSafe("Nilai UTS   (0-100): ", tmp.komponen[2])) { choice = 0; break; }

                const char* targets[5] = {"A", "AB", "B", "BC", "C"};
                std::cout << "\n  === TARGET MINIMAL NILAI UAS (hitungMinimalUAS via Pointer) ===\n"
                          << "  Mata Kuliah : " << tmp.kode << " - " << tmp.nama << "\n"
                          << "  Bobot       : Absen " << tmp.bobot[0] << "% | Tugas " << tmp.bobot[1]
                          << "% | UTS " << tmp.bobot[2] << "% | UAS " << tmp.bobot[3] << "%\n\n"
                          << "  Target | Min Skor Akhir | Minimal Nilai UAS | Keterangan\n"
                          << "  -------+----------------+-------------------+-------------------------\n";
                for (int t = 0; t < 5; t++) {
                    double minAkhir = gradeTargetMinScore(targets[t]);
                    double need = hitungMinimalUAS(&tmp, minAkhir);
                    std::string ket = (tmp.bobot[3] <= 1e-9 && need > 100.0) ? "Mustahil (bobot UAS 0%)"
                                    : (need > 100.0) ? "Mustahil (>100)"
                                    : (need <= 0.0)  ? "Sudah tercapai (<=0)"
                                                     : "Dapat dicapai";
                    std::cout << "  " << std::left << std::setw(6) << targets[t] << " | "
                              << std::right << std::setw(14) << std::fixed << std::setprecision(1) << minAkhir << " | "
                              << std::setw(17) << std::fixed << std::setprecision(1) << need << " | "
                              << ket << "\n";
                }
                break;
            }
            case 0:
                std::cout << "Keluar dari UPI-Hub C++ Core Engine.\n";
                break;
            default:
                std::cout << "  [!] Menu tidak dikenal. Pilih 0 s.d. 5.\n";
        }
    } while (choice != 0);
}

int main(int argc, char** argv) {
    auto st = std::make_unique<EngineState>();

    if (argc >= 2 && std::string(argv[1]) == "--json") {
        if (argc < 3) {
            std::cerr << "Error: penggunaan: engine.exe --json <file.tsv> [query]\n";
            return 1;
        }
        if (!loadInputFile(argv[2], st.get())) {
            std::cerr << "Error: gagal membuka file input TSV: " << argv[2] << "\n";
            return 1;
        }
        std::string q = (argc >= 4) ? argv[3] : "";
        runFullJson(st.get(), q);
        return 0;
    }

    if (argc >= 2 && std::string(argv[1]) == "--whatif") {
        if (argc < 6) {
            std::cerr << "Error: penggunaan: engine.exe --whatif <file.tsv> <course_id> <add_h> <add_a>\n";
            return 1;
        }
        if (!loadInputFile(argv[2], st.get())) {
            std::cerr << "Error: gagal membuka file input TSV: " << argv[2] << "\n";
            return 1;
        }
        int addH = std::max(0, std::atoi(argv[4]));
        int addA = 0;
        if (argc >= 7) {
            // Kompatibilitas 5 argumen lama (<add_h> <add_i> <add_a>): gabungkan add_i ke add_a
            int addI = std::max(0, std::atoi(argv[5]));
            addA = addI + std::max(0, std::atoi(argv[6]));
        } else {
            addA = std::max(0, std::atoi(argv[5]));
        }
        return runWhatIfJson(st.get(), argv[3], addH, addA);
    }

    if (argc >= 2) {
        if (!loadInputFile(argv[1], st.get())) {
            std::cerr << "[PERINGATAN] Gagal membuka file TSV: " << argv[1]
                      << " — beralih ke data demo bawaan.\n";
        }
    }
    runInteractiveCli(st.get());
    return 0;
}
