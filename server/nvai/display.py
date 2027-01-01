"""Grafikkarten, die gerade wirklich im Rechner stecken (Windows, seit 1.9.15; GitHub-Issue #10).

Bis 1.9.14 las gpu.py alle Einträge der Registry-Klasse „Display“. Windows lässt den Eintrag einer ausgebauten Karte dort
stehen: Nach dem Wechsel von einer Radeon RX 7900 XT auf eine Intel Arc Pro B70 meldete NVAI-open weiter die Radeon, und
auch eine Neuinstallation änderte das nicht. Hier fragt NVAI-open den Konfigurationsmanager (cfgmgr32) nach den
vorhandenen Geräten der Klasse und liest nur deren Treiberdaten. Der echte Grafikspeicher steht dort in qwMemorySize, WMI
meldet höchstens 4 GB. Antwortet der Konfigurationsmanager nicht, gelten wie bisher alle Einträge.

Der Hersteller kommt aus der PCI-Kennung: So ist auch eine frisch eingebaute Karte erkannt, für die Windows noch den
eigenen Basistreiber nutzt (usable = False, missing_driver = True).
"""
from __future__ import annotations

import re
import sys
from typing import Any

CLASS_GUID = "{4d36e968-e325-11ce-bfc1-08002be10318}"
CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class" + "\\" + CLASS_GUID
ENUM_KEY = r"SYSTEM\CurrentControlSet\Enum"
PCI_VENDORS = {"10DE": "nvidia", "1002": "amd", "1022": "amd", "8086": "intel"}
VENDOR_NAMES = {"nvidia": "NVIDIA", "amd": "AMD", "intel": "Intel"}

_FILTER_PRESENT = 0x100  # CM_GETIDLIST_FILTER_PRESENT
_FILTER_CLASS = 0x200    # CM_GETIDLIST_FILTER_CLASS
_DN_STARTED = 0x8


def _instances() -> list[str] | None:
    """Gerätekennungen der vorhandenen Grafikkarten („PCI\\VEN_8086&DEV_…“), None ohne Antwort von Windows."""
    if sys.platform != "win32":
        return None
    try:
        import ctypes
        cfg = ctypes.WinDLL("cfgmgr32")
        flags = _FILTER_CLASS | _FILTER_PRESENT
        size = ctypes.c_ulong(0)
        if cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(size), ctypes.c_wchar_p(CLASS_GUID), flags):
            return None
        buf = ctypes.create_unicode_buffer(max(size.value, 2))
        if cfg.CM_Get_Device_ID_ListW(ctypes.c_wchar_p(CLASS_GUID), buf, len(buf), flags):
            return None
        return [s for s in buf[:].split("\0") if s]
    except (OSError, AttributeError):
        return None


def _started(instance: str) -> bool:
    """Läuft das Gerät? Eine im Geräte-Manager abgeschaltete Karte ist vorhanden, rechnet aber nicht."""
    try:
        import ctypes
        cfg = ctypes.WinDLL("cfgmgr32")
        node, status, problem = ctypes.c_ulong(0), ctypes.c_ulong(0), ctypes.c_ulong(0)
        if cfg.CM_Locate_DevNodeW(ctypes.byref(node), ctypes.c_wchar_p(instance), 0):
            return False
        if cfg.CM_Get_DevNode_Status(ctypes.byref(status), ctypes.byref(problem), node, 0):
            return True
        return bool(status.value & _DN_STARTED)
    except (OSError, AttributeError):
        return True


def _values(path: str, names: tuple[str, ...]) -> dict[str, Any]:
    import winreg
    out: dict[str, Any] = {}
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            for name in names:
                try:
                    out[name] = winreg.QueryValueEx(key, name)[0]
                except OSError:
                    pass
    except OSError:
        pass
    return out


_DRIVER_VALUES = ("ProviderName", "DriverDesc", "DriverVersion", "HardwareInformation.qwMemorySize", "MatchingDeviceId")


def _adapter(class_sub: str, instance: str, started: bool) -> dict[str, Any]:
    """Treiberdaten eines Eintrags der Klasse („0000“, „0001“ …) samt Hersteller nach der PCI-Kennung."""
    v = _values(f"{CLASS_KEY}\\{class_sub}", _DRIVER_VALUES) if class_sub else {}
    name, provider = str(v.get("DriverDesc") or ""), str(v.get("ProviderName") or "")
    mem = v.get("HardwareInformation.qwMemorySize")
    if isinstance(mem, bytes):
        mem = int.from_bytes(mem[:8], "little")
    total_mb = int(mem) // (1024 * 1024) if isinstance(mem, int) and mem > 0 else 0
    pci = re.search(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})", (instance or str(v.get("MatchingDeviceId") or "")).upper())
    vendor = PCI_VENDORS.get(pci.group(1)) if pci else None
    if vendor is None:
        # ohne PCI-Kennung (Rückfall auf die Registry) wie bis 1.9.14 nach den Namen
        text = f"{provider} {name}"
        vendor = ("amd" if "Advanced Micro Devices" in provider or "AMD" in provider or "Radeon" in name
                  else "nvidia" if "NVIDIA" in text else "intel" if "Intel" in text else None)
    missing = vendor is not None and provider.lower().startswith("microsoft")
    if missing or not name:
        name = f"{VENDOR_NAMES.get(vendor or '', '')} ({pci.group(1)}:{pci.group(2)})".strip() if pci else name
    return {"key": class_sub, "instance": instance, "name": name, "vendor": vendor,
            "driver": None if missing else (str(v.get("DriverVersion") or "") or None),
            "vram_total_mb": 0 if missing else total_mb, "missing_driver": missing,
            "usable": bool(started and vendor and not missing)}


def _dxgi() -> list[dict[str, Any]]:
    """Karten aus DXGI: pci (Hersteller, Gerät), name, video_mb (eigener Speicher), luid (Schlüssel der Leistungszähler)."""
    if sys.platform != "win32":
        return []
    try:
        import ctypes

        class Desc(ctypes.Structure):  # DXGI_ADAPTER_DESC1
            _fields_ = [("description", ctypes.c_wchar * 128), ("vendor", ctypes.c_uint), ("device", ctypes.c_uint),
                        ("subsys", ctypes.c_uint), ("revision", ctypes.c_uint), ("video_memory", ctypes.c_size_t),
                        ("system_memory", ctypes.c_size_t), ("shared_memory", ctypes.c_size_t),
                        ("luid_low", ctypes.c_uint), ("luid_high", ctypes.c_int), ("flags", ctypes.c_uint)]

        def method(obj: Any, slot: int, *types: Any) -> Any:  # Eintrag der COM-Tabelle
            table = ctypes.cast(obj, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
            return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *types)(table[slot])

        iid = (ctypes.c_ubyte * 16)(0x78, 0xAE, 0x0A, 0x77, 0x6F, 0xF2, 0xBA, 0x4D,
                                    0xA8, 0x29, 0x25, 0x3C, 0x83, 0xD1, 0xB3, 0x87)  # IDXGIFactory1
        factory = ctypes.c_void_p()
        if ctypes.WinDLL("dxgi").CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) or not factory:
            return []
        out: list[dict[str, Any]] = []
        try:
            for i in range(16):
                adapter = ctypes.c_void_p()
                if method(factory, 12, ctypes.c_uint, ctypes.c_void_p)(factory, i, ctypes.byref(adapter)):  # EnumAdapters1
                    break
                desc = Desc()
                if not method(adapter, 10, ctypes.c_void_p)(adapter, ctypes.byref(desc)):  # GetDesc1
                    out.append({"pci": (f"{desc.vendor:04X}", f"{desc.device:04X}"), "name": desc.description,
                                "video_mb": desc.video_memory // (1024 * 1024),
                                "luid": f"0x{desc.luid_high & 0xFFFFFFFF:08x}_0x{desc.luid_low:08x}"})
                method(adapter, 2)(adapter)  # Release
        finally:
            method(factory, 2)(factory)
        return out
    except (OSError, AttributeError, ValueError):
        return []


def _dxgi_memory() -> dict[tuple[str, str], int]:
    """Eigener Grafikspeicher in MB je (Hersteller, Gerät) aus DXGI. Nur gefragt, wenn der Treiber in der Registry keine
    Größe nennt: Auf Intel Arc ist ungeprüft, ob qwMemorySize dort steht, und ohne Speicher gibt es keine Empfehlung."""
    return {c["pci"]: c["video_mb"] for c in _dxgi()}


def _counter(path: str) -> list[tuple[str, int]]:
    """Ein Windows-Leistungszähler je Instanz (Name, Wert), über pdh.dll ohne PowerShell: rund 1 ms statt 2 s."""
    if sys.platform != "win32":
        return []
    try:
        import ctypes
        from ctypes import wintypes

        class Item(ctypes.Structure):  # PDH_FMT_COUNTERVALUE_ITEM_W mit largeValue
            _fields_ = [("name", ctypes.c_wchar_p), ("status", wintypes.DWORD), ("value", ctypes.c_longlong)]

        pdh = ctypes.WinDLL("pdh")
        query, counter = ctypes.c_void_p(), ctypes.c_void_p()
        if pdh.PdhOpenQueryW(None, None, ctypes.byref(query)):
            return []
        try:
            if (pdh.PdhAddEnglishCounterW(query, ctypes.c_wchar_p(path), None, ctypes.byref(counter))
                    or pdh.PdhCollectQueryData(query)):
                return []
            size, count = wintypes.DWORD(0), wintypes.DWORD(0)
            large = 0x400  # PDH_FMT_LARGE
            pdh.PdhGetFormattedCounterArrayW(counter, large, ctypes.byref(size), ctypes.byref(count), None)
            if not size.value:
                return []
            buf = ctypes.create_string_buffer(size.value)
            if pdh.PdhGetFormattedCounterArrayW(counter, large, ctypes.byref(size), ctypes.byref(count), buf):
                return []
            items = ctypes.cast(buf, ctypes.POINTER(Item))[:count.value]
            return [((item.name or "").lower(), int(item.value)) for item in items]
        finally:
            pdh.PdhCloseQuery(query)
    except (OSError, AttributeError, ValueError):
        return []


def _born(pid: int) -> int | None:
    """Startzeit eines Prozesses in 100-ns-Schritten; None, wenn es ihn nicht gibt oder Windows sie nicht nennt."""
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32")
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.GetProcessTimes.argtypes = [wintypes.HANDLE] + [ctypes.POINTER(wintypes.FILETIME)] * 4
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return None
    try:
        times = [wintypes.FILETIME() for _ in range(4)]
        if not kernel.GetProcessTimes(handle, *(ctypes.byref(x) for x in times)):
            return None
        return (times[0].dwHighDateTime << 32) | times[0].dwLowDateTime
    finally:
        kernel.CloseHandle(handle)


def family(root: int) -> set[int]:
    """root und alle Prozesse, die von ihm abstammen (ComfyUI, Worker, sd.cpp …), aus der Prozessliste von Windows.
    Die Elternnummer allein genügt nicht: Windows vergibt Nummern neu und lässt sie bei verwaisten Prozessen stehen. Wer
    älter ist als sein angeblicher Elternprozess, gehört also zu einem früheren mit derselben Nummer (seit 1.16.0)."""
    if sys.platform != "win32":
        return {root}
    try:
        import ctypes
        from ctypes import wintypes

        class Entry(ctypes.Structure):  # PROCESSENTRY32W
            _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                        ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                        ("parent", wintypes.DWORD), ("priority", ctypes.c_long), ("flags", wintypes.DWORD),
                        ("exe", ctypes.c_wchar * 260)]

        kernel = ctypes.WinDLL("kernel32")
        kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
        kernel.Process32FirstW.argtypes = kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        snap = kernel.CreateToolhelp32Snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
        if not snap or snap == ctypes.c_void_p(-1).value:
            return {root}
        children: dict[int, list[int]] = {}
        try:
            entry = Entry()
            entry.size = ctypes.sizeof(Entry)
            more = kernel.Process32FirstW(snap, ctypes.byref(entry))
            while more:
                children.setdefault(entry.parent, []).append(entry.pid)
                more = kernel.Process32NextW(snap, ctypes.byref(entry))
        finally:
            kernel.CloseHandle(snap)
        found, todo = {root: _born(root)}, [root]
        while todo:
            pid = todo.pop()
            for child in children.get(pid, []):
                born, parent = (None, None) if child in found else (_born(child), found[pid])
                if born is not None and parent is not None and born >= parent:
                    found[child] = born
                    todo.append(child)
        return set(found)
    except (OSError, AttributeError, ValueError):
        return {root}


def memory_used_mb(instance: str = "", name: str = "", without: int | None = None) -> int | None:
    """Belegter eigener Speicher einer Karte in MB, alle Programme zusammen (der Wert aus dem Task-Manager); None, wenn
    Windows ihn nicht nennt. without = Prozessnummer: ohne diesen Prozess und alles, was von ihm abstammt. Gesucht nach der
    PCI-Kennung (instance, „PCI\\VEN_8086&DEV_…“), sonst nach dem Namen; zwei gleiche Karten lassen sich so nicht
    unterscheiden, dann None. Kein Zwischenspeicher, der Wert ändert sich ständig."""
    cards = [c for c in _dxgi() if c["video_mb"] > 256]  # ohne Microsofts Basisadapter
    pci = re.search(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})", (instance or "").upper())
    if pci:
        cards = [c for c in cards if c["pci"] == pci.groups()]
    else:
        cards = [c for c in cards if name and c["name"].strip() == name.strip()]
    luids = {c["luid"] for c in cards}
    if len(luids) != 1:
        return None
    luid, total = next(iter(luids)), cards[0]["video_mb"]
    # Instanznamen: „luid_0x00000000_0x0000d817_phys_0“, je Prozess „pid_4416_luid_0x00000000_0x0000d817_phys_0“
    used = [v for n, v in _counter(r"\GPU Adapter Memory(*)\Dedicated Usage") if n.startswith(f"luid_{luid}")]
    if not used:
        return None
    mb = sum(used) / (1024 * 1024)
    if without is not None:
        own = family(without)
        for n, v in _counter(r"\GPU Process Memory(*)\Dedicated Usage"):
            m = re.match(r"pid_(\d+)_luid_(0x[0-9a-f]+_0x[0-9a-f]+)", n)
            if m and m.group(2) == luid and int(m.group(1)) in own and v / (1024 * 1024) <= total:
                mb -= v / (1024 * 1024)
    return max(0, round(mb))


def _present() -> list[dict[str, Any]] | None:
    instances = _instances()
    if instances is None:
        return None
    out = []
    for instance in instances:
        driver = str(_values(f"{ENUM_KEY}\\{instance}", ("Driver",)).get("Driver") or "")
        sub = driver.rsplit("\\", 1)[-1] if driver.lower().startswith(CLASS_GUID) else ""
        out.append(_adapter(sub, instance, _started(instance)))
    if any(a["usable"] and not a["vram_total_mb"] for a in out):
        memory = _dxgi_memory()
        for a in out:
            pci = re.search(r"VEN_([0-9A-F]{4})&DEV_([0-9A-F]{4})", a["instance"].upper())
            if a["usable"] and not a["vram_total_mb"] and pci:
                a["vram_total_mb"] = memory.get((pci.group(1), pci.group(2)), 0)
    return sorted(out, key=lambda a: a["key"] or "9999")


def _registered() -> list[dict[str, Any]]:
    """Alle Einträge der Klasse, auch die ausgebauter Karten (Rückfall)."""
    if sys.platform != "win32":
        return []
    import winreg
    subs = []
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, CLASS_KEY) as root:
            i = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, i)
                except OSError:
                    break
                i += 1
                if sub.isdigit():
                    subs.append(sub)
    except OSError:
        return []
    return [_adapter(sub, "", True) for sub in sorted(subs)]


def adapters() -> list[dict[str, Any]]:
    """Grafikkarten in diesem Rechner in der Reihenfolge der Treibereinträge: key, name, vendor (nvidia, amd, intel oder
    None bei virtuellen Anzeigen), driver, vram_total_mb, usable, missing_driver."""
    found = _present()
    return _registered() if found is None else found
