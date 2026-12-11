/*
 * engine.cpp — Core Academic Engine untuk UPI-Hub UAS (Pemrograman Dasar C++)
 *
 * Mengimplementasikan seluruh konsep Pemrograman Dasar secara nyata:
 *  1. Variabel, Tipe Data, Operator
 *  2. Percabangan (if, if-else, switch-case)
 *  3. Perulangan (for, while, do-while)
 *  4. Array 1D, Array 2D, dan Array Multidimensi
 *  5. Fungsi, Prosedur, dan String
 *  6. Rekursif (Backtracking, Merge Sort, Binary Search, Levenshtein, DFS, Fuzzy Match)
 *  7. Pointer (struct pointer, swap pointer, passing baris array 2D tanpa mutasi)
 *
 * Dapat dikompilasi sebagai:
 *  - engine.exe : Mode CLI interaktif & JSON pipe untuk engine_bridge.py / app.py
 *  - engine.dll     : Shared library (opsional via ctypes)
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
#include <sstream>
#include <string>
#include <vector>

static const int MAX_MATKUL    = 24;
static const int MAX_PERTEMUAN = 16;
static const int MAX_TUGAS     = 128;
static const int MAX_MATERI    = 160;
static const int MAX_SIM       = 10000;

// Urutan nilai UPI (A..E)
static const char* GRADE_NAMES[7] = {"A", "AB", "B", "BC", "C", "D", "E"};

// ------------------------------------------------------------------
// Struct Data Utama (diakses via Pointer)
// ------------------------------------------------------------------
struct Course {
    std::string id;
    std::string kode;
    std::string nama;
    int sks;
    int min_pct;
    int planned;
    std::string grade;
    double komponen[4]; // [0]=Absen, [1]=Tugas, [2]=UTS, [3]=UAS
    double bobot[4];    // default: 10, 25, 30, 35
    char meetings[MAX_PERTEMUAN]; // 'h','s','i','a','-'
};

struct Tugas {
    std::string id;
    std::string judul;
    std::string course;
    int sks;
    double hours_left;
    int est_hours;
    int done;
    int week_idx; // 0..15
    double priority_score;
};

struct Materi {
    std::string judul;
    std::string course;
    std::string pertemuan;
    std::string url;
    std::string deskripsi;
    int course_idx;
    int meeting_idx;
};

struct GraphNode {
    int id;
    double x, y;
    double vx, vy;
    int degree;
};

// ------------------------------------------------------------------
// Fungsi & Prosedur Dasar: Konversi Nilai (switch-case), String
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
        // Sudah ada nilai resmi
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

    // Prune: jika sisa semua dapat A masih di bawah target, hentikan cabang ini
    double maxRemPts = 0.0;
    int remSks = 0;
    for (int j = idx; j < n; j++) {
        double p = gradeToPoints((courses + j)->grade);
        maxRemPts += ((p >= 0.0) ? p : 4.0) * (courses + j)->sks;
        remSks += (courses + j)->sks;
    }
    if ((histPoints + curPoints + maxRemPts) / (double)(histSks + curSks + remSks) + 1e-6 < targetIpk) {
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
// 2. Kalkulator Minimal Nilai UTS/UAS (Pointer + Array 2D + Switch)
// ------------------------------------------------------------------
struct GradeBreakdownOut {
    double current_weighted;
    double needed_uas_A;
    double needed_uas_AB;
    double needed_uas_B;
    std::string projected_grade;
};

GradeBreakdownOut hitungMinimalUAS(Course* m, double nilaiMatkul[4], double bobotMatkul[4]) {
    // nilaiMatkul: [0]=Absen, [1]=Tugas, [2]=UTS, [3]=UAS
    double sumBobot = 0.0;
    for (int i = 0; i < 4; i++) sumBobot += bobotMatkul[i];
    if (sumBobot <= 0.0) sumBobot = 100.0;

    double w03 = 0.0;
    for (int i = 0; i < 3; i++) {
        w03 += nilaiMatkul[i] * (bobotMatkul[i] / sumBobot);
    }
    double wUas = bobotMatkul[3] / sumBobot;
    if (wUas <= 1e-6) wUas = 0.35;

    GradeBreakdownOut out;
    out.current_weighted = w03 + nilaiMatkul[3] * wUas;
    out.needed_uas_A  = (gradeTargetMinScore("A")  - w03) / wUas;
    out.needed_uas_AB = (gradeTargetMinScore("AB") - w03) / wUas;
    out.needed_uas_B  = (gradeTargetMinScore("B")  - w03) / wUas;
    out.projected_grade = scoreToGrade(out.current_weighted);
    (void)m;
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
    int m = l + (r - l) / 2;
    mergeSortTugasRekursif(arr, l, m);
    mergeSortTugasRekursif(arr, m + 1, r);
    mergeTugas(arr, l, m, r);
}

// ------------------------------------------------------------------
// 4. Smart Materi Explorer (Levenshtein Rekursif + Binary Search Rekursif)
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

// ------------------------------------------------------------------
// 5. Simulasi "Aman Bolos / Izin" (Pointer baris Array 2D absen[N][16])
// ------------------------------------------------------------------
struct AbsenSimResult {
    int held;
    int hadir;
    int sakit;
    int izin;
    int alpa;
    int pct;
    int max_alpha_left;
    bool safe;
};

AbsenSimResult simulasiAbsenRow(const char (*row)[MAX_PERTEMUAN], int planned, int min_pct, int add_h, int add_i, int add_a) {
    char copyRow[MAX_PERTEMUAN];
    for (int k = 0; k < MAX_PERTEMUAN; k++) copyRow[k] = (*row)[k]; // tidak memutasi data asli

    int idx = 0;
    while (idx < planned && idx < MAX_PERTEMUAN && copyRow[idx] != '-') idx++;
    for (int k = 0; k < add_h && idx < planned && idx < MAX_PERTEMUAN; k++) copyRow[idx++] = 'h';
    for (int k = 0; k < add_i && idx < planned && idx < MAX_PERTEMUAN; k++) copyRow[idx++] = 'i';
    for (int k = 0; k < add_a && idx < planned && idx < MAX_PERTEMUAN; k++) copyRow[idx++] = 'a';

    AbsenSimResult r = {0, 0, 0, 0, 0, 100, 0, true};
    for (int k = 0; k < planned && k < MAX_PERTEMUAN; k++) {
        switch (copyRow[k]) {
            case 'h': r.hadir++; r.held++; break;
            case 's': r.sakit++; r.held++; break;
            case 'i': r.izin++;  r.held++; break;
            case 'a': r.alpa++;  r.held++; break;
            default: break;
        }
    }
    if (r.held > 0) {
        r.pct = (int)std::round(100.0 * r.hadir / r.held);
        int allowed = (r.hadir * 100) / (min_pct > 0 ? min_pct : 75) - r.held;
        r.max_alpha_left = std::max(0, allowed);
        r.safe = (r.pct >= min_pct);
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
        if (!visited[v] && *(adjFlat + u * MAX_MATERI + v) > 0.15) {
            dfsGraphRekursif(v, n, adjFlat, visited, compIds, compId);
        }
    }
}

// ------------------------------------------------------------------
// 8. Fuzzy Match Rekursif untuk Command Palette
// ------------------------------------------------------------------
bool fuzzyMatchRekursif(const char* pat, const char* txt) {
    if (*pat == '\0') return true;
    if (*txt == '\0') return false;
    if (std::tolower((unsigned char)*pat) == std::tolower((unsigned char)*txt)) {
        return fuzzyMatchRekursif(pat + 1, txt + 1);
    }
    return fuzzyMatchRekursif(pat, txt + 1);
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
    bool classBusy[7][12] = {{false}};
};

static bool loadInputFile(const std::string& path, EngineState* st) {
    std::ifstream in(path);
    if (!in.is_open()) return false;
    std::string line;
    while (std::getline(in, line)) {
        if (line.empty()) continue;
        auto cols = splitTab(line);
        if (cols[0] == "PROFILE" && cols.size() >= 4) {
            st->hist_sks    = std::atoi(cols[1].c_str());
            st->hist_points = std::atof(cols[2].c_str());
            st->target_ipk  = std::atof(cols[3].c_str());
        } else if (cols[0] == "COURSE" && cols.size() >= 8 && st->n_courses < MAX_MATKUL) {
            Course* c = &st->courses[st->n_courses++];
            c->id      = cols[1];
            c->kode    = cols[2];
            c->nama    = cols[3];
            c->sks     = std::atoi(cols[4].c_str());
            c->min_pct = std::atoi(cols[5].c_str());
            c->planned = std::atoi(cols[6].c_str());
            c->grade   = cols[7];
            std::string mt = (cols.size() >= 9) ? cols[8] : "";
            for (int i = 0; i < MAX_PERTEMUAN; i++) {
                c->meetings[i] = (i < (int)mt.size() && mt[i] != '_') ? mt[i] : '-';
            }
            c->komponen[0] = (cols.size() >= 10) ? std::atof(cols[9].c_str()) : 90.0;
            c->komponen[1] = (cols.size() >= 11) ? std::atof(cols[10].c_str()) : 80.0;
            c->komponen[2] = (cols.size() >= 12) ? std::atof(cols[11].c_str()) : 75.0;
            c->komponen[3] = (cols.size() >= 13) ? std::atof(cols[12].c_str()) : 0.0;
            c->bobot[0] = 10.0; c->bobot[1] = 25.0; c->bobot[2] = 30.0; c->bobot[3] = 35.0;
        } else if (cols[0] == "TUGAS" && cols.size() >= 8 && st->n_tugas < MAX_TUGAS) {
            Tugas* t = &st->tugas[st->n_tugas++];
            t->id         = cols[1];
            t->judul      = cols[2];
            t->course     = cols[3];
            t->sks        = std::atoi(cols[4].c_str());
            t->hours_left = std::atof(cols[5].c_str());
            t->est_hours  = std::atoi(cols[6].c_str());
            t->done       = std::atoi(cols[7].c_str());
            t->week_idx   = (cols.size() >= 9) ? std::atoi(cols[8].c_str()) : 0;
            double urg = (t->hours_left <= 0) ? 100.0 : std::max(1.0, 200.0 / (t->hours_left + 1.0));
            t->priority_score = t->done ? 0.0 : (urg + t->sks * 4.0 + t->est_hours * 2.0);
        } else if (cols[0] == "MATERI" && cols.size() >= 6 && st->n_materi < MAX_MATERI) {
            Materi* m = &st->materi[st->n_materi++];
            m->course      = cols[1];
            m->pertemuan   = cols[2];
            m->judul       = cols[3];
            m->url         = cols[4];
            m->deskripsi   = cols[5];
            m->course_idx  = 0;
            m->meeting_idx = 0;
        } else if (cols[0] == "CLASS" && cols.size() >= 4) {
            int d = std::atoi(cols[1].c_str());
            int sh = std::atoi(cols[2].c_str());
            int eh = std::atoi(cols[3].c_str());
            if (d >= 0 && d < 7) {
                for (int h = sh - 8; h < eh - 8; h++) {
                    if (h >= 0 && h < 12) st->classBusy[d][h] = true;
                }
            }
        }
    }
    return true;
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

    // GPA Optimizer (Rekursif Backtracking)
    int curGrades[MAX_MATKUL] = {0};
    std::vector<ComboResult> combos;
    if (st->n_courses > 0) {
        cariKombinasiRekursif(
            st->courses, st->n_courses, 0, skenario,
            st->hist_points, st->hist_sks, st->target_ipk,
            curGrades, 0.0, 0, 0, combos, 40
        );
        std::sort(combos.begin(), combos.end(), [](const ComboResult& a, const ComboResult& b) {
            return a.effort < b.effort;
        });
        if (combos.size() > 6) combos.resize(6);
    }

    // 2. Task Prioritizer (Merge Sort Rekursif + Pointer) + Beban 2D jadwal[7][3]
    if (st->n_tugas > 1) {
        mergeSortTugasRekursif(st->tugas, 0, st->n_tugas - 1);
    }
    int beban2d[7][3] = {{0}};
    for (int i = 0; i < st->n_tugas; i++) {
        if (!st->tugas[i].done) {
            int day = (int)std::max(0.0, std::min(6.0, st->tugas[i].hours_left / 24.0));
            int slot = i % 3;
            beban2d[day][slot]++;
        }
    }

    // 3. Smart Study & Attendance Scheduler (Array 2D jadwal[7][12])
    std::string jadwal[7][12];
    for (int d = 0; d < 7; d++)
        for (int h = 0; h < 12; h++)
            jadwal[d][h] = "";

    // Urutkan matkul berdasarkan kedekatan batas absen
    std::vector<int> courseOrder;
    for (int i = 0; i < st->n_courses; i++) courseOrder.push_back(i);
    std::sort(courseOrder.begin(), courseOrder.end(), [&](int a, int b) {
        AbsenSimResult ra = simulasiAbsenRow(&absen[a], st->courses[a].planned, st->courses[a].min_pct, 0, 0, 0);
        AbsenSimResult rb = simulasiAbsenRow(&absen[b], st->courses[b].planned, st->courses[b].min_pct, 0, 0, 0);
        return ra.max_alpha_left < rb.max_alpha_left;
    });
    int slotIdx = 0;
    for (int idx : courseOrder) {
        bool placed = false;
        for (int tries = 0; tries < 84; tries++) {
            int pos = (slotIdx * 2 + tries) % 84;
            int d = (pos / 12) % 7;
            int h = pos % 12;
            if (!st->classBusy[d][h] && jadwal[d][h].empty()) {
                jadwal[d][h] = st->courses[idx].nama;
                placed = true;
                break;
            }
        }
        if (!placed) {
            int d = slotIdx % 7;
            int h = (slotIdx * 2) % 12;
            if (jadwal[d][h].empty()) jadwal[d][h] = st->courses[idx].nama;
        }
        slotIdx++;
    }

    // 4. Hell-Week Radar (Array 2D minggu[16][MAX_MATKUL])
    int minggu[16][MAX_MATKUL] = {{0}};
    for (int i = 0; i < st->n_tugas; i++) {
        int w = std::max(0, std::min(15, st->tugas[i].week_idx));
        int ci = 0;
        for (int c = 0; c < st->n_courses; c++) {
            if (st->courses[c].nama == st->tugas[i].course) { ci = c; break; }
        }
        minggu[w][ci]++;
    }

    // 5. Doomsday Simulator (Monte Carlo 10.000 iterasi)
    std::srand(42);
    std::vector<DoomsdayCourse> doom;
    int allPassCount = 0;
    static int simMatrix[MAX_SIM][MAX_MATKUL];
    for (int s = 0; s < MAX_SIM; s++) {
        bool allOk = true;
        for (int c = 0; c < st->n_courses; c++) {
            AbsenSimResult ar = simulasiAbsenRow(&absen[c], st->courses[c].planned, st->courses[c].min_pct, 0, 0, 0);
            int rem = std::max(0, st->courses[c].planned - ar.held);
            int extraH = 0;
            double pAttend = (ar.held > 0) ? (double)ar.hadir / ar.held : 0.85;
            pAttend = std::max(0.55, std::min(0.98, pAttend));
            for (int r = 0; r < rem; r++) {
                if (((double)std::rand() / RAND_MAX) < pAttend) extraH++;
            }
            int finalPct = (st->courses[c].planned > 0)
                ? (int)std::round(100.0 * (ar.hadir + extraH) / st->courses[c].planned)
                : 100;
            bool pass = (finalPct >= st->courses[c].min_pct);
            simMatrix[s][c] = pass ? 1 : 0;
            if (!pass) allOk = false;
        }
        if (allOk) allPassCount++;
    }
    for (int c = 0; c < st->n_courses; c++) {
        int ok = 0;
        for (int s = 0; s < MAX_SIM; s++) ok += simMatrix[s][c];
        DoomsdayCourse dc;
        dc.nama = st->courses[c].nama;
        dc.pass_prob = std::round((100.0 * ok / MAX_SIM) * 10.0) / 10.0;
        dc.attendance_fail_prob = std::round((100.0 - dc.pass_prob) * 10.0) / 10.0;
        doom.push_back(dc);
    }

    // 6. Knowledge Graph (Adjacency Matrix 2D + DFS Rekursif + Force-Directed Physics)
    static double adj[MAX_MATERI][MAX_MATERI];
    int nm = std::min(st->n_materi, MAX_MATERI);
    std::vector<std::vector<std::string>> tokens(nm);
    for (int i = 0; i < nm; i++) {
        std::istringstream iss(toLowerStr(st->materi[i].judul + " " + st->materi[i].course));
        std::string w;
        while (iss >> w) {
            if (w.size() >= 4 && w != "pertemuan" && w != "pengenalan" && w != "konsep" && w != "dasar") {
                tokens[i].push_back(w);
            }
        }
    }
    for (int i = 0; i < nm; i++) {
        for (int j = 0; j < nm; j++) {
            if (i == j) { adj[i][j] = 0.0; continue; }
            int shared = 0;
            for (const auto& tw : tokens[i]) {
                for (const auto& sw : tokens[j]) {
                    if (tw == sw) { shared++; break; }
                }
            }
            int denom = (int)std::max<size_t>(1, std::min(tokens[i].size(), tokens[j].size()));
            double simScore = (double)shared / denom;
            adj[i][j] = (shared >= 2 || simScore >= 0.35) ? std::min(1.0, simScore) : 0.0;
        }
    }
    bool visited[MAX_MATERI] = {false};
    int compIds[MAX_MATERI] = {0};
    int compCount = 0;
    for (int i = 0; i < nm; i++) {
        if (!visited[i]) {
            dfsGraphRekursif(i, nm, &adj[0][0], visited, compIds, compCount++);
        }
    }
    std::vector<GraphNode> nodes(nm);
    for (int i = 0; i < nm; i++) {
        double angle = (nm > 0) ? (6.28318 * i / nm) : 0.0;
        nodes[i] = {i, 240.0 + 160.0 * std::cos(angle), 180.0 + 120.0 * std::sin(angle), 0.0, 0.0, 0};
        for (int j = 0; j < nm; j++) if (adj[i][j] > 0.15) nodes[i].degree++;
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
                if (adj[i][j] > 0.15) {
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

    // 7. Smart Materi Search (Typo-tolerant adaptif + konteks)
    struct SearchHit {
        int dist;
        int idx;
        std::string matched;
    };
    std::string qLow = toLowerStr(trimStr(query));
    std::vector<SearchHit> searchHits;
    if (!qLow.empty()) {
        int qLen = (int)qLow.size();
        int maxDist = (qLen <= 3) ? 0 : ((qLen <= 5) ? 1 : 2);
        for (int i = 0; i < st->n_materi; i++) {
            std::string hay = toLowerStr(
                st->materi[i].judul + " " + st->materi[i].deskripsi + " " +
                st->materi[i].course + " " + st->materi[i].pertemuan
            );
            if (hay.find(qLow) != std::string::npos) {
                searchHits.push_back({0, i, qLow});
            } else if (maxDist > 0) {
                std::istringstream iss(hay);
                std::string rawTok;
                int bestDist = 99;
                std::string bestTok;
                while (iss >> rawTok) {
                    std::string tok;
                    for (unsigned char ch : rawTok) {
                        if (std::isalnum(ch)) tok.push_back((char)ch);
                    }
                    if (tok.empty()) continue;
                    if (std::abs((int)tok.size() - qLen) > maxDist) continue;
                    int d = levenshteinRekursif(qLow, tok);
                    if (d < bestDist) {
                        bestDist = d;
                        bestTok = tok;
                    }
                }
                if (bestDist <= maxDist) searchHits.push_back({bestDist, i, bestTok});
            }
        }
        std::sort(searchHits.begin(), searchHits.end(), [](const SearchHit& a, const SearchHit& b) {
            if (a.dist != b.dist) return a.dist < b.dist;
            return a.idx < b.idx;
        });
    }

    // 8. UPI-Hub Wrapped Stats
    int totSks = 0, totHadir = 0, totHeld = 0, totAlpa = 0;
    for (int i = 0; i < st->n_courses; i++) {
        totSks += st->courses[i].sks;
        AbsenSimResult ar = simulasiAbsenRow(&absen[i], st->courses[i].planned, st->courses[i].min_pct, 0, 0, 0);
        totHadir += ar.hadir;
        totHeld  += ar.held;
        totAlpa  += ar.alpa;
    }
    double overallAttend = totHeld > 0 ? (100.0 * totHadir / totHeld) : 100.0;
    std::string persona = "Steady Scholar";
    if (overallAttend >= 95.0) persona = "Absensi Sultan (Anti-Bolos)";
    else if (totAlpa >= 3)     persona = "Survivor Zona 75%";
    else if (st->n_materi >= 60) persona = "Kolektor Materi SPOT";

    // Output JSON
    std::cout << "{\n";
    std::cout << "  \"engine\": \"C++17 Core Engine\",\n";
    std::cout << "  \"gpa_combos\": [\n";
    for (size_t i = 0; i < combos.size(); i++) {
        std::cout << "    {\"ipk\": " << std::fixed << std::setprecision(2) << combos[i].ipk
                  << ", \"effort\": " << combos[i].effort << ", \"grades\": [";
        for (int c = 0; c < st->n_courses; c++) {
            std::cout << "\"" << GRADE_NAMES[combos[i].grades[c]] << "\"" << (c + 1 < st->n_courses ? "," : "");
        }
        std::cout << "]}" << (i + 1 < combos.size() ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"grade_breakdown\": [\n";
    for (int i = 0; i < st->n_courses; i++) {
        GradeBreakdownOut gb = hitungMinimalUAS(&st->courses[i], st->courses[i].komponen, st->courses[i].bobot);
        std::cout << "    {\"nama\": \"" << jsonEscape(st->courses[i].nama) << "\""
                  << ", \"projected\": \"" << gb.projected_grade << "\""
                  << ", \"need_A\": " << std::fixed << std::setprecision(1) << gb.needed_uas_A
                  << ", \"need_AB\": " << gb.needed_uas_AB
                  << ", \"need_B\": " << gb.needed_uas_B << "}"
                  << (i + 1 < st->n_courses ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"prioritized_tasks\": [\n";
    for (int i = 0; i < st->n_tugas; i++) {
        std::cout << "    {\"id\": \"" << jsonEscape(st->tugas[i].id) << "\""
                  << ", \"judul\": \"" << jsonEscape(st->tugas[i].judul) << "\""
                  << ", \"course\": \"" << jsonEscape(st->tugas[i].course) << "\""
                  << ", \"score\": " << std::fixed << std::setprecision(1) << st->tugas[i].priority_score
                  << ", \"done\": " << (st->tugas[i].done ? "true" : "false") << "}"
                  << (i + 1 < st->n_tugas ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"study_schedule\": [\n";
    const char* days[7] = {"Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"};
    bool firstSched = true;
    for (int d = 0; d < 7; d++) {
        for (int h = 0; h < 12; h++) {
            if (!jadwal[d][h].empty()) {
                if (!firstSched) std::cout << ",\n";
                firstSched = false;
                std::cout << "    {\"day\": \"" << days[d] << "\", \"slot\": \"" << (8 + h) << ":00\", \"course\": \"" << jsonEscape(jadwal[d][h]) << "\"}";
            }
        }
    }
    std::cout << "\n  ],\n";

    std::cout << "  \"hell_weeks\": [";
    for (int w = 0; w < 16; w++) {
        int sumW = 0;
        for (int c = 0; c < st->n_courses; c++) sumW += minggu[w][c];
        std::cout << sumW << (w < 15 ? "," : "");
    }
    std::cout << "],\n";

    std::cout << "  \"doomsday\": {\"overall_pass_pct\": " << std::fixed << std::setprecision(1)
              << (100.0 * allPassCount / MAX_SIM) << ", \"courses\": [\n";
    for (size_t i = 0; i < doom.size(); i++) {
        std::cout << "    {\"nama\": \"" << jsonEscape(doom[i].nama) << "\", \"pass_pct\": " << doom[i].pass_prob
                  << ", \"fail_pct\": " << doom[i].attendance_fail_prob << "}"
                  << (i + 1 < doom.size() ? "," : "") << "\n";
    }
    std::cout << "  ]},\n";

    std::cout << "  \"knowledge_graph\": {\"components\": " << compCount << ", \"nodes\": [\n";
    for (int i = 0; i < nm; i++) {
        std::cout << "    {\"id\": " << i << ", \"label\": \"" << jsonEscape(st->materi[i].judul.substr(0, 48)) << "\""
                  << ", \"course\": \"" << jsonEscape(st->materi[i].course) << "\""
                  << ", \"url\": \"" << jsonEscape(st->materi[i].url) << "\""
                  << ", \"x\": " << std::fixed << std::setprecision(1) << nodes[i].x
                  << ", \"y\": " << nodes[i].y << ", \"comp\": " << compIds[i] << "}"
                  << (i + 1 < nm ? "," : "") << "\n";
    }
    std::cout << "  ], \"edges\": [\n";
    bool firstEdge = true;
    for (int i = 0; i < nm; i++) {
        for (int j = i + 1; j < nm; j++) {
            if (adj[i][j] > 0.15) {
                if (!firstEdge) std::cout << ",\n";
                firstEdge = false;
                std::cout << "    {\"a\": " << i << ", \"b\": " << j << ", \"w\": " << std::fixed << std::setprecision(2) << adj[i][j] << "}";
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
                  << "\", \"url\": \"" << jsonEscape(m.url)
                  << "\", \"dist\": " << searchHits[i].dist << "}"
                  << (i + 1 < searchHits.size() && i + 1 < 20 ? "," : "") << "\n";
    }
    std::cout << "  ],\n";

    std::cout << "  \"wrapped\": {\n"
              << "    \"total_courses\": " << st->n_courses << ",\n"
              << "    \"total_sks\": " << totSks << ",\n"
              << "    \"total_materi\": " << st->n_materi << ",\n"
              << "    \"attendance_pct\": " << std::fixed << std::setprecision(1) << overallAttend << ",\n"
              << "    \"total_alpa\": " << totAlpa << ",\n"
              << "    \"persona\": \"" << jsonEscape(persona) << "\"\n"
              << "  }\n";
    std::cout << "}\n";
}

// ------------------------------------------------------------------
// Mode CLI Interaktif (untuk Demo langsung ke Dosen Pemdas!)
// ------------------------------------------------------------------
static void runInteractiveCli(EngineState* st) {
    int choice = 0;
    do {
        std::cout << "\n=== UPI-HUB C++ CORE ENGINE (PEMROGRAMAN DASAR) ===\n"
                  << "1. GPA Target Optimizer (Backtracking Rekursif)\n"
                  << "2. Smart Materi Explorer (Levenshtein Rekursif)\n"
                  << "3. Doomsday Monte Carlo Simulator (10.000x)\n"
                  << "4. Simulasi Aman Bolos (Pointer Baris Array 2D)\n"
                  << "5. Kalkulator Minimal Nilai UAS (Pointer + Switch)\n"
                  << "0. Keluar\nPilih menu: ";
        if (!(std::cin >> choice)) break;
        std::cin.ignore();

        switch (choice) {
            case 1: {
                double target = st->target_ipk;
                std::cout << "Target IPK (contoh 3.50): ";
                std::cin >> target;
                double skenario[MAX_MATKUL][7];
                for (int i = 0; i < st->n_courses; i++)
                    for (int g = 0; g < 7; g++)
                        skenario[i][g] = gradeIndexToPoints(g) * st->courses[i].sks;
                int cg[MAX_MATKUL] = {0};
                std::vector<ComboResult> res;
                cariKombinasiRekursif(st->courses, st->n_courses, 0, skenario, st->hist_points, st->hist_sks, target, cg, 0, 0, 0, res, 5);
                std::cout << "Ditemukan " << res.size() << " skenario:\n";
                for (const auto& r : res) {
                    std::cout << " - IPK " << r.ipk << " : ";
                    for (int i = 0; i < st->n_courses; i++) std::cout << GRADE_NAMES[r.grades[i]] << " ";
                    std::cout << "\n";
                }
                break;
            }
            case 2: {
                std::string q;
                std::cout << "Kata kunci materi (boleh typo, misal 'algortima'): ";
                std::getline(std::cin, q);
                std::string ql = toLowerStr(trimStr(q));
                for (int i = 0; i < st->n_materi; i++) {
                    std::string h = toLowerStr(st->materi[i].judul);
                    if (h.find(ql) != std::string::npos || levenshteinRekursif(ql, h.substr(0, ql.size())) <= 2) {
                        std::cout << " * [" << st->materi[i].course << "] " << st->materi[i].judul << "\n";
                    }
                }
                break;
            }
            case 3:
            case 4:
            case 5:
                runFullJson(st, "");
                break;
            case 0:
                std::cout << "Keluar.\n";
                break;
            default:
                std::cout << "Menu tidak dikenal.\n";
        }
    } while (choice != 0);
}

int main(int argc, char** argv) {
    EngineState st;
    if (argc >= 3 && std::string(argv[1]) == "--json") {
        loadInputFile(argv[2], &st);
        std::string q = (argc >= 4) ? argv[3] : "";
        runFullJson(&st, q);
        return 0;
    }
    if (argc >= 2) {
        loadInputFile(argv[1], &st);
    }
    runInteractiveCli(&st);
    return 0;
}
