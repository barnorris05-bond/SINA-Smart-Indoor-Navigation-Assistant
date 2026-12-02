"""Offline tests for the OAK-D USB link-speed gate.

No DepthAI import: the gate works on the string form of the negotiated speed,
which is all the stereo branch needs to refuse a USB 2.0 link.
"""

from camera.usb_link import describe_link, is_usb3_speed


def test_usb3_speeds_are_accepted():
    assert is_usb3_speed("UsbSpeed.SUPER") is True
    assert is_usb3_speed("UsbSpeed.SUPER_PLUS") is True


def test_usb2_and_below_are_refused():
    # HIGH is what an OAK-D reports on a USB 2.0 port/cable: stereo is refused.
    assert is_usb3_speed("UsbSpeed.HIGH") is False
    assert is_usb3_speed("UsbSpeed.FULL") is False
    assert is_usb3_speed("UsbSpeed.LOW") is False
    assert is_usb3_speed("UsbSpeed.UNKNOWN") is False
    assert is_usb3_speed("") is False


def test_describe_link_is_log_safe():
    assert describe_link("UsbSpeed.HIGH") == "HIGH"
    assert describe_link("UsbSpeed.SUPER") == "SUPER"
    assert describe_link("") == "UNKNOWN"
