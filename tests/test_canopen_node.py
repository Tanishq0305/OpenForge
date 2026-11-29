
import pytest
from datetime import timedelta

from simulator.canopen_node import VirtualCANopenNode
from core.network.node_registry import NMTState


def test_generate_operational_heartbeat():
    node = VirtualCANopenNode(1, NMTState.OPERATIONAL)

    frame = node.generate_heartbeat()

    assert frame.cob_id == 0x701
    assert frame.data == bytes([0x05])
    assert len(frame.data) == 1


def test_generate_pre_operational_heartbeat():
    node = VirtualCANopenNode(2, NMTState.PRE_OPERATIONAL)

    frame = node.generate_heartbeat()

    assert frame.cob_id == 0x702
    assert frame.data == bytes([0x7F])


def test_generate_stopped_heartbeat():
    node = VirtualCANopenNode(3, NMTState.STOPPED)

    frame = node.generate_heartbeat()

    assert frame.cob_id == 0x703
    assert frame.data == bytes([0x04])


def test_node_can_change_state():
    node = VirtualCANopenNode(1, NMTState.PRE_OPERATIONAL)

    node.set_state(NMTState.OPERATIONAL)

    assert node.generate_heartbeat().data == bytes([0x05])


def test_stopped_node_does_not_generate_heartbeat():
    node = VirtualCANopenNode(1)
    node.stop()

    with pytest.raises(RuntimeError):
        node.generate_heartbeat()


def test_node_can_resume_heartbeat():
    node = VirtualCANopenNode(1)
    node.stop()
    node.resume()

    frame = node.generate_heartbeat()

    assert frame.data == bytes([0x05])


def test_invalid_node_id():
    with pytest.raises(ValueError):
        VirtualCANopenNode(128)


def test_boolean_node_id():
    with pytest.raises(TypeError):
        VirtualCANopenNode(True)


def test_zero_heartbeat_interval():
    with pytest.raises(ValueError):
        VirtualCANopenNode(
            1,
            heartbeat_interval=timedelta(seconds=0),
        )


def test_negative_heartbeat_interval():
    with pytest.raises(ValueError):
        VirtualCANopenNode(
            1,
            heartbeat_interval=timedelta(seconds=-1),
        )
