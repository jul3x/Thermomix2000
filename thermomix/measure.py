import fcntl
import logging
import os
import tempfile
from contextlib import contextmanager

import minimalmodbus
import serial

from thermomix.config import (MODBUS_BAUDRATE, MODBUS_BYTESIZE, MODBUS_FRAQ,
                              MODBUS_PARITY, MODBUS_PORT, MODBUS_STOPBITS,
                              MODBUS_TIMEOUT)

logger = logging.getLogger(__name__)

# Web server and background logger share the same MODBUS bus - this lock
# makes sure their transactions do not interleave.
BUS_LOCK_PATH = os.path.join(tempfile.gettempdir(), "thermomix_modbus.lock")


class MeasureException(Exception):
    pass


@contextmanager
def _bus_lock():
    try:
        lock_file = open(BUS_LOCK_PATH, "a")  # pylint: disable=R1732
        try:
            os.chmod(BUS_LOCK_PATH, 0o666)
        except PermissionError:
            pass
    except PermissionError:
        # lock file created by another user - shared lock on read is fine
        lock_file = open(BUS_LOCK_PATH, "r")  # pylint: disable=R1732
    with lock_file:
        fcntl.flock(lock_file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(lock_file, fcntl.LOCK_UN)


def get_measures(devices):
    try:
        with _bus_lock():
            return _get_measures(devices)
    except serial.serialutil.SerialException:
        raise MeasureException("MODBUS Connector not found in given port")
    except minimalmodbus.NoResponseError:
        raise MeasureException("One of devices did not respond")


def read_all(devices):
    """Read every device independently. Returns {address: value} with only
    successfully read devices, so one broken sensor doesn't lose the rest."""
    values = {}
    with _bus_lock():
        try:
            instrument = _make_instrument()
        except serial.serialutil.SerialException as e:
            logger.error("MODBUS Connector not found in given port: %s", e)
            return values
        for name, data in devices.items():
            address = data["address"]
            try:
                values[address] = _read(instrument, address)
            except (minimalmodbus.ModbusException,
                    serial.serialutil.SerialException) as e:
                logger.warning("Failed to read device %s (address %s): %s",
                               name, address, e)
    return values


def _make_instrument():
    instrument = minimalmodbus.Instrument(MODBUS_PORT,
                                          1,
                                          mode=minimalmodbus.MODE_RTU)

    instrument.serial.baudrate = MODBUS_BAUDRATE
    instrument.serial.bytesize = MODBUS_BYTESIZE
    instrument.serial.stopbits = MODBUS_STOPBITS
    instrument.serial.parity = MODBUS_PARITY
    instrument.serial.timeout = MODBUS_TIMEOUT

    instrument.close_port_after_each_call = True
    instrument.clear_buffers_before_each_transaction = True
    return instrument


def _read(instrument, address):
    return instrument.read_register(address) / MODBUS_FRAQ


def _get_measures(devices):
    instrument = _make_instrument()

    measures = {}

    for device, data in devices.items():
        measures[device] = {
            'value': _read(instrument, data['address']),
            'address': data['address'],
        }
    return measures
