
import pytest

from adapters.canopen.heartbeat import HeartbeatParser
from core.network.node_registry import NMTState


def test_parse_operational_heartbeat():
    message = HeartbeatParser.parse(0x701, bytes([0x05]))

    assert message.node_id == 1
    assert message.state == NMTState.OPERATIONAL
    assert message.cob_id == 0x701


def test_parse_pre_operational_heartbeat():
    message = HeartbeatParser.parse(0x702, bytes([0x7F]))

    assert message.node_id == 2
    assert message.state == NMTState.PRE_OPERATIONAL


def test_parse_stopped_heartbeat():
    message = HeartbeatParser.parse(0x703, bytes([0x04]))

    assert message.node_id == 3
    assert message.state == NMTState.STOPPED


def test_parse_boot_up_message():
    message = HeartbeatParser.parse(0x701, bytes([0x00]))

    assert message.state == NMTState.BOOT_UP


def test_invalid_cob_id():
    with pytest.raises(ValueError):
        HeartbeatParser.parse(0x600, bytes([0x05]))


def test_invalid_data_length():
    with pytest.raises(ValueError):
        HeartbeatParser.parse(0x701, bytes([0x05, 0x04]))


def test_empty_data():
    with pytest.raises(ValueError):
        HeartbeatParser.parse(0x701, b"")


def test_unknown_state_byte():
    with pytest.raises(ValueError):
        HeartbeatParser.parse(0x701, bytes([0x06]))


def test_invalid_data_type():
    with pytest.raises(TypeError):
        HeartbeatParser.parse(0x701, [0x05])


def test_invalid_cob_id_type():
    with pytest.raises(TypeError):
        HeartbeatParser.parse("0x701", bytes([0x05]))


def test_highest_valid_node_id():
    message = HeartbeatParser.parse(0x77F, bytes([0x05]))

    assert message.node_id == 127
