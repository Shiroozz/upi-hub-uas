"""Audit fungsional end-to-end untuk C++ Core Engine & Python Bridge."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config  # noqa: E402
import engine_bridge  # noqa: E402


def _fallback_fixture() -> dict:
    return {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {"id": "c1", "kode": "KU100", "nama": "PENDIDIKAN AGAMA ISLAM", "sks": 2, "min_pct": 80, "planned": 16,
             "grade": "", "meetings": ["h"] * 10 + [""] * 6, "komponen": [90, 80, 75, 0]},
            {"id": "c2", "kode": "TR200", "nama": "PEMROGRAMAN DASAR", "sks": 4, "min_pct": 75, "planned": 16,
             "grade": "", "meetings": ["h"] * 10 + [""] * 6, "komponen": [90, 85, 80, 0]},
            {"id": "c3", "kode": "TR104", "nama": "FISIKA", "sks": 3, "min_pct": 75, "planned": 16,
             "grade": "", "meetings": ["h"] * 10 + ["s", "a"] + [""] * 4, "komponen": [85, 78, 70, 0]},
        ],
        "tugas": [],
        "materi": [
            {"judul": "Algoritma Flowchart Dasar", "course": "PEMROGRAMAN DASAR", "pertemuan": "Pertemuan 1",
             "url": "https://spot.upi.edu/mhs/url/1", "deskripsi": "Pengantar algoritma, pseudocode, dan flowchart dasar."},
            {"judul": "Algoritma Flowchart Rekursif", "course": "PEMROGRAMAN DASAR", "pertemuan": "Pertemuan 8",
             "url": "https://spot.upi.edu/mhs/url/2", "deskripsi": "Konsep algoritma rekursif serta pointer di C++."},
            {"judul": "Flowchart Praktikum Fisika", "course": "FISIKA", "pertemuan": "Pertemuan 3",
             "url": "https://spot.upi.edu/mhs/url/3", "deskripsi": "Langkah praktikum dan flowchart pengukuran fisika."},
        ],
    }


def main():
    live_path = os.path.join(os.environ.get("APPDATA", ""), "upi-hub", "data-2607775.json")
    d = None
    if os.path.isfile(live_path):
        try:
            cand = json.load(open(live_path, encoding="utf-8"))
            if cand.get("courses") and cand.get("materi") and any("FISIKA" in c.get("nama", "") for c in cand["courses"]):
                d = cand
        except Exception:
            d = None
    if d is None:
        print("INFO: Menggunakan fixture internal (data lokal belum lengkap / belum punya materi).")
        d = _fallback_fixture()
    r = engine_bridge.run_engine(d, "algortima")
    assert r["ok"], r

    # 1. GPA Target Optimizer
    sks_list = [int(c["sks"]) for c in d["courses"]]
    for combo in r["gpa_combos"]:
        pts = sum(config.GRADES[g] * s for g, s in zip(combo["grades"], sks_list))
        calc_ipk = round(pts / sum(sks_list), 2)
        assert abs(calc_ipk - combo["ipk"]) < 0.02, (calc_ipk, combo["ipk"])
    print(f"PASS 1: GPA Target Optimizer ({len(r['gpa_combos'])} skenario, hitungan IPK akurat)")

    # 2. Kalkulator Minimal UAS (dihitung dinamis dari komponen matkul pertama)
    gb0 = r["grade_breakdown"][0]
    komp = d["courses"][0].get("komponen") or [90, 80, 75, 0]
    w03 = float(komp[0]) * 0.10 + float(komp[1]) * 0.25 + float(komp[2]) * 0.30
    exp_A = (85.0 - w03) / 0.35
    exp_AB = (75.0 - w03) / 0.35
    exp_B = (65.0 - w03) / 0.35
    assert abs(gb0["need_A"] - exp_A) < 0.2 and abs(gb0["need_AB"] - exp_AB) < 0.2 and abs(gb0["need_B"] - exp_B) < 0.2, gb0
    print(f"PASS 2: Kalkulator Minimal UAS akurat ({gb0['nama']}: A>={gb0['need_A']}, AB>={gb0['need_AB']}, B>={gb0['need_B']})")

    # 3. Smart Materi Explorer (typo + exact)
    assert len(r["materi_search"]) >= 1 and r["materi_search"][0]["dist"] <= 2
    r_exact = engine_bridge.run_engine(d, "flowchart")
    assert any(m["dist"] == 0 for m in r_exact["materi_search"]), r_exact["materi_search"]
    print("PASS 3: Smart Materi Explorer akurat (typo='algortima' & exact='flowchart')")

    # 4. Knowledge Graph
    kg = r["knowledge_graph"]
    expected_nodes = min(len(d["materi"]), 160)
    assert len(kg["nodes"]) == expected_nodes and len(kg["edges"]) > 0 and kg["components"] > 0
    print(f"PASS 4: Knowledge Graph akurat ({len(kg['nodes'])}/{len(d['materi'])} node, {len(kg['edges'])} edge, {kg['components']} klaster)")

    # 5. Simulasi Aman Bolos (What-If) pada matkul yang planned-nya sudah penuh (Fisika)
    fisika = next(c for c in d["courses"] if "FISIKA" in c["nama"])
    wi = engine_bridge.whatif_attendance(fisika, 0, 1, 1)
    held_now = len([m for m in fisika["meetings"] if m in ("h", "s", "i", "a")])
    assert wi["held"] == held_now + 2 and wi["safe"] is False, wi
    print(f"PASS 5: Simulasi What-If akurat (Fisika +1I +1A -> {wi['pct']}%, safe={wi['safe']})")

    # 6. Synthetic stress test: Doomsday + Merge Sort Task Prioritizer + Hell-Week Radar
    now = time.time()
    syn = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {"id": "c1", "kode": "T1", "nama": "MATKUL BERISIKO", "sks": 4, "min_pct": 75, "planned": 16,
             "grade": "", "meetings": ["h", "h", "h", "h", "h", "a", "a", "a", "", "", "", "", "", "", "", ""]}
        ],
        "tugas": [
            {"id": "t1", "judul": "Tugas Santai", "course": "MATKUL BERISIKO", "deadline_ts": now + 10 * 86400, "done": False},
            {"id": "t2", "judul": "Tugas Kritis", "course": "MATKUL BERISIKO", "deadline_ts": now + 5 * 3600, "done": False},
            {"id": "t3", "judul": "Tugas Selesai", "course": "MATKUL BERISIKO", "deadline_ts": now + 2 * 3600, "done": True},
        ],
        "materi": [],
    }
    rs = engine_bridge.run_engine(syn, "")
    assert rs["doomsday"]["overall_pass_pct"] < 100.0, rs["doomsday"]
    pt = rs["prioritized_tasks"]
    assert pt[0]["judul"] == "Tugas Kritis" and pt[-1]["judul"] == "Tugas Selesai", pt
    assert rs["hell_weeks"][0] >= 2 and rs["hell_weeks"][1] >= 1, rs["hell_weeks"]
    print(f"PASS 6: Doomsday ({rs['doomsday']['overall_pass_pct']}%), MergeSort (top='{pt[0]['judul']}'), Hell-Week ({rs['hell_weeks'][:3]})")
    print("SEMUA 6 AUDIT FUNGSIONAL LULUS!")


if __name__ == "__main__":
    main()
