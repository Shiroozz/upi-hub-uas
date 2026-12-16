"""Audit fungsional end-to-end & regresi P0 untuk C++ Core Engine & Python Bridge."""
import glob
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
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
             "grade": "", "meetings": ["h"] * 10 + ["a", "a"] + [""] * 4, "komponen": [85, 78, 70, 0]},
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


def _detect_live_or_fixture() -> dict:
    """Auto-detect file data user di %APPDATA%\\upi-hub tanpa hardcode NIM pribadi."""
    data_dir = os.path.join(os.environ.get("APPDATA", ""), "upi-hub")
    candidates = sorted(glob.glob(os.path.join(data_dir, "data-*.json")))
    for path in candidates:
        try:
            with open(path, encoding="utf-8") as f:
                cand = json.load(f)
            if cand.get("courses") and cand.get("materi"):
                print(f"INFO: Menggunakan data lokal terdeteksi ({os.path.basename(path)}).")
                return cand
        except Exception:
            continue
    print("INFO: Menggunakan fixture generik internal.")
    return _fallback_fixture()


def main():
    d = _detect_live_or_fixture()
    fx = _fallback_fixture()

    r = engine_bridge.run_engine(d, "algortima")
    assert r["ok"], r

    # 1. GPA Target Optimizer (valid termasuk bila profile.history tidak kosong)
    hist = (d.get("profile") or {}).get("history") or []
    hist_sks = sum(int(h.get("sks") or 0) for h in hist)
    hist_pts = sum(float(h.get("points") or 0.0) for h in hist)
    sks_list = [int(c.get("sks") or 0) for c in d["courses"]]
    tot_sks = hist_sks + sum(sks_list)
    for combo in r["gpa_combos"]:
        pts = hist_pts + sum(config.GRADES[g] * s for g, s in zip(combo["grades"], sks_list))
        calc_ipk = round(pts / tot_sks, 2) if tot_sks > 0 else 0.0
        assert abs(calc_ipk - combo["ipk"]) < 0.02, (calc_ipk, combo["ipk"])
    # Verifikasi eksplisit dengan history tidak kosong
    d_hist = {
        "profile": {"target_ipk": 3.55, "history": [{"term": "2025/1", "sks": 20, "points": 68.0}]},
        "courses": fx["courses"],
        "tugas": [],
        "materi": [],
    }
    r_hist = engine_bridge.run_engine(d_hist, "")
    assert r_hist["ok"] and len(r_hist["gpa_combos"]) >= 1, r_hist
    h_sks_list = [int(c["sks"]) for c in d_hist["courses"]]
    for combo in r_hist["gpa_combos"]:
        pts = 68.0 + sum(config.GRADES[g] * s for g, s in zip(combo["grades"], h_sks_list))
        calc_ipk = round(pts / (20 + sum(h_sks_list)), 2)
        assert abs(calc_ipk - combo["ipk"]) < 0.02, (calc_ipk, combo["ipk"])
    print(f"PASS 1: GPA Target Optimizer ({len(r['gpa_combos'])} skenario + uji history non-kosong akurat)")

    # 2. Kalkulator Minimal UAS (membaca Course* m->komponen & m->bobot via pointer)
    course0 = d["courses"][0]
    gb0 = r["grade_breakdown"][0]
    bobot0 = engine_bridge._normalize_bobot(course0.get("bobot"))
    if bobot0[3] <= 0.0:
        r_fx_gb = engine_bridge.run_engine(fx, "")
        assert r_fx_gb["ok"], r_fx_gb
        course0 = fx["courses"][0]
        gb0 = r_fx_gb["grade_breakdown"][0]
        bobot0 = engine_bridge._normalize_bobot(course0.get("bobot"))
    sum_bobot = sum(bobot0)
    komp = engine_bridge._normalize_four_floats(course0.get("komponen"), [90.0, 80.0, 75.0, 0.0])
    w03 = sum(komp[i] * (bobot0[i] / sum_bobot) for i in range(3))
    w_uas = bobot0[3] / sum_bobot
    exp_A = (85.0 - w03) / w_uas
    exp_AB = (75.0 - w03) / w_uas
    exp_B = (65.0 - w03) / w_uas
    assert abs(gb0["need_A"] - exp_A) < 0.2 and abs(gb0["need_AB"] - exp_AB) < 0.2 and abs(gb0["need_B"] - exp_B) < 0.2, gb0
    assert gb0["bobot"] == [round(b, 1) for b in bobot0], (gb0["bobot"], bobot0)
    print(f"PASS 2: Kalkulator Minimal UAS akurat ({gb0['nama']}: A>={gb0['need_A']}, AB>={gb0['need_AB']}, B>={gb0['need_B']}, bobot={gb0['bobot']})")

    # 3. Smart Materi Explorer (typo + exact + fuzzy subsequence)
    r_fx_typo = engine_bridge.run_engine(fx, "algortima")
    assert r_fx_typo["ok"] and len(r_fx_typo["materi_search"]) >= 1 and r_fx_typo["materi_search"][0]["dist"] <= 2, r_fx_typo
    r_exact = engine_bridge.run_engine(fx, "flowchart")
    assert any(m["dist"] == 0 for m in r_exact["materi_search"]), r_exact["materi_search"]
    r_fuzzy = engine_bridge.run_engine(fx, "algflw")
    assert any(m.get("match_type") == "fuzzy" for m in r_fuzzy["materi_search"]), r_fuzzy["materi_search"]
    print("PASS 3: Smart Materi Explorer akurat (typo='algortima', exact='flowchart', fuzzy='algflw')")

    # 4. Knowledge Graph (hingga MAX_MATERI=1024)
    kg = r["knowledge_graph"]
    expected_nodes = min(len(d["materi"]), 1024)
    assert len(kg["nodes"]) == expected_nodes and kg["components"] > 0
    if len(d["materi"]) >= 2:
        assert "degree" in kg["nodes"][0]
    print(f"PASS 4: Knowledge Graph akurat ({len(kg['nodes'])}/{len(d['materi'])} node, {len(kg['edges'])} edge, {kg['components']} klaster)")

    # 5. Simulasi What-If via C++ engine.exe --whatif (Hadir/Tidak Hadir + kompatibilitas lama + rounding 84.6% + planned-based)
    fisika = next((c for c in d["courses"] if "FISIKA" in c.get("nama", "").upper()), fx["courses"][2])
    wi1 = engine_bridge.whatif_attendance(fisika, 0, 2)
    assert wi1["ok"] and wi1.get("engine") == "C++17", wi1
    held_now = len([m for m in (fisika.get("meetings") or []) if m in ("h", "s", "i", "a")])
    assert wi1["held"] == held_now + 2 and wi1["safe"] is False, wi1
    assert wi1["tidak_hadir"] == wi1["alpa"] and wi1["max_absent_left"] == wi1["max_alpha_left"], wi1

    # Signature baru (state, course_id, add_h, add_a) & kompatibilitas lama (state, course_id, add_h, add_i, add_a)
    wi2 = engine_bridge.whatif_attendance(fx, "c3", 0, 2)
    wi2_legacy = engine_bridge.whatif_attendance(fx, "c3", 0, 1, 1)
    assert wi2["ok"] and wi2.get("engine") == "C++17" and wi2["held"] == 14 and wi2["safe"] is False, wi2
    assert wi2 == wi2_legacy, (wi2, wi2_legacy)

    # Uji batas pembulatan: 11/13 = 84.615% dengan min_pct=85 WAJIB safe=False (bukan dibulatkan jadi 85%!)
    edge_course = {
        "id": "edge85", "kode": "EG85", "nama": "UJI PEMBULATAN",
        "sks": 2, "min_pct": 85, "planned": 16,
        "meetings": ["h"] * 11 + ["a", "a"] + [""] * 3,
    }
    wi_edge = engine_bridge.whatif_attendance(edge_course, 0, 0)
    assert wi_edge["ok"] and wi_edge["engine"] == "C++17" and wi_edge["safe"] is False and wi_edge["pct"] < 85.0, wi_edge

    # Uji max_absent_left berbasis planned=16: baru hadir 1/1 (min 75%) -> jatah tidak hadir = 4x (bukan 0x!)
    early_course = {
        "id": "early1", "kode": "ER01", "nama": "AWAL SEMESTER",
        "sks": 2, "min_pct": 75, "planned": 16,
        "meetings": ["h"] + [""] * 15,
    }
    wi_early = engine_bridge.whatif_attendance(early_course, 0, 0)
    assert wi_early["ok"] and wi_early["safe"] is True and wi_early["max_absent_left"] == 4 and wi_early["max_alpha_left"] == 4, wi_early

    # Uji course dengan id whitespace-only ("   ") tidak menghasilkan id kosong / gagal lookup
    ws_course = {
        "id": "   ", "kode": "WS01", "nama": "ID WHITESPACE",
        "sks": 2, "min_pct": 75, "planned": 16,
        "meetings": ["h"] * 8 + [""] * 8,
    }
    wi_ws = engine_bridge.whatif_attendance(ws_course, 1, 1)
    assert wi_ws["ok"] and wi_ws.get("engine") == "C++17" and wi_ws.get("id") == "c_whatif", wi_ws
    assert wi_ws["held"] == 10 and wi_ws["hadir"] == 9 and wi_ws["tidak_hadir"] == 1 and wi_ws["safe"] is True, wi_ws
    print(f"PASS 5: Simulasi What-If C++ akurat (Fisika -> {wi1['pct']}%, 84.6%<85 safe=False, awal 1/16 jatah tidak hadir={wi_early['max_absent_left']}x, id whitespace aman)")

    # 6. Synthetic stress test: Doomsday + Merge Sort + Hell-Week (skip done=True) + weekly_load_2d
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
            {"id": "t3", "judul": "Tugas Mendesak 2", "course": "MATKUL BERISIKO", "deadline_ts": now + 12 * 3600, "done": False},
            {"id": "t4", "judul": "Tugas Selesai", "course": "MATKUL BERISIKO", "deadline_ts": now + 2 * 3600, "done": True},
        ],
        "materi": [],
        "schedule": [
            {"day": "Senin", "start": "07:00", "end": "09:00", "course": "MATKUL BERISIKO"},
        ],
    }
    rs = engine_bridge.run_engine(syn, "")
    assert rs["ok"], rs
    assert rs["doomsday"]["overall_pass_pct"] < 100.0, rs["doomsday"]
    pt = rs["prioritized_tasks"]
    assert pt[0]["judul"] == "Tugas Kritis" and pt[-1]["judul"] == "Tugas Selesai", pt
    # Minggu 0 harus 2 tugas aktif (t4 done=True tidak ikut dihitung!), minggu 1 = 1 tugas aktif
    assert rs["hell_weeks"][0] == 2 and rs["hell_weeks"][1] == 1, rs["hell_weeks"]
    assert len(rs["weekly_load_2d"]) == 7 and sum(x["total"] for x in rs["weekly_load_2d"]) == 3, rs["weekly_load_2d"]
    # Slot Senin 7:00 & 8:00 harus terblokir oleh jadwal kuliah 07:00-09:00
    for sl in rs["study_schedule"]:
        assert not (sl["day"] == "Senin" and sl["slot"] in ("7:00", "8:00")), rs["study_schedule"]
    print(f"PASS 6: Doomsday ({rs['doomsday']['overall_pass_pct']}%), MergeSort (top='{pt[0]['judul']}'), Hell-Week ({rs['hell_weeks'][:3]}), Beban2D & Anti-Bentrok 07:00")

    # 7. Regresi P0: scoreToGrade(>=105) == "A"
    st_grade = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {"id": "g1", "kode": "G105", "nama": "NILAI BONUS", "sks": 3, "min_pct": 75, "planned": 16,
             "grade": "", "meetings": ["h"] * 10, "komponen": [105, 105, 105, 105]},
        ],
        "tugas": [], "materi": [],
    }
    rg = engine_bridge.run_engine(st_grade, "")
    assert rg["ok"] and rg["grade_breakdown"][0]["projected"] == "A", rg["grade_breakdown"]
    print("PASS 7: Regresi scoreToGrade(105) == 'A' lulus")

    # 8. Regresi P0: sks=0 pada 14 matkul tidak hang / tidak NaN
    t0 = time.perf_counter()
    st_zero = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {"id": f"z{i}", "kode": f"Z{i:02d}", "nama": f"MATKUL NOL {i}", "sks": 0, "min_pct": 75, "planned": 16,
             "grade": "", "meetings": ["h"] * 4}
            for i in range(14)
        ],
        "tugas": [], "materi": [],
    }
    rz = engine_bridge.run_engine(st_zero, "")
    dt_zero = time.perf_counter() - t0
    assert rz["ok"] and rz["gpa_combos"] == [] and dt_zero < 2.0, (dt_zero, rz)
    print(f"PASS 8: Regresi 14 matkul sks=0 bebas hang/NaN ({dt_zero*1000:.0f} ms)")

    # 9. Regresi P0: >160 materi (200 materi) tidak terpotong + pemotongan UTF-8 aman tanpa \ufffd
    utf8_title = ("A" * 47) + "\u2014 Judul Em-Dash Panjang"
    st_big = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": fx["courses"][:1],
        "tugas": [],
        "materi": [
            {"judul": utf8_title if i == 0 else f"Materi Algoritma Rekursif Ke-{i}",
             "course": "PENDIDIKAN AGAMA ISLAM", "pertemuan": f"Pertemuan {(i % 16) + 1}",
             "url": f"https://spot.upi.edu/mhs/url/{i}", "deskripsi": "Deskripsi materi."}
            for i in range(200)
        ],
    }
    rb = engine_bridge.run_engine(st_big, "")
    assert rb["ok"], rb
    assert rb["wrapped"]["total_materi"] == 200, rb["wrapped"]
    assert len(rb["knowledge_graph"]["nodes"]) == 200, len(rb["knowledge_graph"]["nodes"])
    lbl0 = rb["knowledge_graph"]["nodes"][0]["label"]
    assert "\ufffd" not in lbl0 and lbl0 == "A" * 47, repr(lbl0)
    print("PASS 9: Regresi 200 materi (>160) & pemotongan UTF-8 aman tanpa \\ufffd lulus")

    # 10. Regresi P0: komponen < 4 elemen tidak crash IndexError
    st_short = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {"id": "s1", "kode": "S01", "nama": "KOMPONEN PENDEK", "sks": 3, "min_pct": 75, "planned": 16,
             "grade": "", "meetings": ["h"] * 8, "komponen": [90, 80]},
        ],
        "tugas": [], "materi": [],
    }
    rsh = engine_bridge.run_engine(st_short, "")
    assert rsh["ok"] and len(rsh["grade_breakdown"]) == 1, rsh
    print("PASS 10: Regresi komponen < 4 elemen tidak crash lulus")

    # 11. Regresi P0: file input hilang -> exit code non-zero + stderr berisi pesan error
    missing_path = os.path.join(tempfile.gettempdir(), "upihub_definitely_missing_12345.tsv")
    p_json = subprocess.run([engine_bridge.ENGINE_EXE, "--json", missing_path], capture_output=True, text=True)
    assert p_json.returncode != 0 and p_json.stderr.strip(), (p_json.returncode, p_json.stderr)
    p_wi = subprocess.run([engine_bridge.ENGINE_EXE, "--whatif", missing_path, "c1", "0", "0"], capture_output=True, text=True)
    assert p_wi.returncode != 0 and p_wi.stderr.strip(), (p_wi.returncode, p_wi.stderr)
    print("PASS 11: Regresi file input hilang return non-zero + stderr lulus")

    # 12. Kontrak antar-modul: export_tsv_for_cli menghasilkan file TSV valid untuk engine.exe
    cli_tsv = engine_bridge.export_tsv_for_cli(fx)
    assert os.path.isfile(cli_tsv) and os.path.getsize(cli_tsv) > 0, cli_tsv
    p_cli_check = subprocess.run([engine_bridge.ENGINE_EXE, "--json", cli_tsv], capture_output=True, text=True)
    assert p_cli_check.returncode == 0 and json.loads(p_cli_check.stdout)["wrapped"]["total_courses"] == 3
    print(f"PASS 12: export_tsv_for_cli valid ({cli_tsv})")

    # 13. Paket 2: Smart Materi Search multi-kata + typo + fuzzy token + penolakan noise
    r_mw_typo = engine_bridge.run_engine(fx, "algortima rekursif")
    assert r_mw_typo["ok"] and len(r_mw_typo["materi_search"]) >= 1, r_mw_typo
    assert "Rekursif" in r_mw_typo["materi_search"][0]["judul"] and r_mw_typo["materi_search"][0]["dist"] <= 2, r_mw_typo["materi_search"]
    r_mw_both_typo = engine_bridge.run_engine(fx, "algortima rekrsif")
    assert r_mw_both_typo["ok"] and any("Rekursif" in m["judul"] for m in r_mw_both_typo["materi_search"]), r_mw_both_typo["materi_search"]
    r_mw_exact = engine_bridge.run_engine(fx, "pemrograman dasar")
    assert r_mw_exact["ok"] and len(r_mw_exact["materi_search"]) >= 2 and r_mw_exact["materi_search"][0]["dist"] == 0, r_mw_exact["materi_search"]
    r_mw_fuzzy = engine_bridge.run_engine(fx, "algflw rekursif")
    assert r_mw_fuzzy["ok"] and any("Rekursif" in m["judul"] and m.get("match_type") == "fuzzy" for m in r_mw_fuzzy["materi_search"]), r_mw_fuzzy["materi_search"]
    r_noise = engine_bridge.run_engine(fx, "zz")
    assert r_noise["ok"] and len(r_noise["materi_search"]) == 0, r_noise["materi_search"]
    print("PASS 13: Smart Materi Search multi-kata + typo + fuzzy token + tolak noise 'zz' lulus")

    # 14. Paket 2: Bobot komponen custom Course.bobot[4] (custom, non-100, fallback 0, dan bobot UAS=0)
    st_bobot = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {
                "id": "b1", "kode": "BB01", "nama": "BOBOT CUSTOM 15-25-30-30",
                "sks": 3, "min_pct": 75, "planned": 16, "grade": "", "meetings": ["h"] * 8,
                "komponen": [90, 80, 75, 0], "bobot": [15, 25, 30, 30],
            },
            {
                "id": "b2", "kode": "BB02", "nama": "BOBOT NON-100 (SUM=80)",
                "sks": 3, "min_pct": 75, "planned": 16, "grade": "", "meetings": ["h"] * 8,
                "komponen": [90, 80, 75, 0], "bobot": [10, 20, 30, 20],
            },
            {
                "id": "b3", "kode": "BB03", "nama": "BOBOT UAS NOL",
                "sks": 3, "min_pct": 75, "planned": 16, "grade": "", "meetings": ["h"] * 8,
                "komponen": [90, 80, 75, 0], "bobot": [20, 40, 40, 0],
            },
            {
                "id": "b4", "kode": "BB04", "nama": "BOBOT TOTAL NOL FALLBACK",
                "sks": 3, "min_pct": 75, "planned": 16, "grade": "", "meetings": ["h"] * 8,
                "komponen": [90, 80, 75, 0], "bobot": [0, 0, 0, 0],
            },
        ],
        "tugas": [], "materi": [],
    }
    rbob = engine_bridge.run_engine(st_bobot, "")
    assert rbob["ok"] and len(rbob["grade_breakdown"]) == 4, rbob
    gb1, gb2, gb3, gb4 = rbob["grade_breakdown"]
    # b1: w03 = 90*0.15 + 80*0.25 + 75*0.30 = 56.0; need_A=(85-56)/0.30=96.7, need_AB=63.3, need_B=30.0
    assert gb1["bobot"] == [15.0, 25.0, 30.0, 30.0], gb1
    assert abs(gb1["need_A"] - 96.7) < 0.2 and abs(gb1["need_AB"] - 63.3) < 0.2 and abs(gb1["need_B"] - 30.0) < 0.2, gb1
    # b2: sum=80 -> w03 = (90*10+80*20+75*30)/80 = 59.375; wUas=0.25; need_A=(85-59.375)/0.25 = 102.5
    assert gb2["bobot"] == [10.0, 20.0, 30.0, 20.0], gb2
    assert abs(gb2["need_A"] - 102.5) < 0.2, gb2
    # b3: bobot UAS=0 -> w03 = 90*0.2+80*0.4+75*0.4 = 80.0 -> projected AB; need_A sentinel >= 999, need_AB == 0.0
    assert gb3["bobot"] == [20.0, 40.0, 40.0, 0.0] and gb3["projected"] == "AB", gb3
    assert gb3["need_A"] >= 999.0 and gb3["need_AB"] == 0.0 and gb3["need_B"] == 0.0, gb3
    # b4: bobot total 0 -> fallback default [10, 25, 30, 35]
    assert gb4["bobot"] == [10.0, 25.0, 30.0, 35.0], gb4
    print("PASS 14: Kalkulator minimal UAS bobot custom ([15,25,30,30], sum!=100, UAS=0 sentinel, fallback default) lulus")

    # 15. Hadir/Tidak Hadir --whatif (4-arg & 5-arg CLI + normalisasi 'i'/'s'->'a' + CLI Menu 4 tanpa Izin/Sakit/Alpha)
    legacy_course = {
        "id": "leg1", "kode": "LG01", "nama": "MATKUL LEGACY IS",
        "sks": 3, "min_pct": 75, "planned": 16,
        "meetings": ["h"] * 8 + ["i", "s", "a"] + [""] * 5,
    }
    wi_leg_kw = engine_bridge.whatif_attendance(legacy_course, add_h=1, add_a=2)
    wi_leg_fold = engine_bridge.whatif_attendance(legacy_course, add_h=1, add_i=1, add_a=1)
    assert wi_leg_kw["ok"] and wi_leg_kw["engine"] == "C++17", wi_leg_kw
    assert wi_leg_kw["hadir"] == 9 and wi_leg_kw["tidak_hadir"] == 5 and wi_leg_kw["alpa"] == 5, wi_leg_kw
    assert wi_leg_kw["held"] == 14 and wi_leg_kw["max_absent_left"] == wi_leg_kw["max_alpha_left"], wi_leg_kw
    assert "sakit" not in wi_leg_kw and "izin" not in wi_leg_kw, wi_leg_kw
    assert wi_leg_kw == wi_leg_fold, (wi_leg_kw, wi_leg_fold)
    # Uji langsung CLI --whatif 4 argumen vs 5 argumen
    p_wi4 = subprocess.run([engine_bridge.ENGINE_EXE, "--whatif", cli_tsv, "c3", "1", "2"], capture_output=True, text=True)
    p_wi5 = subprocess.run([engine_bridge.ENGINE_EXE, "--whatif", cli_tsv, "c3", "1", "1", "1"], capture_output=True, text=True)
    assert p_wi4.returncode == 0 and p_wi5.returncode == 0, (p_wi4.stderr, p_wi5.stderr)
    j_wi4, j_wi5 = json.loads(p_wi4.stdout), json.loads(p_wi5.stdout)
    assert j_wi4 == j_wi5 and j_wi4["hadir"] == 11 and j_wi4["tidak_hadir"] == 4, (j_wi4, j_wi5)
    # Uji CLI interaktif Menu 4 hanya meminta +H dan +TH (tanpa Izin/Sakit/Alpha)
    p_menu4 = subprocess.run(
        [engine_bridge.ENGINE_EXE, cli_tsv],
        input="4\n1\n1\n2\n0\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=10,
    )
    assert p_menu4.returncode == 0, p_menu4.stderr
    assert "Tambahan Hadir (+H" in p_menu4.stdout and "Tambahan Tidak Hadir (+TH" in p_menu4.stdout, p_menu4.stdout
    assert "Tambahan Izin" not in p_menu4.stdout and "Tambahan Alpa" not in p_menu4.stdout, p_menu4.stdout
    assert "Sakit=" not in p_menu4.stdout and "Izin=" not in p_menu4.stdout, p_menu4.stdout
    print("PASS 15: Hadir/Tidak Hadir (--whatif 4 & 5 arg, normalisasi i/s->a, CLI Menu 4 tanpa Izin/Sakit/Alpha) lulus")

    # 16. Kapasitas baru (MAX_MATKUL=40, MAX_TUGAS=512, MAX_MATERI=1024) & prioritas tugas aktif saat >128 & >512 tugas selesai
    many_tasks = [
        {"id": f"done_{i}", "judul": f"Tugas Selesai Lama {i}", "course": "PEMROGRAMAN DASAR",
         "deadline_ts": now - (i + 1) * 86400, "done": True}
        for i in range(550)
    ] + [
        {"id": "act_1", "judul": "Tugas Aktif Kritis #551", "course": "PEMROGRAMAN DASAR",
         "deadline_ts": now + 6 * 3600, "done": False},
        {"id": "act_2", "judul": "Tugas Aktif Mendesak #552", "course": "FISIKA",
         "deadline_ts": now + 24 * 3600, "done": False},
    ]
    st_cap = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {"id": f"mc_{i}", "kode": f"MK{i:02d}", "nama": f"MATA KULIAH KE-{i}", "sks": 2,
             "min_pct": 75, "planned": 16, "grade": "", "meetings": ["h"] * 8 + [""] * 8}
            for i in range(30)
        ],
        "tugas": many_tasks,
        "materi": [
            {"judul": f"Topik Graf Heap {i}", "course": f"MATA KULIAH KE-{i % 30}",
             "pertemuan": f"Pertemuan {(i % 16) + 1}", "url": f"https://spot.upi.edu/m/{i}", "deskripsi": "Materi uji kapasitas."}
            for i in range(600)
        ],
    }
    rcap = engine_bridge.run_engine(st_cap, "")
    assert rcap["ok"], rcap
    assert len(rcap["grade_breakdown"]) == 30 and len(rcap["doomsday"]["courses"]) == 30, len(rcap["grade_breakdown"])
    assert rcap["wrapped"]["total_materi"] == 600 and len(rcap["knowledge_graph"]["nodes"]) == 600, rcap["wrapped"]
    top_ids = [t["id"] for t in rcap["prioritized_tasks"][:2]]
    assert set(top_ids) == {"act_1", "act_2"}, top_ids
    assert rcap["hell_weeks"][0] == 2, rcap["hell_weeks"]
    print("PASS 16: Kapasitas baru (30 matkul, 600 materi di heap, >512 tugas dengan tugas aktif tetap di puncak) lulus")

    # 17. Guard NaN / Inf & tipe data rusak di engine_bridge.py dan engine.cpp
    st_dirty = {
        "profile": {"target_ipk": float("nan"), "history": [{"sks": "bad", "points": float("inf")}]},
        "courses": [
            {
                "id": "nan1", "kode": "NN01", "nama": "MATKUL DATA RUSAK",
                "sks": "bukan_angka", "min_pct": "xx", "planned": "yy", "grade": "",
                "meetings": ["h", "i", "s", "a", None, 123],
                "komponen": [float("nan"), float("inf"), float("-inf"), "rusak"],
                "bobot": [float("nan"), -10, "abc", float("inf")],
            }
        ],
        "tugas": [
            {"id": "td1", "judul": None, "course": None, "deadline_ts": float("nan"), "est_hours": "bad", "done": False},
        ],
        "materi": [],
    }
    rdirty = engine_bridge.run_engine(st_dirty, "")
    assert rdirty["ok"], rdirty
    gb_d = rdirty["grade_breakdown"][0]
    for k in ("need_A", "need_AB", "need_B", "need_BC", "need_C"):
        assert math.isfinite(gb_d[k]), gb_d
    assert all(math.isfinite(x) for x in gb_d["bobot"]), gb_d
    # Uji langsung raw TSV berisi literal nan/inf ke engine.exe --json
    fd_nan, raw_nan_tsv = tempfile.mkstemp(prefix="upihub_nan_", suffix=".tsv")
    os.close(fd_nan)
    try:
        with open(raw_nan_tsv, "w", encoding="utf-8", newline="\n") as f_nan:
            f_nan.write(
                "PROFILE\t0\tnan\tinf\n"
                "COURSE\tn1\tN1\tUJI RAW NAN\t3\t75\t16\t\thhaa\tnan\tinf\t-inf\tnan\tnan\tinf\t-5\t0\n"
                "TUGAS\tt1\tTugas NaN\tUJI RAW NAN\t3\tnan\t3\t0\t0\n"
            )
        p_nan = subprocess.run([engine_bridge.ENGINE_EXE, "--json", raw_nan_tsv], capture_output=True, text=True)
        assert p_nan.returncode == 0, p_nan.stderr
        parsed_nan = json.loads(p_nan.stdout)
        assert math.isfinite(parsed_nan["grade_breakdown"][0]["need_A"]), parsed_nan["grade_breakdown"]
    finally:
        try:
            os.remove(raw_nan_tsv)
        except OSError:
            pass
    print("PASS 17: Guard NaN/Inf & tipe rusak (bridge + raw TSV ke C++ finiteOr) bebas crash/korupsi JSON lulus")

    # 18. Matkul 20 pertemuan (MAX_PERTEMUAN=24) akurat dan identik antara C++ vs Python fallback
    c20 = {
        "id": "c20", "kode": "P20", "nama": "PRAKTIKUM 20 SESI",
        "sks": 3, "min_pct": 75, "planned": 20, "grade": "",
        "meetings": ["h"] * 16 + ["a"] * 4,
    }
    wi20_cpp = engine_bridge.whatif_attendance(c20, 0, 0)
    wi20_py = engine_bridge._whatif_python_fallback(c20, 0, 0)
    assert wi20_cpp["ok"] and wi20_cpp["engine"] == "C++17", wi20_cpp
    assert wi20_cpp["held"] == 20 and wi20_cpp["hadir"] == 16 and wi20_cpp["tidak_hadir"] == 4, wi20_cpp
    assert wi20_cpp["pct"] == 80.0 and wi20_cpp["safe"] is True, wi20_cpp
    for k in ("held", "hadir", "tidak_hadir", "alpa", "planned", "pct", "safe", "max_absent_left", "max_alpha_left"):
        assert wi20_cpp[k] == wi20_py[k], (k, wi20_cpp[k], wi20_py[k])
    r20 = engine_bridge.run_engine({"profile": {}, "courses": [c20], "tugas": [], "materi": []}, "")
    assert r20["ok"] and r20["wrapped"]["tot_held"] == 20 and r20["wrapped"]["attendance_pct"] == 80.0, r20["wrapped"]
    print("PASS 18: Matkul 20 pertemuan akurat (80.0%, tot_held=20, C++ == Python fallback) lulus")

    # 19. wrapped.tot_held == 0 ketika belum ada pertemuan terlaksana
    st_zero_held = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {"id": "zh1", "kode": "ZH01", "nama": "BELUM MULAI", "sks": 2, "min_pct": 75, "planned": 16, "meetings": [""] * 16},
        ],
        "tugas": [], "materi": [],
    }
    rzh = engine_bridge.run_engine(st_zero_held, "")
    assert rzh["ok"] and rzh["wrapped"]["tot_held"] == 0, rzh["wrapped"]
    print("PASS 19: wrapped.tot_held == 0 saat 0 pertemuan terlaksana lulus")

    # 20. Fallback Python otomatis saat engine.exe hilang, diblokir AV (PermissionError), timeout, atau error
    orig_exe = engine_bridge.ENGINE_EXE
    orig_run = subprocess.run
    try:
        engine_bridge.ENGINE_EXE = os.path.join(tempfile.gettempdir(), "tidak_ada_engine_999.exe")
        fb_missing = engine_bridge.whatif_attendance(c20, 1, 1)
        assert fb_missing["ok"] and fb_missing["engine"] == "python-fallback" and fb_missing["held"] == 22, fb_missing

        engine_bridge.ENGINE_EXE = orig_exe

        def _raise_perm(*_a, **_kw):
            raise PermissionError("Diblokir antivirus (WinError 225)")

        subprocess.run = _raise_perm
        fb_av = engine_bridge.whatif_attendance(c20, 1, 1)
        assert fb_av["ok"] and fb_av["engine"] == "python-fallback" and fb_av["held"] == 22, fb_av

        def _raise_timeout(*_a, **_kw):
            raise subprocess.TimeoutExpired(cmd="engine.exe", timeout=10)

        subprocess.run = _raise_timeout
        fb_to = engine_bridge.whatif_attendance(c20, 1, 1)
        assert fb_to["ok"] and fb_to["engine"] == "python-fallback" and fb_to["held"] == 22, fb_to

        class _BadProc:
            returncode = 1
            stdout = ""
            stderr = "crash"

        subprocess.run = lambda *_a, **_kw: _BadProc()
        fb_rc = engine_bridge.whatif_attendance(c20, 1, 1)
        assert fb_rc["ok"] and fb_rc["engine"] == "python-fallback" and fb_rc["held"] == 22, fb_rc
    finally:
        engine_bridge.ENGINE_EXE = orig_exe
        subprocess.run = orig_run
    print("PASS 20: Fallback Python otomatis (missing / PermissionError AV / Timeout / exit!=0) lulus")

    # 21. cancel_event di engine_bridge.run_engine (pre-set & mid-flight terminate < 1.5s)
    ev_pre = threading.Event()
    ev_pre.set()
    t_pre = time.perf_counter()
    r_pre = engine_bridge.run_engine(fx, "", cancel_event=ev_pre)
    assert not r_pre["ok"] and r_pre.get("cancelled") is True and (time.perf_counter() - t_pre) < 0.5, r_pre

    # Mid-flight cancel menggunakan proses sleeper sementara
    ev_mid = threading.Event()
    orig_popen = subprocess.Popen

    def _slow_popen(_cmd, **kwargs):
        return orig_popen([sys.executable, "-c", "import time; time.sleep(10)"], **kwargs)

    timer = threading.Timer(0.15, ev_mid.set)
    try:
        subprocess.Popen = _slow_popen
        timer.start()
        t_mid = time.perf_counter()
        r_mid = engine_bridge.run_engine(fx, "", cancel_event=ev_mid)
        dt_mid = time.perf_counter() - t_mid
        assert not r_mid["ok"] and r_mid.get("cancelled") is True and dt_mid < 2.0, (dt_mid, r_mid)
    finally:
        timer.cancel()
        subprocess.Popen = orig_popen
    print(f"PASS 21: cancel_event di run_engine membatalkan proses cepat ({dt_mid*1000:.0f} ms) tanpa menunggu 15s lulus")

    # 22. Dynamic ergonomic study scheduler: hanya matkul yang diinput di Jadwal Kuliah, hindari Jadwal Belajar, & dinamis
    dyn_st = {
        "profile": {"target_ipk": 3.5, "history": []},
        "courses": [
            {"id": "c1", "kode": "KU1", "nama": "PENDIDIKAN BAHASA INDONESIA", "sks": 2, "meetings": ["h"] * 6},
            {"id": "c2", "kode": "KU2", "nama": "PENDIDIKAN AGAMA ISLAM", "sks": 2, "meetings": ["h"] * 6},
            {"id": "c3", "kode": "TR1", "nama": "FISIKA", "sks": 3, "meetings": ["h"] * 6},
            {"id": "c4", "kode": "TR2", "nama": "PEMROGRAMAN DASAR", "sks": 4, "meetings": ["h"] * 6},
        ],
        "tugas": [],
        "materi": [],
        "schedule": [
            {"day": "Senin", "start": "08:00", "end": "10:00", "course": "PENDIDIKAN BAHASA INDONESIA"},
            {"day": "Kamis", "start": "08:00", "end": "10:00", "course": "PENDIDIKAN BAHASA INDONESIA"},
            {"day": "Minggu", "start": "08:00", "end": "10:00", "course": "PENDIDIKAN AGAMA ISLAM"},
        ],
        "study_schedule": [
            {"day": "Senin", "start": "19:00", "end": "20:30", "course": "KETERAMPILAN BERBAHASA INGGRIS"},
        ],
    }
    rd1 = engine_bridge.run_engine(dyn_st, "")
    assert rd1["ok"], rd1
    rec_names_1 = {s["course"] for s in rd1["study_schedule"]}
    assert rec_names_1 == {"PENDIDIKAN BAHASA INDONESIA", "PENDIDIKAN AGAMA ISLAM"}, rd1["study_schedule"]
    assert all(not (s["day"] == "Senin" and s["slot"] == "19:00") for s in rd1["study_schedule"]), rd1["study_schedule"]
    assert all(s.get("reason") for s in rd1["study_schedule"]), rd1["study_schedule"]

    # Tambah FISIKA di Jadwal Kuliah & pakai BINDO di Jadwal Belajar -> dinamis menyesuaikan!
    dyn_st["schedule"].append({"day": "Selasa", "start": "13:00", "end": "15:00", "course": "FISIKA"})
    dyn_st["study_schedule"].append({"day": "Rabu", "start": "19:00", "end": "20:30", "course": "PENDIDIKAN BAHASA INDONESIA"})
    rd2 = engine_bridge.run_engine(dyn_st, "")
    assert rd2["ok"], rd2
    rec_names_2 = {s["course"] for s in rd2["study_schedule"]}
    assert rec_names_2 == {"FISIKA", "PENDIDIKAN AGAMA ISLAM"}, rd2["study_schedule"]
    assert all(not (s["day"] == "Rabu" and s["slot"] == "19:00") for s in rd2["study_schedule"]), rd2["study_schedule"]
    print("PASS 22: Rekomendasi Jadwal Belajar dinamis (khusus matkul Jadwal Kuliah, anti-bentrok Jadwal Belajar, sebar hari) lulus")

    print("\nSEMUA 22 AUDIT FUNGSIONAL & REGRESI LULUS!")


if __name__ == "__main__":
    main()
