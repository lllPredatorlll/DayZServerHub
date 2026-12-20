"""Native Windows 10/11 DWM frameless window support for zero-flicker resizing & GPU drop shadow."""

from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes
from typing import Tuple

from PySide6.QtWidgets import QWidget

IS_WINDOWS = sys.platform == "win32"

# Win32 constants
GWL_STYLE = -16
WS_CAPTION = 0x00C00000
WS_THICKFRAME = 0x00040000
WS_MINIMIZEBOX = 0x00020000
WS_MAXIMIZEBOX = 0x00010000
WS_SYSMENU = 0x00080000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_FRAMECHANGED = 0x0020

WM_ERASEBKGND = 0x0014
WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084

HTCLIENT = 1
HTLEFT = 10
HTRIGHT = 11
HTTOP = 12
HTTOPLEFT = 13
HTTOPRIGHT = 14
HTBOTTOM = 15
HTBOTTOMLEFT = 16
HTBOTTOMRIGHT = 17

MONITOR_DEFAULTTONEAREST = 0x00000002

DWMWA_USE_IMMERSIVE_DARK_MODE = 20
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWA_BORDER_COLOR = 34
DWMWA_SYSTEMBACKDROP_TYPE = 38
DWMWCP_ROUND = 2
DWMSBT_TRANSIENTWINDOW = 3  # Windows 11 native Acrylic backdrop

WCA_ACCENT_POLICY = 19
ACCENT_ENABLE_ACRYLICBLURBEHIND = 4


if IS_WINDOWS:

    class MARGINS(ctypes.Structure):
        _fields_ = [
            ("cxLeftWidth", ctypes.c_int),
            ("cxRightWidth", ctypes.c_int),
            ("cyTopHeight", ctypes.c_int),
            ("cyBottomHeight", ctypes.c_int),
        ]

    class NCCALCSIZE_PARAMS(ctypes.Structure):
        _fields_ = [
            ("rgrc", wintypes.RECT * 3),
            ("lppos", ctypes.c_void_p),
        ]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    class MSG(ctypes.Structure):
        _fields_ = [
            ("hwnd", wintypes.HWND),
            ("message", wintypes.UINT),
            ("wParam", wintypes.WPARAM),
            ("lParam", wintypes.LPARAM),
            ("time", wintypes.DWORD),
            ("pt", wintypes.POINT),
        ]

    class ACCENT_POLICY(ctypes.Structure):
        _fields_ = [
            ("AccentState", ctypes.c_int),
            ("AccentFlags", ctypes.c_int),
            ("GradientColor", ctypes.c_uint32),
            ("AnimationId", ctypes.c_int),
        ]

    class WINDOWCOMPOSITIONATTRIBDATA(ctypes.Structure):
        _fields_ = [
            ("Attribute", ctypes.c_int),
            ("Data", ctypes.c_void_p),
            ("SizeOfData", ctypes.c_size_t),
        ]

    _user32 = ctypes.windll.user32
    _dwmapi = ctypes.windll.dwmapi
    _SetWindowCompositionAttribute = getattr(_user32, "SetWindowCompositionAttribute", None)

    _GetWindowLongPtrW = getattr(_user32, "GetWindowLongPtrW", _user32.GetWindowLongW)
    _SetWindowLongPtrW = getattr(_user32, "SetWindowLongPtrW", _user32.SetWindowLongW)
    _GetWindowLongPtrW.restype = ctypes.c_ssize_t
    _GetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int]
    _SetWindowLongPtrW.restype = ctypes.c_ssize_t
    _SetWindowLongPtrW.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_ssize_t]

    _user32.IsZoomed.restype = wintypes.BOOL
    _user32.IsZoomed.argtypes = [wintypes.HWND]
    _user32.GetWindowRect.restype = wintypes.BOOL
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.MonitorFromWindow.restype = wintypes.HMONITOR
    _user32.MonitorFromWindow.argtypes = [wintypes.HWND, wintypes.DWORD]
    _user32.GetMonitorInfoW.restype = wintypes.BOOL
    _user32.GetMonitorInfoW.argtypes = [wintypes.HMONITOR, ctypes.POINTER(MONITORINFO)]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        wintypes.UINT,
    ]


def _apply_win10_acrylic_fallback(hwnd: int, abgr_tint: int = 0xCC16120E) -> bool:
    """Fallback dark acrylic blur for Windows 10 / Windows 11 21H2 via SetWindowCompositionAttribute."""
    if not IS_WINDOWS or _SetWindowCompositionAttribute is None:
        return False
    try:
        policy = ACCENT_POLICY()
        policy.AccentState = ACCENT_ENABLE_ACRYLICBLURBEHIND
        policy.AccentFlags = 2  # DrawAllBorders
        policy.GradientColor = abgr_tint
        policy.AnimationId = 0

        data = WINDOWCOMPOSITIONATTRIBDATA()
        data.Attribute = WCA_ACCENT_POLICY
        data.Data = ctypes.addressof(policy)
        data.SizeOfData = ctypes.sizeof(policy)
        return bool(_SetWindowCompositionAttribute(wintypes.HWND(hwnd), ctypes.byref(data)))
    except Exception:
        return False


def apply_native_frameless_style(
    hwnd: int, border_color_bgr: int = 0x00463A32, enable_acrylic: bool = True
) -> bool:
    """Attach native Win32 resize frame, GPU DWM shadow, rounded corners & dark acrylic backdrop."""
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        style = _GetWindowLongPtrW(hwnd, GWL_STYLE)
        new_style = style | WS_THICKFRAME | WS_CAPTION | WS_MAXIMIZEBOX | WS_MINIMIZEBOX | WS_SYSMENU
        _SetWindowLongPtrW(hwnd, GWL_STYLE, new_style)

        # Extend DWM glass into full client area when acrylic is enabled, else 1px drop-shadow margin
        margins = MARGINS(-1, -1, -1, -1) if enable_acrylic else MARGINS(0, 0, 0, 1)
        _dwmapi.DwmExtendFrameIntoClientArea(wintypes.HWND(hwnd), ctypes.byref(margins))

        # Windows 11 dark mode, rounded corners, and subtle frosted glass border color
        dark = ctypes.c_int(1)
        _dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), DWMWA_USE_IMMERSIVE_DARK_MODE, ctypes.byref(dark), ctypes.sizeof(dark)
        )
        corner = ctypes.c_int(DWMWCP_ROUND)
        _dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd),
            DWMWA_WINDOW_CORNER_PREFERENCE,
            ctypes.byref(corner),
            ctypes.sizeof(corner),
        )
        border = ctypes.c_uint(border_color_bgr)
        _dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(hwnd), DWMWA_BORDER_COLOR, ctypes.byref(border), ctypes.sizeof(border)
        )

        if enable_acrylic:
            backdrop = ctypes.c_int(DWMSBT_TRANSIENTWINDOW)
            hr = _dwmapi.DwmSetWindowAttribute(
                wintypes.HWND(hwnd),
                DWMWA_SYSTEMBACKDROP_TYPE,
                ctypes.byref(backdrop),
                ctypes.sizeof(backdrop),
            )
            if hr != 0:
                _apply_win10_acrylic_fallback(hwnd)

        _user32.SetWindowPos(
            wintypes.HWND(hwnd),
            None,
            0,
            0,
            0,
            0,
            SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
        )
        return True
    except Exception:
        return False


def _signed_loword(val: int) -> int:
    v = val & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


def _signed_hiword(val: int) -> int:
    v = (val >> 16) & 0xFFFF
    return v - 0x10000 if v >= 0x8000 else v


def handle_win_native_event(
    widget: QWidget, event_type, message, resize_margin: int = 8
) -> Tuple[bool, int]:
    """Handle WM_ERASEBKGND, WM_NCCALCSIZE & WM_NCHITTEST for flicker-free native Win32 resize."""
    if not IS_WINDOWS:
        return False, 0
    if event_type not in (b"windows_generic_MSG", "windows_generic_MSG"):
        return False, 0
    try:
        msg = MSG.from_address(int(message))
    except Exception:
        return False, 0

    m = msg.message
    hwnd = msg.hwnd

    # 1. Suppress GDI background erase to eliminate all flicker during horizontal/vertical shrink
    if m == WM_ERASEBKGND:
        return True, 1

    # 2. Remove standard Windows title bar while keeping full native DWM resize & Aero Snap
    if m == WM_NCCALCSIZE:
        if msg.wParam:
            if _user32.IsZoomed(hwnd):
                params = NCCALCSIZE_PARAMS.from_address(msg.lParam)
                mon = _user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
                if mon:
                    mi = MONITORINFO()
                    mi.cbSize = ctypes.sizeof(MONITORINFO)
                    if _user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
                        params.rgrc[0].left = mi.rcWork.left
                        params.rgrc[0].top = mi.rcWork.top
                        params.rgrc[0].right = mi.rcWork.right
                        params.rgrc[0].bottom = mi.rcWork.bottom
            return True, 0
        return True, 0

    # 3. Native 8-direction border hit-testing for buttery-smooth zero-flicker resizing
    if m == WM_NCHITTEST:
        if _user32.IsZoomed(hwnd):
            return False, 0

        rect = wintypes.RECT()
        if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
            return False, 0

        x = _signed_loword(msg.lParam)
        y = _signed_hiword(msg.lParam)
        dpr = max(1.0, float(widget.devicePixelRatioF()))
        bw = max(6, int(round(resize_margin * dpr)))

        left = x < rect.left + bw
        right = x >= rect.right - bw
        top = y < rect.top + bw
        bottom = y >= rect.bottom - bw

        if top and left:
            return True, HTTOPLEFT
        if top and right:
            return True, HTTOPRIGHT
        if bottom and left:
            return True, HTBOTTOMLEFT
        if bottom and right:
            return True, HTBOTTOMRIGHT
        if left:
            return True, HTLEFT
        if right:
            return True, HTRIGHT
        if top:
            return True, HTTOP
        if bottom:
            return True, HTBOTTOM

    return False, 0
