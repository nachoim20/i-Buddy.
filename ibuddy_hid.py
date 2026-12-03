"""Acceso al i-Buddy mediante la pila HID nativa de Windows."""

from contextlib import contextmanager
import ctypes as ct
from ctypes import wintypes as wt
from dataclasses import dataclass
import re


VENDOR_ID = 0x1130
PRODUCT_IDS = (0x0001, 0x0002)
OFF = 0xFF
HEADER = b"\x00USBC\x00\x40\x02"
HID_SUCCESS = 0x00110000
INVALID_HANDLE = ct.c_void_p(-1).value
DEVICE_PATH = re.compile(r"vid_1130&pid_000[12](?:&|#)", re.IGNORECASE)
MI_01 = re.compile(r"&mi_01(?:&|#)", re.IGNORECASE)


class HidAttributes(ct.Structure):
    _fields_ = [
        ("size", wt.DWORD), ("vendor", wt.USHORT), ("product", wt.USHORT),
        ("version", wt.USHORT),
    ]


class HidCaps(ct.Structure):
    _fields_ = [
        ("usage", wt.USHORT), ("usage_page", wt.USHORT),
        ("input_length", wt.USHORT), ("output_length", wt.USHORT),
        ("feature_length", wt.USHORT), ("reserved", wt.USHORT * 17),
        ("counts", wt.USHORT * 10),
    ]


def bind(dll, name, result, *arguments):
    function = getattr(dll, name)
    function.restype = result
    function.argtypes = arguments
    return function


def win_error(operation):
    error = ct.WinError(ct.get_last_error())
    error.add_note(operation)
    return error


@dataclass(frozen=True)
class Interface:
    path: str
    attributes: HidAttributes
    caps: HidCaps
    manufacturer: str
    product: str
    output_id_zero: bool


class WindowsHid:
    def __init__(self):
        kernel = ct.WinDLL("kernel32", use_last_error=True)
        hid = ct.WinDLL("hid", use_last_error=True)
        config = ct.WinDLL("cfgmgr32", use_last_error=True)
        ptr = ct.c_void_p
        uint = wt.DWORD
        self.create_file = bind(kernel, "CreateFileW", wt.HANDLE, wt.LPCWSTR,
                                uint, uint, ptr, uint, uint, wt.HANDLE)
        self.close_handle = bind(kernel, "CloseHandle", wt.BOOL, wt.HANDLE)
        self.hid_guid = bind(hid, "HidD_GetHidGuid", None, ptr)
        self.list_size = bind(config, "CM_Get_Device_Interface_List_SizeW", uint,
                              ct.POINTER(uint), ptr, wt.LPCWSTR, uint)
        self.list_interfaces = bind(config, "CM_Get_Device_Interface_ListW", uint,
                                    ptr, wt.LPCWSTR, wt.LPWSTR, uint, uint)
        self.attributes = bind(hid, "HidD_GetAttributes", ct.c_ubyte, wt.HANDLE,
                               ct.POINTER(HidAttributes))
        self.get_preparsed = bind(hid, "HidD_GetPreparsedData", ct.c_ubyte,
                                  wt.HANDLE, ct.POINTER(ptr))
        self.free_preparsed = bind(hid, "HidD_FreePreparsedData", ct.c_ubyte, ptr)
        self.get_caps = bind(hid, "HidP_GetCaps", ct.c_long, ptr, ct.POINTER(HidCaps))
        self.initialize_report = bind(hid, "HidP_InitializeReportForID", ct.c_long,
                                      ct.c_int, ct.c_ubyte, ptr, ptr, uint)
        self.get_manufacturer = bind(hid, "HidD_GetManufacturerString", ct.c_ubyte,
                                     wt.HANDLE, ptr, uint)
        self.get_product = bind(hid, "HidD_GetProductString", ct.c_ubyte,
                                wt.HANDLE, ptr, uint)
        self.set_output = bind(hid, "HidD_SetOutputReport", ct.c_ubyte,
                               wt.HANDLE, ptr, uint)

    def paths(self):
        guid = (wt.DWORD * 4)()
        self.hid_guid(ct.byref(guid))
        # CR_BUFFER_SMALL if an interface appears between the two calls.
        for _ in range(3):
            size = wt.DWORD()
            status = self.list_size(ct.byref(size), ct.byref(guid), None, 0)
            if status:
                raise RuntimeError(f"CM_Get_Device_Interface_List_SizeW: 0x{status:02X}")
            buffer = ct.create_unicode_buffer(size.value)
            status = self.list_interfaces(ct.byref(guid), None, buffer, size, 0)
            if status == 0:
                return [path for path in buffer[:].split("\0") if DEVICE_PATH.search(path)]
            if status != 0x1A:
                break
        raise RuntimeError(f"CM_Get_Device_Interface_ListW: 0x{status:02X}")

    @contextmanager
    def open(self, path, *, access=0, share=3):
        handle = self.create_file(path, access, share, None, 3, 0, None)
        if handle == INVALID_HANDLE:
            raise win_error(f"CreateFileW ({path})")
        try:
            yield handle
        finally:
            self.close_handle(handle)

    def inspect(self, path):
        with self.open(path) as handle:
            attributes = HidAttributes(ct.sizeof(HidAttributes))
            if not self.attributes(handle, ct.byref(attributes)):
                raise win_error("HidD_GetAttributes")
            preparsed = ct.c_void_p()
            if not self.get_preparsed(handle, ct.byref(preparsed)):
                raise win_error("HidD_GetPreparsedData")
            try:
                caps = HidCaps()
                status = self.get_caps(preparsed, ct.byref(caps))
                if status != HID_SUCCESS:
                    raise RuntimeError(f"HidP_GetCaps: 0x{status & 0xFFFFFFFF:08X}")
                output_id_zero = False
                if caps.output_length:
                    report = ct.create_string_buffer(caps.output_length)
                    status = self.initialize_report(1, 0, preparsed, report, len(report))
                    output_id_zero = status == HID_SUCCESS
            finally:
                self.free_preparsed(preparsed)

            def string(function):
                buffer = ct.create_unicode_buffer(126)
                return buffer.value if function(handle, buffer, ct.sizeof(buffer)) else ""

            return Interface(path, attributes, caps, string(self.get_manufacturer),
                             string(self.get_product), output_id_zero)

    def command_interface(self, path=None):
        candidates = []
        for current in self.paths():
            if not MI_01.search(current) or (path and current.casefold() != path.casefold()):
                continue
            interface = self.inspect(current)
            if (interface.attributes.vendor == VENDOR_ID
                    and interface.attributes.product in PRODUCT_IDS
                    and (interface.attributes.product == 0x0002
                         or interface.product.casefold().replace("-", "").strip() == "ibuddy")
                    and interface.caps.output_length == len(HEADER) + 1
                    and interface.output_id_zero):
                candidates.append(interface)
        if len(candidates) != 1:
            raise RuntimeError(
                f"Se encontraron {len(candidates)} interfaces MI_01 compatibles. "
                "Usá diagnostico y, si hay varias, elegí una con --dispositivo."
            )
        return candidates[0]

    def send(self, handle, command):
        report = ct.create_string_buffer(HEADER + bytes([command]), len(HEADER) + 1)
        if not self.set_output(handle, report, len(report)):
            raise win_error(f"HidD_SetOutputReport (comando 0x{command:02X})")
