import queue as _queue
import struct
import threading

from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QPushButton,
    QTabWidget,
    QTableWidget,
    QTableWidgetItem,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from data_manager import (
    decode_float32, decode_int16, decode_int32, decode_uint16, decode_uint32,
    encode_float32, encode_int16, encode_int32, encode_uint16, encode_uint32,
)
from modbus_server import ModbusServerManager

APP_VERSION = 'v1.1.0'

FORMATS = ['UInt16', 'Int16', 'UInt32', 'Int32', 'Float32']
ENDIANNESS_LABELS = ['BIG (ABCD)', 'LITTLE (DCBA)', 'BYTE_SWAP (BADC)', 'WORD_SWAP (CDAB)']
ENDIANNESS_KEYS = ['BIG', 'LITTLE', 'BYTE_SWAP', 'WORD_SWAP']


# ── Boolean table ─────────────────────────────────────────────────────────────

class BooleanTable(QWidget):
    """Editable table for Coils or Discrete Inputs."""

    def __init__(
        self,
        read_only_label: str,
        server: ModbusServerManager,
        get_fn,
        set_fn,
        start_address: int = 0,
        quantity: int = 64,
    ):
        super().__init__()
        self._server = server
        self._get_fn = get_fn
        self._set_fn = set_fn
        self._start_address = start_address
        self._quantity = quantity

        layout = QVBoxLayout(self)
        self._table = QTableWidget(quantity, 3)
        self._table.setHorizontalHeaderLabels(['Adresse (hex)', 'Valeur', 'Accès Modbus'])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)

        for row in range(quantity):
            actual = start_address + row
            addr = QTableWidgetItem(f'0x{actual:04X}  ({actual})')
            addr.setFlags(Qt.ItemIsEnabled)
            self._table.setItem(row, 0, addr)

            chk = QCheckBox()
            chk.stateChanged.connect(lambda state, r=row: self._on_toggle(r, state))
            self._table.setCellWidget(row, 1, chk)

            access = QTableWidgetItem(read_only_label)
            access.setFlags(Qt.ItemIsEnabled)
            self._table.setItem(row, 2, access)

        layout.addWidget(self._table)

    def _on_toggle(self, row: int, state: int):
        if self._server.is_running:
            self._set_fn(self._start_address + row, [bool(state)])

    def refresh(self):
        if not self._server.is_running:
            return
        values = self._get_fn(self._start_address, self._quantity)
        for row, val in enumerate(values):
            chk = self._table.cellWidget(row, 1)
            if chk:
                chk.blockSignals(True)
                chk.setChecked(bool(val))
                chk.blockSignals(False)


# ── Bit expansion dialog ──────────────────────────────────────────────────────

class BitDialog(QDialog):
    """Shows and toggles all 16 individual bits of a 16-bit register."""

    def __init__(self, address: int, word: int, set_fn, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f'Bits — adresse {address}  (0x{address:04X})')
        self._address = address
        self._word = word
        self._set_fn = set_fn

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel(f'Registre 0x{address:04X} = 0x{word:04X}  ({word})'))

        grid_widget = QWidget()
        grid = QGridLayout(grid_widget)
        self._checkboxes = {}
        for bit in range(15, -1, -1):
            col = 15 - bit
            grid.addWidget(QLabel(f'b{bit}'), 0, col, Qt.AlignCenter)
            chk = QCheckBox()
            chk.setChecked(bool((word >> bit) & 1))
            chk.stateChanged.connect(lambda state, b=bit: self._toggle_bit(b, state))
            self._checkboxes[bit] = chk
            grid.addWidget(chk, 1, col, Qt.AlignCenter)
        layout.addWidget(grid_widget)

        btns = QDialogButtonBox(QDialogButtonBox.Close)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)
        self.setMinimumWidth(520)

    def _toggle_bit(self, bit: int, state: int):
        if state:
            self._word |= (1 << bit)
        else:
            self._word &= ~(1 << bit)
        self._set_fn(self._address, [self._word])


# ── Register table ────────────────────────────────────────────────────────────

class RegisterTable(QWidget):
    """Editable table for Input or Holding Registers with multi-format display."""

    def __init__(
        self,
        server: ModbusServerManager,
        get_fn,
        set_fn,
        main_window,
        start_address: int = 0,
        quantity: int = 64,
    ):
        super().__init__()
        self._server = server
        self._get_fn = get_fn
        self._set_fn = set_fn
        self._win = main_window
        self._start_address = start_address
        self._quantity = quantity
        self._formats = ['UInt16'] * quantity

        layout = QVBoxLayout(self)
        self._table = QTableWidget(quantity, 5)
        self._table.setHorizontalHeaderLabels(['Adresse', 'Hex', 'Valeur brute (WORD)', 'Format', 'Valeur interprétée'])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self._table.setEditTriggers(QTableWidget.DoubleClicked)

        for row in range(quantity):
            actual = start_address + row
            addr = QTableWidgetItem(f'0x{actual:04X}  ({actual})')
            addr.setFlags(Qt.ItemIsEnabled)
            self._table.setItem(row, 0, addr)

            hex_item = QTableWidgetItem('0x0000')
            hex_item.setFlags(Qt.ItemIsEnabled)
            self._table.setItem(row, 1, hex_item)

            raw_item = QTableWidgetItem('0')
            raw_item.setFlags(Qt.ItemIsEnabled)
            self._table.setItem(row, 2, raw_item)

            combo = QComboBox()
            combo.addItems(FORMATS)
            combo.currentTextChanged.connect(lambda fmt, r=row: self._on_format_changed(r, fmt))
            self._table.setCellWidget(row, 3, combo)

            self._table.setItem(row, 4, QTableWidgetItem('0'))

        self._table.itemChanged.connect(self._on_item_changed)
        self._table.setContextMenuPolicy(Qt.CustomContextMenu)
        self._table.customContextMenuRequested.connect(self._show_context_menu)
        layout.addWidget(self._table)

    def _on_format_changed(self, row: int, fmt: str):
        self._formats[row] = fmt
        if self._server.is_running:
            words = self._get_fn(self._start_address + row, 2)
            self._refresh_row(row, words)

    def _on_item_changed(self, item: QTableWidgetItem):
        if item.column() != 4 or not self._server.is_running:
            return
        row = item.row()
        fmt = self._formats[row]
        text = item.text().strip()
        try:
            self._write_value(row, fmt, text)
        except (ValueError, struct.error, OverflowError):
            pass

    def _write_value(self, row: int, fmt: str, text: str):
        actual = self._start_address + row
        en = self._win.endianness
        if fmt == 'UInt16':
            self._set_fn(actual, [encode_uint16(int(text))])
        elif fmt == 'Int16':
            self._set_fn(actual, [encode_int16(int(text))])
        elif fmt == 'Int32':
            w0, w1 = encode_int32(int(text), en)
            self._set_fn(actual, [w0, w1])
        elif fmt == 'UInt32':
            w0, w1 = encode_uint32(int(text), en)
            self._set_fn(actual, [w0, w1])
        elif fmt == 'Float32':
            w0, w1 = encode_float32(float(text), en)
            self._set_fn(actual, [w0, w1])

    def _refresh_row(self, row: int, words: list):
        if not words:
            return
        w0 = words[0] & 0xFFFF
        fmt = self._formats[row]
        en = self._win.endianness

        self._table.blockSignals(True)
        try:
            self._table.item(row, 1).setText(f'0x{w0:04X}')
            self._table.item(row, 2).setText(str(w0))

            try:
                if fmt == 'UInt16':
                    interpreted = str(decode_uint16(w0))
                elif fmt == 'Int16':
                    interpreted = str(decode_int16(w0))
                elif fmt in ('Int32', 'UInt32', 'Float32') and len(words) >= 2:
                    w1 = words[1] & 0xFFFF
                    if fmt == 'Int32':
                        interpreted = str(decode_int32(w0, w1, en))
                    elif fmt == 'UInt32':
                        interpreted = str(decode_uint32(w0, w1, en))
                    else:
                        interpreted = f'{decode_float32(w0, w1, en):.6g}'
                else:
                    interpreted = '—'
            except Exception:
                interpreted = 'ERR'

            self._table.item(row, 4).setText(interpreted)
        finally:
            self._table.blockSignals(False)

    def refresh(self):
        if not self._server.is_running:
            return
        # +1 for 32-bit lookahead at last row (always within datastore bounds)
        all_words = self._get_fn(self._start_address, self._quantity + 1)
        for row in range(self._quantity):
            self._refresh_row(row, all_words[row:row + 2])

    def _show_context_menu(self, pos):
        row = self._table.rowAt(pos.y())
        if row < 0:
            return
        actual = self._start_address + row
        menu = QMenu(self)
        action = menu.addAction(f'Voir les bits — adresse {actual}')
        if menu.exec_(self._table.viewport().mapToGlobal(pos)) == action:
            words = self._get_fn(actual, 1) if self._server.is_running else [0]
            word = words[0] if words else 0
            dlg = BitDialog(actual, word, self._set_fn, self)
            dlg.exec_()


# ── Main Window ───────────────────────────────────────────────────────────────

class MainWindow(QMainWindow):
    def __init__(self, server: ModbusServerManager):
        super().__init__()
        self._server = server
        self.endianness = 'BIG'
        self.setWindowTitle(f'Simulateur Modbus TCP/IP  —  {APP_VERSION}')
        self.resize(1300, 860)
        self._build_ui()

        self._refresh_timer = QTimer()
        self._refresh_timer.timeout.connect(self._refresh_all)
        self._refresh_timer.start(500)

    def _build_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.addWidget(self._build_network_bar())
        root.addWidget(self._build_config_bar())
        root.addWidget(self._build_tabs())
        root.addWidget(self._build_log_pane())

    def _build_network_bar(self):
        group = QGroupBox('Paramètres réseau')
        row = QHBoxLayout(group)

        row.addWidget(QLabel('IP :'))
        self._ip_edit = QLineEdit('0.0.0.0')
        self._ip_edit.setFixedWidth(130)
        row.addWidget(self._ip_edit)

        row.addWidget(QLabel('Port :'))
        self._port_edit = QLineEdit('502')
        self._port_edit.setFixedWidth(70)
        row.addWidget(self._port_edit)

        self._start_btn = QPushButton('Démarrer')
        self._start_btn.setFixedWidth(110)
        self._start_btn.clicked.connect(self._toggle_server)
        row.addWidget(self._start_btn)

        row.addSpacing(20)
        row.addWidget(QLabel('Endianness (32 bits) :'))
        self._endian_combo = QComboBox()
        self._endian_combo.addItems(ENDIANNESS_LABELS)
        self._endian_combo.currentIndexChanged.connect(
            lambda i: setattr(self, 'endianness', ENDIANNESS_KEYS[i])
        )
        row.addWidget(self._endian_combo)

        row.addStretch()
        version_lbl = QLabel(APP_VERSION)
        version_lbl.setStyleSheet('color: gray; font-size: 10px;')
        row.addWidget(version_lbl)
        return group

    def _build_config_bar(self):
        group = QGroupBox('Configuration du serveur (avant démarrage)')
        row = QHBoxLayout(group)

        row.addWidget(QLabel('ID Esclave (Unit ID) :'))
        self._unit_id_edit = QLineEdit('1')
        self._unit_id_edit.setFixedWidth(50)
        row.addWidget(self._unit_id_edit)

        row.addSpacing(20)
        row.addWidget(QLabel('Adresse début :'))
        self._start_addr_edit = QLineEdit('0')
        self._start_addr_edit.setFixedWidth(70)
        row.addWidget(self._start_addr_edit)

        row.addSpacing(10)
        row.addWidget(QLabel('Quantité :'))
        self._quantity_edit = QLineEdit('64')
        self._quantity_edit.setFixedWidth(70)
        row.addWidget(self._quantity_edit)

        row.addSpacing(10)
        row.addWidget(QLabel('(ex: début=0, quantité=100 → adresses 0..99)'))
        row.addStretch()
        return group

    def _build_tabs(self):
        self._tabs = QTabWidget()
        self._rebuild_tabs(start_address=0, quantity=64)
        return self._tabs

    def _rebuild_tabs(self, start_address: int, quantity: int):
        """Recreate all four memory tables with the given address range."""
        current_idx = self._tabs.currentIndex() if self._tabs.count() else 0
        while self._tabs.count():
            self._tabs.removeTab(0)

        self._coils_tab = BooleanTable(
            'R/W', self._server,
            self._server.get_coils, self._server.set_coils,
            start_address, quantity,
        )
        self._di_tab = BooleanTable(
            'R seule (client)', self._server,
            self._server.get_discrete_inputs, self._server.set_discrete_inputs,
            start_address, quantity,
        )
        self._ir_tab = RegisterTable(
            self._server,
            self._server.get_input_registers,
            self._server.set_input_registers,
            self, start_address, quantity,
        )
        self._hr_tab = RegisterTable(
            self._server,
            self._server.get_holding_registers,
            self._server.set_holding_registers,
            self, start_address, quantity,
        )

        self._tabs.addTab(self._coils_tab, 'Coils (0x)')
        self._tabs.addTab(self._di_tab, 'Discrete Inputs (1x)')
        self._tabs.addTab(self._ir_tab, 'Input Registers (3x)')
        self._tabs.addTab(self._hr_tab, 'Holding Registers (4x)')
        self._tabs.setCurrentIndex(max(0, min(current_idx, 3)))

    def _build_log_pane(self):
        group = QGroupBox('Logs serveur')
        layout = QVBoxLayout(group)
        self._log_text = QTextEdit()
        self._log_text.setReadOnly(True)
        self._log_text.setFixedHeight(130)
        self._log_text.setFont(QFont('Courier New', 9))
        layout.addWidget(self._log_text)
        group.setFixedHeight(160)
        return group

    def _toggle_server(self):
        if self._server.is_running:
            self._start_btn.setEnabled(False)
            self._start_btn.setText('Arrêt…')
            threading.Thread(target=self._do_stop, daemon=True).start()
        else:
            host = self._ip_edit.text().strip() or '0.0.0.0'
            try:
                port = int(self._port_edit.text().strip())
                unit_id = int(self._unit_id_edit.text().strip())
                start_address = int(self._start_addr_edit.text().strip())
                quantity = int(self._quantity_edit.text().strip())
            except ValueError:
                self._log('Configuration invalide — vérifiez les champs numériques.')
                return
            if not (1 <= unit_id <= 247):
                self._log('Unit ID invalide (1..247).')
                return
            if not (1 <= quantity <= 65535):
                self._log('Quantité invalide (1..65535).')
                return

            self._rebuild_tabs(start_address, quantity)
            self._server.start(host, port, unit_id=unit_id, start_address=start_address, quantity=quantity)
            self._start_btn.setText('Arrêter')
            self._log(
                f'Serveur démarré sur {host}:{port} | '
                f'Unit ID={unit_id} | '
                f'Adresses {start_address}..{start_address + quantity - 1}'
            )

    def _do_stop(self):
        self._server.stop()
        QTimer.singleShot(0, self._on_stopped)

    def _on_stopped(self):
        self._start_btn.setText('Démarrer')
        self._start_btn.setEnabled(True)
        self._log('Serveur arrêté.')

    def _refresh_all(self):
        self._coils_tab.refresh()
        self._di_tab.refresh()
        self._ir_tab.refresh()
        self._hr_tab.refresh()
        self._drain_log_queue()

    def _drain_log_queue(self):
        while True:
            try:
                self._log(self._server.log_queue.get_nowait())
            except _queue.Empty:
                break

    def _log(self, message: str):
        self._log_text.append(message)
