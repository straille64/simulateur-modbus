import time
import pytest
from pymodbus.client import ModbusTcpClient
from modbus_server import ModbusServerManager

TEST_PORT = 15020  # High port — no admin needed


@pytest.fixture(scope='module')
def server():
    mgr = ModbusServerManager()
    mgr.start('127.0.0.1', TEST_PORT)
    time.sleep(0.8)  # Give server time to start
    yield mgr
    mgr.stop()


def test_server_accepts_connection(server):
    client = ModbusTcpClient('127.0.0.1', port=TEST_PORT)
    assert client.connect()
    client.close()


def test_read_initial_holding_registers_are_zero(server):
    client = ModbusTcpClient('127.0.0.1', port=TEST_PORT)
    client.connect()
    result = client.read_holding_registers(0, count=4)
    assert not result.isError()
    assert list(result.registers) == [0, 0, 0, 0]
    client.close()


def test_client_writes_holding_register(server):
    client = ModbusTcpClient('127.0.0.1', port=TEST_PORT)
    client.connect()
    client.write_register(2, 5678)
    result = client.read_holding_registers(2, count=1)
    assert result.registers[0] == 5678
    client.close()


def test_api_set_get_coils(server):
    server.set_coils(0, [True, False, True])
    assert server.get_coils(0, 3) == [True, False, True]


def test_api_set_get_holding_registers(server):
    server.set_holding_registers(10, [100, 200])
    assert server.get_holding_registers(10, 2) == [100, 200]


def test_api_set_get_discrete_inputs(server):
    server.set_discrete_inputs(0, [False, True, False])
    assert server.get_discrete_inputs(0, 3) == [False, True, False]


def test_api_set_get_input_registers(server):
    server.set_input_registers(5, [999, 1000])
    assert server.get_input_registers(5, 2) == [999, 1000]


def test_server_stop_and_restart():
    mgr = ModbusServerManager()
    mgr.start('127.0.0.1', TEST_PORT + 1)
    time.sleep(0.5)
    assert mgr.is_running
    mgr.stop()
    assert not mgr.is_running
