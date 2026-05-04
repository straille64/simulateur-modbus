import sys
from PyQt5.QtWidgets import QApplication
from modbus_server import ModbusServerManager
from gui import MainWindow


def main():
    app = QApplication(sys.argv)
    server = ModbusServerManager()
    window = MainWindow(server)
    window.show()
    sys.exit(app.exec_())


if __name__ == '__main__':
    main()
