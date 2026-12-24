"""USB: flash a build with esptool and read the serial console."""
import subprocess
import sys

# USB vendor ids of the chips and bridges found on ESP boards: Espressif (native USB), Silicon Labs, WCH, FTDI.
ESP_USB_VIDS = {0x303A, 0x10C4, 0x1A86, 0x0403}


class UsbError(Exception):
    pass


def candidate_ports():
    """Serial ports that look like an ESP board, as (device, description) pairs."""
    from serial.tools import list_ports
    return [(p.device, p.description) for p in list_ports.comports() if p.vid in ESP_USB_VIDS]


def pick_port(port=None):
    """The port to use: ``port`` as given, or the only ESP-looking one. Raises UsbError if there is no clear pick."""
    if port:
        return port
    found = candidate_ports()
    if len(found) == 1:
        return found[0][0]
    if not found:
        raise UsbError("no ESP board found on USB; connect it, or name the port with --device (for example COM3 "
                       "or /dev/ttyUSB0)")
    listing = ", ".join(f"{device} ({description})" for device, description in found)
    raise UsbError(f"more than one ESP board is connected ({listing}); choose one with --device")


def flash_command(host_chip, parts, build_dir, port=None, baud=460800):
    """The esptool command that writes every flash part of a build. NVS (Wi-Fi settings) is not among them."""
    command = [sys.executable, "-m", "esptool", "--chip", host_chip, "--baud", str(baud)]
    if port:
        command += ["--port", port]
    command += ["write-flash"]
    for part in parts:
        command += [hex(part["offset"]), str(build_dir / part["path"])]
    return command


def flash(host_chip, parts, build_dir, echo, port=None, baud=460800):
    """Write the build to the board over USB, streaming esptool's output to ``echo``. Raises UsbError."""
    if not parts:
        raise UsbError("this build has no flash parts (flash_parts.json); build it again")
    command = flash_command(host_chip, parts, build_dir, port, baud)
    echo("== " + " ".join(command[2:]))
    try:
        proc = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace")
    except OSError as exc:
        raise UsbError(f"could not run esptool: {exc}") from None
    for line in proc.stdout:
        echo(line.rstrip("\r\n"))
    if proc.wait():
        raise UsbError(f"esptool exited with {proc.returncode}")


def read_serial(port, write, baud=115200, stop=lambda: False):
    """Pass the serial console of ``port`` to ``write`` (text chunks) until ``stop()`` or the port goes away."""
    import serial
    try:
        link = serial.Serial(port, baud, timeout=0.5)
    except (serial.SerialException, OSError) as exc:
        raise UsbError(f"could not open {port}: {exc}") from None
    try:
        while not stop():
            try:
                data = link.read(link.in_waiting or 1)
            except (serial.SerialException, OSError) as exc:
                raise UsbError(f"lost {port}: {exc}") from None
            if data:
                write(data.decode(errors="replace"))
    finally:
        link.close()
