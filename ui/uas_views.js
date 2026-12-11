/* Dedicated C++ Engine Feature Views + Command Palette */
let labData = null;
let labQuery = '';
const uiState = {
  gbCourseId: '',
  gbAbsen: 90,
  gbTugas: 80,
  gbUts: 75,
  wiCourseId: '',
  wiH: 0,
  wiI: 1,
  wiA: 1,
  wiRes: null,
  kgFilter: 'ALL',
  kgSelected: null,
  cmdIdx: 0,
};

async function fetchLab(qStr = '') {
  labQuery = qStr;
  labData = await api('/api/engine/analyze?q=' + encodeURIComponent(qStr));
  if (ENGINE_TABS.includes(tab)) {
    $('#content').innerHTML = renderEngineTab(tab);
    bindEngineTab(tab);
  }
}

function ensureCourseDefaults() {
  const cs = S.ipkCourses || [];
  if (cs.length) {
    if (!uiState.gbCourseId || !cs.some(c => c.id === uiState.gbCourseId)) uiState.gbCourseId = cs[0].id;
    if (!uiState.wiCourseId || !cs.some(c => c.id === uiState.wiCourseId)) uiState.wiCourseId = cs[0].id;
  }
}

function renderEngineTab(t) {
  if (!labData) {
    setTimeout(() => fetchLab(labQuery), 15);
    return `<div class="eng-card"><b>Memuat data analitik...</b><div style="font-size:12.5px;color:var(--text-soft);margin-top:4px">Menyiapkan ringkasan dan analisis akademik Anda.</div></div>`;
  }
  if (!labData.ok) {
    return `<div class="eng-card" style="border-color:var(--danger-border);color:var(--danger)"><b>Analitik tidak tersedia:</b> ${esc(labData.error || 'unknown')}</div>`;
  }
  ensureCourseDefaults();
  switch (t) {
    case 'radar':     return renderRadar();
    case 'graph':     return renderGraph();
    case 'optimizer': return renderOptimizer();
    case 'whatif':    return renderWhatIf();
    case 'explorer':  return renderExplorer();
    default:          return '';
  }
}

function renderClassScheduleCard() {
  const schedList = S.schedule || [];
  const courses = S.ipkCourses || [];
  const days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu'];
  const byDay = {};
  for (const d of days) byDay[d] = [];
  for (const item of schedList) {
    const d = days.includes(item.day) ? item.day : 'Senin';
    byDay[d].push(item);
  }
  for (const d of days) byDay[d].sort((a, b) => (a.start || '').localeCompare(b.start || ''));

  const listHtml = schedList.length
    ? days.filter(d => byDay[d].length).map(d => `
        <div class="sched-day-hdr">${d}</div>
        ${byDay[d].map(item => `
          <div class="sched-item">
            <span class="sched-time">${esc(item.start)}–${esc(item.end)}</span>
            <div style="flex:1;min-width:0">
              <div style="font-weight:600;color:var(--text)">${esc(item.course)}</div>
              ${item.dosen ? `<div style="font-size:11px;color:var(--text-soft)">${esc(item.dosen)}</div>` : ''}
              <div style="font-size:11px;color:var(--muted)">Ruang: ${esc(item.room || '-')}${item.source === 'siak' ? ' · <span style="color:var(--hero-blue);font-weight:700">SIAK</span>' : ''}</div>
            </div>
            <button type="button" class="sched-del" data-del-sch="${esc(item.id)}" title="Hapus jadwal">×</button>
          </div>`).join('')}
      `).join('')
    : '<div style="font-size:12.5px;color:var(--text-soft);padding:10px 0">Belum ada jadwal kuliah. Klik <b>Tarik dari SIAK</b> (pastikan tab SIAK sudah login &amp; membuka jadwal) atau tambah manual di atas.</div>';

  const stNote = S.last_siak_status;
  const noteColor = stNote ? (stNote.count > 0 ? 'var(--success)' : 'var(--warning)') : 'var(--muted)';
  const noteMsg = stNote ? stNote.msg : 'Pastikan tab SIAK sudah terbuka & login pada halaman jadwal kuliah.';

  return `
    <div class="eng-card">
      <h3>
        <span>Jadwal Kuliah</span>
        <button id="siak-sync-btn" class="eng-btn ghost" type="button" style="padding:5px 10px;font-size:11.5px">Tarik dari SIAK</button>
      </h3>
      <div id="siak-sync-note" style="font-size:11.5px;color:${noteColor};margin:-6px 0 10px">${esc(noteMsg)}</div>
      <div class="eng-form-row" style="grid-template-columns:1.4fr .9fr .7fr .7fr .8fr auto;gap:6px;margin-bottom:10px">
        <input id="sch-course" class="eng-input" list="sch-course-list" placeholder="Nama matkul..." style="padding:6px 8px;font-size:12px">
        <datalist id="sch-course-list">${courses.map(c => `<option value="${esc(c.nama)}">`).join('')}</datalist>
        <select id="sch-day" class="eng-select" style="padding:6px 6px;font-size:12px">
          ${days.map(d => `<option value="${d}">${d}</option>`).join('')}
        </select>
        <input id="sch-start" class="eng-input" type="time" value="08:00" style="padding:6px 6px;font-size:12px">
        <input id="sch-end" class="eng-input" type="time" value="10:00" style="padding:6px 6px;font-size:12px">
        <input id="sch-room" class="eng-input" placeholder="Ruang" style="padding:6px 8px;font-size:12px">
        <button id="sch-add-btn" class="eng-btn" type="button" style="padding:6px 11px;font-size:12px">Tambah</button>
      </div>
      <div style="max-height:240px;overflow-y:auto">${listHtml}</div>
    </div>`;
}

function renderRadar() {
  const w = labData.wrapped || {};
  const dm = labData.doomsday || { overall_pass_pct: 100, courses: [] };
  const tasks = (labData.prioritized_tasks || []).slice(0, 8);
  const sched = labData.study_schedule || [];
  const hasClass = (S.schedule || []).length > 0;

  return `
    <div class="eng-head">
      <div><h2>Radar Akademik</h2><p>Ringkasan semester, estimasi peluang lulus kehadiran, prioritas tugas, jadwal kuliah, dan rekomendasi belajar anti-bentrok.</p></div>
      <div class="eng-actions"><button class="eng-btn ghost" type="button" onclick="fetchLab(labQuery)">Perbarui Analisis</button></div>
    </div>

    <div class="wrapped-banner">
      <h3><span>Ringkasan Semester</span></h3>
      <div class="wrapped-stats">
        <div class="wrapped-stat"><div class="wlbl">Mata Kuliah</div><div class="wval">${w.total_courses || 0}</div></div>
        <div class="wrapped-stat"><div class="wlbl">Total SKS</div><div class="wval">${w.total_sks || 0}</div></div>
        <div class="wrapped-stat"><div class="wlbl">Arsip Materi</div><div class="wval">${w.total_materi || 0}</div></div>
        <div class="wrapped-stat"><div class="wlbl">Kehadiran</div><div class="wval">${w.attendance_pct ?? 100}%</div></div>
        <div class="wrapped-stat"><div class="wlbl">Total Alpa</div><div class="wval">${w.total_alpa || 0}x</div></div>
      </div>
    </div>

    <div class="eng-grid-2" style="margin-bottom:16px">
      <div class="eng-card">
        <h3>Estimasi Peluang Lulus</h3>
        <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;padding:10px 12px;background:var(--surface-alt);border-radius:8px;border:1px solid var(--border)">
          <span style="font-size:13px;font-weight:600;color:var(--text)">Peluang Lulus Semua Matkul</span>
          <b style="font-size:20px;color:${dm.overall_pass_pct >= 85 ? 'var(--success)' : dm.overall_pass_pct >= 70 ? 'var(--warning)' : 'var(--danger)'}">${dm.overall_pass_pct}%</b>
        </div>
        ${(dm.courses || []).map(c => {
          const col = c.pass_pct >= 85 ? 'var(--success)' : c.pass_pct >= 70 ? 'var(--warning)' : 'var(--danger)';
          return `<div style="margin-bottom:10px">
            <div style="display:flex;justify-content:space-between;font-size:12.5px">
              <b>${esc(c.nama)}</b>
              <span style="color:${col};font-weight:700">${c.pass_pct}% aman</span>
            </div>
            <div class="eng-bar-track"><div class="eng-bar-fill" style="width:${c.pass_pct}%;background:${col}"></div></div>
          </div>`;
        }).join('') || '<div style="font-size:13px;color:var(--text-soft)">Belum ada data mata kuliah.</div>'}
      </div>

      <div class="eng-card">
        <h3>Prioritas Tugas</h3>
        ${tasks.length ? tasks.map((t, idx) => `<div class="eng-row">
          <div>
            <b>#${idx + 1}</b> ${t.done ? '<span class="eng-tag ok">Selesai</span> ' : ''}${esc(t.judul)}
            <div style="font-size:11.5px;color:var(--text-soft)">${esc(t.course)}</div>
          </div>
          <span class="eng-tag ${t.done ? 'ok' : t.score >= 40 ? 'bad' : 'warn'}">Skor ${t.score}</span>
        </div>`).join('') : '<div style="font-size:13px;color:var(--text-soft)">Tidak ada tugas aktif saat ini.</div>'}
      </div>
    </div>

    <div class="eng-grid-2">
      ${renderClassScheduleCard()}
      <div class="eng-card">
        <h3>Rekomendasi Jadwal Belajar</h3>
        <div style="font-size:11.5px;color:var(--muted);margin:-6px 0 10px">
          ${hasClass ? 'Otomatis menghindari jam kuliah Anda (anti-bentrok).' : 'Tambahkan jadwal kuliah di sebelah kiri agar slot belajar menghindari jam kelas.'}
        </div>
        ${sched.length ? sched.map(s => `<div class="eng-row">
          <span><b>${esc(s.day)}</b> · ${esc(s.slot)}</span>
          <span class="eng-tag">${esc(s.course)}</span>
        </div>`).join('') : '<div style="font-size:13px;color:var(--text-soft)">Tambahkan mata kuliah untuk melihat rekomendasi slot belajar.</div>'}
      </div>
    </div>`;
}

function renderGraph() {
  const kg = labData.knowledge_graph || { nodes: [], edges: [], components: 0 };
  const uniqueCourses = [...new Set((kg.nodes || []).map(n => n.course))];
  const palette = ['#38BDF8', '#34D399', '#FBBF24', '#F472B6', '#A78BFA', '#FB7185', '#2DD4BF'];
  return `
    <div class="eng-head">
      <div><h2>Knowledge Graph Materi SPOT</h2><p>Peta keterkaitan ${kg.nodes.length} materi lintas mata kuliah (${kg.edges.length} koneksi, ${kg.components} klaster).</p></div>
      <div class="eng-actions"><button class="eng-btn ghost" type="button" onclick="fetchLab(labQuery)">Susun Ulang</button></div>
    </div>
    <div class="chip-bar">
      <button type="button" class="chip-btn ${uiState.kgFilter==='ALL'?'active':''}" onclick="setKgFilter('ALL')">Semua Matkul (${kg.nodes.length})</button>
      ${uniqueCourses.map((c, idx) => `<button type="button" class="chip-btn ${uiState.kgFilter===c?'active':''}" onclick="setKgFilter('${esc(c)}')">
        <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:${palette[idx%palette.length]};margin-right:5px"></span>${esc(c)}
      </button>`).join('')}
    </div>
    <div class="kg-wrap">
      <div class="eng-card" style="padding:12px">
        <canvas id="kg-canvas" width="760" height="420"></canvas>
      </div>
      <div class="eng-card" id="kg-inspector">
        <h3>Inspektor Materi</h3>
        <div id="kg-info" style="font-size:13px;color:var(--text-soft);line-height:1.5">
          Arahkan kursor atau klik salah satu titik di graf untuk melihat detail materi, daftar materi yang terhubung, dan tautan SPOT-nya.
        </div>
      </div>
    </div>`;
}

function setKgFilter(c) {
  uiState.kgFilter = c;
  $('#content').innerHTML = renderGraph();
  bindGraph();
}

function renderOptimizer() {
  const courses = S.ipkCourses || [];
  const combos = labData.gpa_combos || [];
  const gbList = labData.grade_breakdown || [];
  const targetIpk = (S.profile && S.profile.target_ipk) ? S.profile.target_ipk : 3.50;
  return `
    <div class="eng-head">
      <div><h2>GPA Target Optimizer &amp; Kalkulator UAS</h2><p>Simulasi kombinasi nilai paling realistis untuk mencapai target IPK serta kalkulasi skor minimal UAS per komponen.</p></div>
    </div>
    <div class="eng-card" style="margin-bottom:16px">
      <h3>Target IPK &amp; Kombinasi Nilai</h3>
      <div style="display:flex;flex-wrap:wrap;align-items:flex-end;gap:10px;margin-bottom:14px">
        <div class="eng-field" style="width:150px">
          <label for="opt-target">Target IPK</label>
          <input id="opt-target" class="eng-input" type="number" step="0.05" min="1" max="4" value="${targetIpk}">
        </div>
        <button id="opt-run-btn" class="eng-btn" type="button">Cari Kombinasi Nilai</button>
      </div>
      ${combos.length ? `
        <div style="overflow-x:auto">
          <table class="eng-table">
            <thead><tr><th>Skenario</th><th>Proyeksi IPK</th>${courses.map(c => `<th>${esc(c.nama)} <small>(${c.sks} SKS)</small></th>`).join('')}</tr></thead>
            <tbody>
              ${combos.map((g, idx) => `<tr>
                <td><b>#${idx+1}</b></td>
                <td><b style="color:#16A34A">${g.ipk}</b></td>
                ${g.grades.map(gr => `<td><span class="grade-pill">${esc(gr)}</span></td>`).join('')}
              </tr>`).join('')}
            </tbody>
          </table>
        </div>` : '<div style="font-size:13px;color:var(--text-soft)">Tidak ada kombinasi yang memenuhi target tersebut atau semua nilai sudah terisi.</div>'}
    </div>

    <div class="eng-card">
      <h3>Kalkulator Minimal Nilai UAS</h3>
      <div class="eng-form-row">
        <div class="eng-field" style="grid-column:span 2"><label for="gb-cid">Mata Kuliah</label>
          <select id="gb-cid" class="eng-select">${courses.map(c => `<option value="${esc(c.id)}" ${c.id===uiState.gbCourseId?'selected':''}>${esc(c.nama)}</option>`).join('')}</select>
        </div>
        <div class="eng-field"><label for="gb-absen">Absen (10%)</label><input id="gb-absen" class="eng-input" type="number" min="0" max="100" value="${uiState.gbAbsen}"></div>
        <div class="eng-field"><label for="gb-tugas">Tugas (25%)</label><input id="gb-tugas" class="eng-input" type="number" min="0" max="100" value="${uiState.gbTugas}"></div>
        <div class="eng-field"><label for="gb-uts">UTS (30%)</label><input id="gb-uts" class="eng-input" type="number" min="0" max="100" value="${uiState.gbUts}"></div>
        <button id="gb-btn" class="eng-btn" type="button">Hitung</button>
      </div>
      <table class="eng-table">
        <thead><tr><th>Mata Kuliah</th><th>Min UAS → A (85)</th><th>Min UAS → AB (75)</th><th>Min UAS → B (65)</th></tr></thead>
        <tbody>
          ${gbList.map(g => `<tr>
            <td><b>${esc(g.nama)}</b></td>
            <td><span class="eng-tag ${g.need_A>100?'bad':g.need_A>85?'warn':'ok'}">${g.need_A>100?'Mustahil ('+g.need_A+')':Math.max(0,g.need_A)}</span></td>
            <td><span class="eng-tag ${g.need_AB>100?'bad':g.need_AB>80?'warn':'ok'}">${g.need_AB>100?'Mustahil ('+g.need_AB+')':Math.max(0,g.need_AB)}</span></td>
            <td><span class="eng-tag ${g.need_B>100?'bad':'ok'}">${g.need_B>100?'Mustahil ('+g.need_B+')':Math.max(0,g.need_B)}</span></td>
          </tr>`).join('')}
        </tbody>
      </table>
    </div>`;
}

function renderWhatIf() {
  const courses = S.ipkCourses || [];
  const res = uiState.wiRes;
  return `
    <div class="eng-head">
      <div><h2>Simulasi "Aman Bolos / Izin"</h2><p>Uji skenario kehadiran pertemuan berikutnya tanpa mengubah data absensi asli Anda.</p></div>
    </div>
    <div class="eng-grid-2">
      <div class="eng-card">
        <h3>Skenario Pertemuan Berikutnya</h3>
        <div class="eng-field" style="margin-bottom:12px">
          <label for="wi-cid">Pilih Mata Kuliah</label>
          <select id="wi-cid" class="eng-select">${courses.map(c => `<option value="${esc(c.id)}" ${c.id===uiState.wiCourseId?'selected':''}>${esc(c.nama)} (min ${c.min_pct||75}%)</option>`).join('')}</select>
        </div>
        <div style="display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-bottom:14px">
          <div class="eng-field"><label for="wi-h">+ Hadir</label><input id="wi-h" class="eng-input" type="number" min="0" max="16" value="${uiState.wiH}"></div>
          <div class="eng-field"><label for="wi-i">+ Izin</label><input id="wi-i" class="eng-input" type="number" min="0" max="16" value="${uiState.wiI}"></div>
          <div class="eng-field"><label for="wi-a">+ Alpa</label><input id="wi-a" class="eng-input" type="number" min="0" max="16" value="${uiState.wiA}"></div>
        </div>
        <button id="wi-btn" class="eng-btn" type="button" style="width:100%">Jalankan Simulasi What-If</button>
      </div>
      <div class="eng-card">
        <h3>Hasil Simulasi</h3>
        ${res && res.ok ? `
          <div style="font-size:15px;font-weight:700;color:#0F172A;margin-bottom:6px">${esc(res.nama)}</div>
          <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px">
            <span style="font-size:34px;font-weight:800;color:${res.safe?'#16A34A':'#DC2626'}">${res.pct}%</span>
            <span class="eng-tag ${res.safe?'ok':'bad'}">${res.safe?'AMAN (≥ '+res.min_pct+'%)':'BAHAYA (< '+res.min_pct+'%)'}</span>
          </div>
          <div class="eng-bar-track" style="height:10px;margin-bottom:12px"><div class="eng-bar-fill" style="width:${res.pct}%;background:${res.safe?'#16A34A':'#DC2626'}"></div></div>
          <div class="eng-row"><span>Total Hadir / Terlaksana</span><b>${res.hadir} / ${res.held} pertemuan</b></div>
          <div class="eng-row"><span>Sisa Jatah Alpa Setelah Skenario</span><b>${res.max_alpha_left}x lagi</b></div>
        ` : '<div style="font-size:13px;color:var(--text-soft);padding:16px 0">Pilih mata kuliah di sebelah kiri lalu tekan <b>Jalankan Simulasi What-If</b> untuk melihat dampaknya.</div>'}
      </div>
    </div>`;
}

function buildHighlightSnippet(item, query) {
  const desk = (item.deskripsi || '').trim();
  const base = (desk && desk.toLowerCase() !== (item.judul || '').trim().toLowerCase())
    ? desk
    : `${item.judul || ''} — ${item.course || ''} (${item.pertemuan || ''})`;
  const terms = [...new Set([(item.matched || '').trim(), (query || '').trim()].filter(Boolean))];
  const low = base.toLowerCase();
  let hitIdx = -1;
  let hitLen = 0;
  for (const t of terms) {
    const pos = low.indexOf(t.toLowerCase());
    if (pos !== -1) { hitIdx = pos; hitLen = t.length; break; }
  }
  let win = base;
  if (hitIdx !== -1 && base.length > 140) {
    const start = Math.max(0, hitIdx - 45);
    const end = Math.min(base.length, hitIdx + hitLen + 85);
    win = (start > 0 ? '...' : '') + base.slice(start, end) + (end < base.length ? '...' : '');
  } else if (base.length > 150) {
    win = base.slice(0, 150) + '...';
  }
  let html = esc(win);
  for (const t of terms) {
    const safeT = t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    if (!safeT) continue;
    html = html.replace(new RegExp(`(${safeT})`, 'gi'), '<mark class="hl-match">$1</mark>');
  }
  return html;
}

function renderExplorer() {
  const hits = labData.materi_search || [];
  const quick = ['algoritma', 'rekursif', 'pointer', 'array', 'flowchart', 'UAS'];
  return `
    <div class="eng-head">
      <div><h2>Pencarian Materi Kuliah</h2><p>Cari topik, bab, atau kata kunci lintas mata kuliah lengkap dengan cuplikan konteksnya.</p></div>
    </div>
    <div class="eng-card">
      <div style="display:flex;gap:8px;margin-bottom:10px">
        <input id="exp-q" class="eng-input" style="flex:1" placeholder="Cari topik, bab, atau kata kunci materi..." value="${esc(labQuery)}">
        <button id="exp-btn" class="eng-btn" type="button">Cari</button>
      </div>
      <div class="chip-bar">
        ${quick.map(w => `<button type="button" class="chip-btn ${labQuery===w?'active':''}" onclick="fetchLab('${w}')">${w}</button>`).join('')}
      </div>
      ${hits.length ? hits.map(m => `<div class="eng-row" style="align-items:flex-start">
        <div style="flex:1;min-width:0">
          <a href="#" onclick="openInSpot('${esc(m.url)}');return false" style="color:var(--hero-blue);font-weight:600;text-decoration:none">${esc(m.judul)}</a>
          <div style="font-size:11.5px;color:var(--text-soft);margin-top:2px">${esc(m.course)} · ${esc(m.pertemuan)}</div>
          <div class="search-snippet">${buildHighlightSnippet(m, labQuery)}</div>
        </div>
        ${m.dist > 0 ? '<span class="eng-tag warn">Mendekati</span>' : ''}
      </div>`).join('') : `<div style="font-size:13px;color:var(--text-soft);padding:12px 0">${labQuery ? 'Tidak ditemukan materi untuk "'+esc(labQuery)+'".' : 'Klik salah satu kata kunci di atas atau ketik topik yang dicari.'}</div>`}
    </div>`;
}

function bindEngineTab(t) {
  if (t === 'radar') {
    const addBtn = $('#sch-add-btn');
    if (addBtn) addBtn.onclick = async () => {
      const course = ($('#sch-course').value || '').trim();
      const day = $('#sch-day').value;
      const start = $('#sch-start').value;
      const end = $('#sch-end').value;
      const room = ($('#sch-room').value || '').trim();
      if (!course) { alert('Isi nama mata kuliah terlebih dahulu.'); return; }
      await api('/api/schedule/add', {
        method: 'POST',
        body: JSON.stringify({ course, day, start, end, room })
      });
      await loadFull();
      await fetchLab(labQuery);
    };
    const siakBtn = $('#siak-sync-btn');
    if (siakBtn) siakBtn.onclick = async () => {
      siakBtn.disabled = true;
      siakBtn.textContent = 'Menarik...';
      await api('/api/schedule/import-siak', { method: 'POST', body: '{}' });
      const note = $('#siak-sync-note');
      if (note) note.textContent = 'Permintaan tarik jadwal SIAK dikirim. Tunggu notifikasi selesai...';
      setTimeout(() => { if (siakBtn) { siakBtn.disabled = false; siakBtn.textContent = 'Tarik dari SIAK'; } }, 3000);
    };
    $$('[data-del-sch]').forEach(b => b.onclick = async () => {
      await api('/api/schedule/remove', { method: 'POST', body: JSON.stringify({ id: b.dataset.delSch }) });
      await loadFull();
      await fetchLab(labQuery);
    });
  }
  if (t === 'graph') bindGraph();
  if (t === 'optimizer') {
    const optBtn = $('#opt-run-btn');
    if (optBtn) optBtn.onclick = async () => {
      const target = +($('#opt-target').value) || 3.5;
      S.profile = S.profile || {};
      S.profile.target_ipk = target;
      await api('/api/profile', { method: 'POST', body: JSON.stringify({ target_ipk: target, history: S.profile.history || [] }) });
      await fetchLab(labQuery);
    };
    const gbBtn = $('#gb-btn');
    if (gbBtn) gbBtn.onclick = async () => {
      uiState.gbCourseId = $('#gb-cid').value;
      uiState.gbAbsen = +$('#gb-absen').value;
      uiState.gbTugas = +$('#gb-tugas').value;
      uiState.gbUts = +$('#gb-uts').value;
      labData = await api('/api/engine/grade-breakdown', {
        method: 'POST',
        body: JSON.stringify({ course_id: uiState.gbCourseId, absen: uiState.gbAbsen, tugas: uiState.gbTugas, uts: uiState.gbUts, uas: 0 })
      });
      $('#content').innerHTML = renderOptimizer();
      bindEngineTab('optimizer');
    };
  }
  if (t === 'whatif') {
    const wiBtn = $('#wi-btn');
    if (wiBtn) wiBtn.onclick = async () => {
      uiState.wiCourseId = $('#wi-cid').value;
      uiState.wiH = +$('#wi-h').value;
      uiState.wiI = +$('#wi-i').value;
      uiState.wiA = +$('#wi-a').value;
      uiState.wiRes = await api('/api/engine/whatif', {
        method: 'POST',
        body: JSON.stringify({ course_id: uiState.wiCourseId, add_h: uiState.wiH, add_i: uiState.wiI, add_a: uiState.wiA })
      });
      $('#content').innerHTML = renderWhatIf();
      bindEngineTab('whatif');
    };
  }
  if (t === 'explorer') {
    const btn = $('#exp-btn'), inp = $('#exp-q');
    if (btn && inp) {
      btn.onclick = () => fetchLab(inp.value);
      inp.onkeydown = (e) => { if (e.key === 'Enter') fetchLab(inp.value); };
    }
  }
}

function bindGraph() {
  const cv = $('#kg-canvas');
  if (!cv || !labData || !labData.knowledge_graph) return;
  const ctx = cv.getContext('2d');
  const kg = labData.knowledge_graph;
  const uniqueCourses = [...new Set((kg.nodes || []).map(n => n.course))];
  const palette = ['#38BDF8', '#34D399', '#FBBF24', '#F472B6', '#A78BFA', '#FB7185', '#2DD4BF'];
  const sx = cv.width / 480, sy = cv.height / 360;
  let hoverNode = null;

  function draw() {
    ctx.clearRect(0, 0, cv.width, cv.height);
    const vis = new Set((kg.nodes || []).filter(n => uiState.kgFilter === 'ALL' || n.course === uiState.kgFilter).map(n => n.id));
    const focusNode = hoverNode || uiState.kgSelected;
    const focusNeighbors = new Set();
    if (focusNode) {
      focusNeighbors.add(focusNode.id);
      (kg.edges || []).forEach(e => {
        if (e.a === focusNode.id) focusNeighbors.add(e.b);
        if (e.b === focusNode.id) focusNeighbors.add(e.a);
      });
    }
    (kg.edges || []).forEach(e => {
      if (!vis.has(e.a) || !vis.has(e.b)) return;
      const a = kg.nodes[e.a], b = kg.nodes[e.b];
      if (!a || !b) return;
      const hi = focusNode && (e.a === focusNode.id || e.b === focusNode.id);
      ctx.strokeStyle = hi ? '#F97316' : (focusNode ? 'rgba(148,163,184,0.05)' : 'rgba(148,163,184,0.11)');
      ctx.lineWidth = hi ? 1.8 : 0.8;
      ctx.beginPath(); ctx.moveTo(a.x * sx, a.y * sy); ctx.lineTo(b.x * sx, b.y * sy); ctx.stroke();
    });
    (kg.nodes || []).forEach(n => {
      if (!vis.has(n.id)) return;
      const cIdx = Math.max(0, uniqueCourses.indexOf(n.course));
      const isSel = uiState.kgSelected && uiState.kgSelected.id === n.id;
      const isHov = hoverNode && hoverNode.id === n.id;
      const dimmed = focusNode && !focusNeighbors.has(n.id);
      ctx.globalAlpha = dimmed ? 0.22 : 1.0;
      ctx.fillStyle = palette[cIdx % palette.length];
      ctx.beginPath();
      ctx.arc(n.x * sx, n.y * sy, isSel ? 8 : isHov ? 7 : 5, 0, Math.PI * 2);
      ctx.fill();
      if (isSel || isHov) {
        ctx.strokeStyle = '#FFFFFF'; ctx.lineWidth = 2; ctx.stroke();
        ctx.font = '600 12px Segoe UI, sans-serif';
        ctx.fillStyle = '#F8FAFC';
        ctx.fillText(n.label.slice(0, 34), Math.min(cv.width - 210, n.x * sx + 10), Math.max(18, n.y * sy - 8));
      }
      ctx.globalAlpha = 1.0;
    });
  }
  draw();

  function pick(ev) {
    const r = cv.getBoundingClientRect();
    const x = (ev.clientX - r.left) * (cv.width / r.width);
    const y = (ev.clientY - r.top) * (cv.height / r.height);
    return (kg.nodes || []).find(n => (uiState.kgFilter === 'ALL' || n.course === uiState.kgFilter) && Math.hypot(n.x * sx - x, n.y * sy - y) < 11) || null;
  }
  cv.onmousemove = (ev) => {
    const h = pick(ev);
    if (h !== hoverNode) { hoverNode = h; draw(); }
  };
  cv.onclick = (ev) => {
    const hit = pick(ev);
    if (!hit) return;
    uiState.kgSelected = hit;
    draw();
    const neighbors = (kg.edges || []).filter(e => e.a === hit.id || e.b === hit.id).map(e => kg.nodes[e.a === hit.id ? e.b : e.a]).filter(Boolean);
    $('#kg-info').innerHTML = `
      <div class="eng-tag" style="margin-bottom:8px">${esc(hit.course)}</div>
      <div style="font-weight:700;color:#0F172A;margin-bottom:8px">${esc(hit.label)}</div>
      <button class="eng-btn" type="button" style="width:100%;margin-bottom:12px" onclick="openInSpot('${esc(hit.url)}')">Buka Materi di SPOT</button>
      <div style="font-size:12px;font-weight:700;color:var(--text-soft);margin-bottom:6px">Terhubung (${neighbors.length} materi):</div>
      <div style="max-height:180px;overflow-y:auto">
        ${neighbors.slice(0, 8).map(nb => `<div class="eng-row" style="padding:5px 4px;font-size:12px"><span>${esc(nb.label)}</span></div>`).join('') || '<div>Tidak ada koneksi langsung.</div>'}
      </div>`;
  };
}

const CMD_ITEMS = [
  { key: '> radar',     desc: 'Buka Radar Akademik & Peluang Lulus',    act: () => switchTab('radar') },
  { key: '> graph',     desc: 'Buka Knowledge Graph Materi SPOT',       act: () => switchTab('graph') },
  { key: '> optimizer', desc: 'Buka GPA Optimizer & Kalkulator UAS',    act: () => switchTab('optimizer') },
  { key: '> whatif',    desc: 'Buka Simulasi Aman Bolos (What-If)',     act: () => switchTab('whatif') },
  { key: '> explorer',  desc: 'Buka Pencarian Materi Kuliah',           act: () => switchTab('explorer') },
  { key: '> tugas',     desc: 'Buka Daftar Tugas SPOT',                 act: () => switchTab('tugas') },
  { key: '> absensi',   desc: 'Buka Absensi Per Matkul',                act: () => switchTab('absensi') },
  { key: '> ipk',       desc: 'Buka Projector IPK',                     act: () => switchTab('ipk') },
  { key: '> pdf',       desc: 'Buka Konverter PDF',                     act: () => switchTab('pdf') },
];

async function switchTab(t) {
  tab = t;
  $$('.tab-btn[data-tab]').forEach(b => b.classList.toggle('active', b.dataset.tab === t));
  if (t === 'ipk') await refreshIPK();
  if (ENGINE_TABS.includes(t) && !labData) await fetchLab(labQuery);
  render();
}

let cmdCurrentItems = [];
window.openCommandPalette = function() {
  const el = $('#cmd-palette');
  el.classList.add('open');
  const inp = $('#cmd-input');
  inp.value = '';
  uiState.cmdIdx = 0;
  renderCmdList('');
  inp.focus();
};
function closeCommandPalette() { $('#cmd-palette').classList.remove('open'); }
function renderCmdList(v) {
  const qv = v.trim().toLowerCase();
  let items = CMD_ITEMS.filter(x => x.key.includes(qv) || x.desc.toLowerCase().includes(qv));
  if (qv.startsWith('cari ') || qv.startsWith('> cari ')) {
    const term = qv.replace(/^>?\s*cari\s+/, '');
    items = [{ key: `> cari ${term}`, desc: `Cari materi "${term}"`, act: () => { switchTab('explorer'); fetchLab(term); } }, ...items];
  }
  cmdCurrentItems = items;
  uiState.cmdIdx = Math.max(0, Math.min(uiState.cmdIdx, Math.max(0, items.length - 1)));
  $('#cmd-list').innerHTML = items.map((x, i) => `<div class="cmd-item ${i===uiState.cmdIdx?'sel':''}" data-cidx="${i}" tabindex="0"><b>${esc(x.key)}</b><span style="color:#475569">${esc(x.desc)}</span></div>`).join('');
  $$('.cmd-item').forEach(el => {
    el.onclick = () => { closeCommandPalette(); cmdCurrentItems[+el.dataset.cidx].act(); };
  });
}
$('#cmd-input').addEventListener('input', (e) => { uiState.cmdIdx = 0; renderCmdList(e.target.value); });
$('#cmd-input').addEventListener('keydown', (e) => {
  if (e.key === 'Escape') { closeCommandPalette(); return; }
  if (e.key === 'ArrowDown') { e.preventDefault(); uiState.cmdIdx = Math.min(cmdCurrentItems.length - 1, uiState.cmdIdx + 1); renderCmdList(e.target.value); return; }
  if (e.key === 'ArrowUp') { e.preventDefault(); uiState.cmdIdx = Math.max(0, uiState.cmdIdx - 1); renderCmdList(e.target.value); return; }
  if (e.key === 'Enter' && cmdCurrentItems[uiState.cmdIdx]) { closeCommandPalette(); cmdCurrentItems[uiState.cmdIdx].act(); }
});
document.addEventListener('keydown', (e) => {
  if ((e.ctrlKey && e.key.toLowerCase() === 'k') || (e.altKey && e.key.toLowerCase() === 'u')) {
    e.preventDefault();
    window.openCommandPalette();
  }
});
