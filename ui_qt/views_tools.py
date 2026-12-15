"""View utilitas: Konverter PDF lokal dan Pengaturan Akun DPAPI."""
import os
import subprocess

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import config
import credentials
import engine_bridge
import pdf_tools
import store
from ui_qt.portal_panel import PortalPanel
from ui_qt.theme import MUTED, SUCCESS, TEXT_SOFT
from ui_qt.widgets import SectionCard


class _PdfImageWorker(QObject):
    finished = Signal(bool, str, int, str)

    def __init__(self, paths: list, out_path: str, page_size: str, orientation: str, margin: str):
        super().__init__()
        self.paths = list(paths)
        self.out_path = out_path
        self.page_size = page_size
        self.orientation = orientation
        self.margin = margin
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:
        try:
            items = []
            for p in self.paths[:50]:
                if self._cancelled:
                    return
                with open(p, "rb") as f:
                    items.append({"name": os.path.basename(p), "bytes": f.read()})
            if self._cancelled:
                return
            pdf_bytes, pages = pdf_tools.images_to_pdf(
                items,
                page_size=self.page_size,
                orientation=self.orientation,
                margin=self.margin,
            )
            if self._cancelled:
                return
            with open(self.out_path, "wb") as f:
                f.write(pdf_bytes)
            if not self._cancelled:
                self.finished.emit(True, self.out_path, pages, "")
        except Exception as e:
            if not self._cancelled:
                self.finished.emit(False, self.out_path, 0, str(e))


class PdfView(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._image_paths = []
        self._img_thread = None
        self._img_worker = None
        self._closing = False

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        tabs = QTabWidget()
        lay.addWidget(tabs)

        # Tab 1: Gambar ke PDF
        img_tab = QWidget()
        il = QVBoxLayout(img_tab)
        il.setContentsMargins(12, 12, 12, 12)
        il.setSpacing(10)

        card1 = SectionCard("Gabungkan Gambar ke PDF", "Mendukung PNG, JPEG, WEBP, BMP, dan GIF.")
        bar1 = QHBoxLayout()
        btn_pick = QPushButton("Pilih Gambar...")
        btn_pick.setObjectName("BlueBtn")
        btn_pick.clicked.connect(self._pick_images)
        btn_up = QPushButton("Naik")
        btn_up.clicked.connect(lambda: self._move_image(-1))
        btn_down = QPushButton("Turun")
        btn_down.clicked.connect(lambda: self._move_image(1))
        btn_rem = QPushButton("Hapus Pilihan")
        btn_rem.clicked.connect(self._remove_selected_image)
        btn_clr = QPushButton("Bersihkan")
        btn_clr.clicked.connect(self._clear_images)
        bar1.addWidget(btn_pick)
        bar1.addWidget(btn_up)
        bar1.addWidget(btn_down)
        bar1.addWidget(btn_rem)
        bar1.addWidget(btn_clr)
        bar1.addStretch()
        card1.main_layout.addLayout(bar1)

        self.lst_images = QListWidget()
        self.lst_images.setMinimumHeight(170)
        card1.main_layout.addWidget(self.lst_images)

        opt1 = QHBoxLayout()
        self.cb_img_size = QComboBox()
        self.cb_img_size.addItems(["a4", "f4", "letter", "fit"])
        self.cb_img_ori = QComboBox()
        self.cb_img_ori.addItems(["auto", "portrait", "landscape"])
        self.cb_img_margin = QComboBox()
        self.cb_img_margin.addItems(["small", "none", "medium"])
        opt1.addWidget(QLabel("Ukuran:"))
        opt1.addWidget(self.cb_img_size)
        opt1.addWidget(QLabel("Orientasi:"))
        opt1.addWidget(self.cb_img_ori)
        opt1.addWidget(QLabel("Margin:"))
        opt1.addWidget(self.cb_img_margin)
        opt1.addStretch()
        card1.main_layout.addLayout(opt1)

        opt2 = QHBoxLayout()
        self.inp_img_out = QLineEdit("gambar-ke-pdf.pdf")
        self.btn_make_img = QPushButton("Simpan PDF...")
        self.btn_make_img.setObjectName("PrimaryBtn")
        self.btn_make_img.clicked.connect(self._convert_images)
        opt2.addWidget(self.inp_img_out, 1)
        opt2.addWidget(self.btn_make_img)
        card1.main_layout.addLayout(opt2)

        self.lbl_img_status = QLabel("")
        self.lbl_img_status.setStyleSheet(f"font-size:12px;color:{MUTED};")
        self.lbl_img_status.setVisible(False)
        card1.main_layout.addWidget(self.lbl_img_status)
        il.addWidget(card1)
        il.addStretch()
        tabs.addTab(img_tab, "Gambar ke PDF")

        # Tab 2: Teks / Kode ke PDF
        txt_tab = QWidget()
        tl = QVBoxLayout(txt_tab)
        tl.setContentsMargins(12, 12, 12, 12)
        tl.setSpacing(10)

        card2 = SectionCard("Teks / Kode ke PDF")
        row_meta = QHBoxLayout()
        self.inp_txt_title = QLineEdit()
        self.inp_txt_title.setPlaceholderText("Judul dokumen (opsional)...")
        self.cb_txt_font = QComboBox()
        self.cb_txt_font.addItems(["helvetica", "courier", "times"])
        self.sp_txt_size = QSpinBox()
        self.sp_txt_size.setRange(8, 24)
        self.sp_txt_size.setValue(11)
        self.sp_txt_size.setSuffix(" pt")
        self.cb_txt_size = QComboBox()
        self.cb_txt_size.addItems(["a4", "f4", "letter"])
        row_meta.addWidget(self.inp_txt_title, 1)
        row_meta.addWidget(self.cb_txt_size)
        row_meta.addWidget(self.cb_txt_font)
        row_meta.addWidget(self.sp_txt_size)
        card2.main_layout.addLayout(row_meta)

        self.txt_body = QPlainTextEdit()
        self.txt_body.setPlaceholderText("Tempel catatan kuliah atau potongan kode di sini...")
        self.txt_body.setMinimumHeight(230)
        card2.main_layout.addWidget(self.txt_body)

        row_save = QHBoxLayout()
        self.inp_txt_out = QLineEdit("dokumen-teks.pdf")
        btn_make_txt = QPushButton("Simpan PDF...")
        btn_make_txt.setObjectName("PrimaryBtn")
        btn_make_txt.clicked.connect(self._convert_text)
        row_save.addWidget(self.inp_txt_out, 1)
        row_save.addWidget(btn_make_txt)
        card2.main_layout.addLayout(row_save)
        tl.addWidget(card2)
        tabs.addTab(txt_tab, "Teks / Kode ke PDF")

    def _refresh_image_list(self, select_row: int = -1) -> None:
        self.lst_images.clear()
        for p in self._image_paths:
            self.lst_images.addItem(os.path.basename(p))
        if 0 <= select_row < len(self._image_paths):
            self.lst_images.setCurrentRow(select_row)

    def _pick_images(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(
            self, "Pilih Gambar", "", "Gambar (*.png *.jpg *.jpeg *.webp *.bmp *.gif)"
        )
        if files:
            self._image_paths.extend(files)
            self._refresh_image_list(len(self._image_paths) - 1)

    def _move_image(self, delta: int) -> None:
        row = self.lst_images.currentRow()
        nxt = row + delta
        if row < 0 or nxt < 0 or nxt >= len(self._image_paths):
            return
        self._image_paths[row], self._image_paths[nxt] = self._image_paths[nxt], self._image_paths[row]
        self._refresh_image_list(nxt)

    def _remove_selected_image(self) -> None:
        row = self.lst_images.currentRow()
        if 0 <= row < len(self._image_paths):
            self._image_paths.pop(row)
            self._refresh_image_list(min(row, len(self._image_paths) - 1))

    def _clear_images(self) -> None:
        self._image_paths.clear()
        self.lst_images.clear()

    def _convert_images(self) -> None:
        if self._img_thread is not None and self._img_thread.isRunning():
            return
        if not self._image_paths:
            QMessageBox.information(self, "UPI-Hub", "Pilih minimal 1 gambar terlebih dahulu.")
            return
        default_name = self.inp_img_out.text().strip() or "gambar-ke-pdf.pdf"
        out, _ = QFileDialog.getSaveFileName(self, "Simpan PDF", default_name, "PDF (*.pdf)")
        if not out:
            return
        self.btn_make_img.setEnabled(False)
        self.btn_make_img.setText("Mengonversi...")
        self.lbl_img_status.setText(f"Mengonversi {min(len(self._image_paths), 50)} gambar ke PDF...")
        self.lbl_img_status.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};font-weight:600;")
        self.lbl_img_status.setVisible(True)

        thread = QThread(self)
        worker = _PdfImageWorker(
            self._image_paths,
            out,
            self.cb_img_size.currentText(),
            self.cb_img_ori.currentText(),
            self.cb_img_margin.currentText(),
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_images_converted)
        worker.finished.connect(thread.quit)
        thread.finished.connect(worker.deleteLater)
        thread.finished.connect(thread.deleteLater)
        thread.finished.connect(self._on_img_thread_done)
        self._img_thread = thread
        self._img_worker = worker
        thread.start()

    def _on_img_thread_done(self) -> None:
        self._img_thread = None
        self._img_worker = None

    def _on_images_converted(self, ok: bool, out: str, pages: int, err: str) -> None:
        if self._closing:
            return
        self.btn_make_img.setEnabled(True)
        self.btn_make_img.setText("Simpan PDF...")
        if ok:
            self.lbl_img_status.setText(f"Selesai: {pages} halaman tersimpan ke {os.path.basename(out)}")
            self.lbl_img_status.setStyleSheet(f"font-size:12px;color:{SUCCESS};font-weight:600;")
            QMessageBox.information(self, "UPI-Hub", f"PDF berhasil disimpan ({pages} halaman):\n{out}")
        else:
            self.lbl_img_status.setText(f"Gagal membuat PDF: {err}")
            self.lbl_img_status.setStyleSheet("font-size:12px;color:#DC2626;font-weight:600;")
            QMessageBox.warning(self, "UPI-Hub", f"Gagal membuat PDF: {err}")

    def shutdown(self) -> None:
        self._closing = True
        worker = self._img_worker
        thread = self._img_thread
        if worker is not None:
            worker.cancel()
            try:
                worker.finished.disconnect(self._on_images_converted)
            except Exception:
                pass
        if thread is not None and thread.isRunning():
            thread.quit()
            thread.wait(2500)

    def _convert_text(self) -> None:
        txt = self.txt_body.toPlainText()
        if not txt.strip():
            QMessageBox.information(self, "UPI-Hub", "Isi teks dokumen terlebih dahulu.")
            return
        default_name = self.inp_txt_out.text().strip() or "dokumen-teks.pdf"
        out, _ = QFileDialog.getSaveFileName(self, "Simpan PDF", default_name, "PDF (*.pdf)")
        if not out:
            return
        try:
            pdf_bytes, pages = pdf_tools.text_to_pdf(
                text=txt,
                title=self.inp_txt_title.text().strip(),
                page_size=self.cb_txt_size.currentText(),
                margin="medium",
                font=self.cb_txt_font.currentText(),
                font_size=self.sp_txt_size.value(),
            )
            with open(out, "wb") as f:
                f.write(pdf_bytes)
            QMessageBox.information(self, "UPI-Hub", f"PDF berhasil disimpan ({pages} halaman):\n{out}")
        except Exception as e:
            QMessageBox.warning(self, "UPI-Hub", f"Gagal membuat PDF: {e}")


class SettingsView(QWidget):
    credentialsUpdated = Signal()
    backToDash = Signal()

    def __init__(self, get_store, save_store, parent=None):
        super().__init__(parent)
        self.get_store = get_store
        self.save_store = save_store

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea(self)
        scroll.setWidgetResizable(True)
        outer.addWidget(scroll)

        host = QWidget()
        lay = QVBoxLayout(host)
        lay.setContentsMargins(16, 16, 16, 16)
        lay.setSpacing(12)
        scroll.setWidget(host)

        card = SectionCard(
            "Pengaturan Akun SSO UPI (DPAPI Terenkripsi)",
            "NIM dan kata sandi dienkripsi dengan Windows DPAPI (CryptProtectData) dan hanya tersimpan lokal di perangkat ini.",
        )
        btn_back = QPushButton("Kembali ke Dashboard")
        btn_back.clicked.connect(self.backToDash.emit)
        card.header_layout.addWidget(btn_back)

        self.lbl_status = QLabel("")
        self.lbl_status.setStyleSheet(f"font-size:12px;color:{TEXT_SOFT};font-weight:600;")
        card.main_layout.addWidget(self.lbl_status)

        self.inp_nim = QLineEdit()
        self.inp_nim.setPlaceholderText("NIM mahasiswa (misal 2400001)")
        self.inp_pass = QLineEdit()
        self.inp_pass.setPlaceholderText("Kata sandi SSO UPI (kosongkan jika hanya mengganti NIM)")
        self.inp_pass.setEchoMode(QLineEdit.Password)

        card.main_layout.addWidget(QLabel("NIM:"))
        card.main_layout.addWidget(self.inp_nim)
        card.main_layout.addWidget(QLabel("Kata Sandi SSO:"))
        card.main_layout.addWidget(self.inp_pass)

        row_btn = QHBoxLayout()
        btn_save = QPushButton("Simpan Kredensial")
        btn_save.setObjectName("PrimaryBtn")
        btn_save.clicked.connect(self._save_creds)
        btn_del = QPushButton("Hapus Kredensial")
        btn_del.clicked.connect(self._clear_creds)
        row_btn.addWidget(btn_save)
        row_btn.addWidget(btn_del)
        row_btn.addStretch()
        card.main_layout.addLayout(row_btn)
        lay.addWidget(card)

        pref_card = SectionCard("Preferensi & Utilitas Lokal")
        self.cb_notify = QCheckBox("Aktifkan notifikasi pengingat tugas & tenggat ≤ 24 jam")
        self.cb_notify.stateChanged.connect(self._toggle_notify)
        pref_card.main_layout.addWidget(self.cb_notify)

        self.lbl_data_path = QLabel("")
        self.lbl_data_path.setStyleSheet(f"font-size:12px;color:{MUTED};")
        self.lbl_data_path.setWordWrap(True)
        pref_card.main_layout.addWidget(self.lbl_data_path)

        u_row = QHBoxLayout()
        btn_folder = QPushButton("Buka Folder Data")
        btn_folder.clicked.connect(self._open_data_dir)
        btn_cli = QPushButton("Buka Engine CLI (C++)")
        btn_cli.setObjectName("BlueBtn")
        btn_cli.clicked.connect(self._open_engine_cli)
        u_row.addWidget(btn_folder)
        u_row.addWidget(btn_cli)
        u_row.addStretch()
        pref_card.main_layout.addLayout(u_row)
        lay.addWidget(pref_card)
        lay.addStretch()

        self.refresh()

    def refresh(self) -> None:
        creds = credentials.load_credentials()
        if creds and creds.get("nim"):
            self.lbl_status.setText(f"Tersimpan aman untuk NIM: {creds['nim']}")
            self.lbl_status.setStyleSheet(f"font-size:12px;color:{SUCCESS};font-weight:700;")
            self.inp_nim.setText(creds["nim"])
        else:
            self.lbl_status.setText("Belum ada kredensial tersimpan.")
            self.lbl_status.setStyleSheet(f"font-size:12px;color:{MUTED};font-weight:600;")

        st = self.get_store()
        self.cb_notify.blockSignals(True)
        self.cb_notify.setChecked(bool(st.get("notify_enabled", True)))
        self.cb_notify.blockSignals(False)
        self.lbl_data_path.setText(f"Lokasi penyimpanan lokal: {store.store_path(st.get('user') or 'default')}")

    def _open_data_dir(self) -> None:
        os.makedirs(config.DATA_DIR, exist_ok=True)
        os.startfile(config.DATA_DIR)

    def _save_creds(self) -> None:
        nim = self.inp_nim.text().strip()
        pw = self.inp_pass.text()
        if not nim:
            QMessageBox.information(self, "UPI-Hub", "NIM wajib diisi.")
            return
        if not pw:
            existing = credentials.load_credentials()
            if existing and existing.get("password"):
                pw = existing["password"]
            else:
                QMessageBox.information(self, "UPI-Hub", "Kata sandi SSO wajib diisi untuk penyimpanan pertama.")
                return
        credentials.save_credentials(nim, pw)
        self.inp_pass.clear()
        self.refresh()
        self.credentialsUpdated.emit()
        QMessageBox.information(self, "UPI-Hub", "Kredensial berhasil dienkripsi dan disimpan.")

    def _clear_creds(self) -> None:
        credentials.clear_credentials()
        PortalPanel.clear_session_cookies()
        self.inp_nim.clear()
        self.inp_pass.clear()
        self.refresh()
        self.lbl_status.setText("Kredensial tersimpan & sesi login portal (cookie/cache) telah dibersihkan.")
        self.lbl_status.setStyleSheet(f"font-size:12px;color:{SUCCESS};font-weight:600;")
        self.credentialsUpdated.emit()

    def _toggle_notify(self) -> None:
        st = self.get_store()
        st["notify_enabled"] = self.cb_notify.isChecked()
        self.save_store(st)

    def _open_engine_cli(self) -> None:
        exe = config.find_resource("engine.exe")
        if not os.path.isfile(exe):
            QMessageBox.warning(self, "UPI-Hub", "engine.exe belum ditemukan. Jalankan build.bat terlebih dahulu.")
            return
        args = [exe]
        exporter = getattr(engine_bridge, "export_tsv_for_cli", None)
        if callable(exporter):
            try:
                tsv_path = exporter(self.get_store())
                if tsv_path and os.path.isfile(tsv_path):
                    args.append(tsv_path)
            except Exception:
                pass
        subprocess.Popen(
            args,
            cwd=os.path.dirname(exe),
            creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0),
        )
