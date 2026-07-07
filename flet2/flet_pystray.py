import sys
import threading
from pathlib import Path

import flet as ft
import pystray
from pystray._base import Icon, Menu, MenuItem
from PIL import Image

LOGO_PATH = Path(__file__).parent / "logo.ico"
APP_NAME = "Flet Counter"
APP_VERSION = "1.0"

now_page: ft.Page | None = None
# 仅托盘模式：主窗口已隐藏；与 tray_icon.visible（托盘图标是否显示）分开
_tray_only_mode = False


def _try_enable_windows_dark_context_menu() -> None:
    """尽量让 Windows 右键菜单跟随系统深色主题（仅 Win32）。"""
    if sys.platform != "win32":
        return
    try:
        import ctypes

        uxtheme = ctypes.windll.uxtheme
        if hasattr(uxtheme, "SetPreferredAppMode"):
            uxtheme.SetPreferredAppMode(1)  # ForceDark
        else:
            uxtheme[135](1)  # AllowDarkModeForApp，旧版 Windows 10
    except (AttributeError, OSError):
        pass


def _refresh_tray_menu() -> None:
    tray_icon.update_menu()


def _is_tray_only(_item=None) -> bool:
    """主窗口是否已隐藏（仅托盘运行）。"""
    return _tray_only_mode


def _menu_title(_item=None) -> str:
    return f"  {APP_NAME}  "


def _menu_status(_item=None) -> str:
    return "  状态：后台运行（托盘）  " if _tray_only_mode else "  状态：窗口已打开  "


def _menu_show_label(_item=None) -> str:
    return "  显示主窗口  "


def hide_to_tray() -> None:
    """隐藏窗口与任务栏，托盘图标保持显示。"""
    global _tray_only_mode
    _tray_only_mode = True
    tray_icon.visible = True
    if now_page is not None:
        now_page.window.skip_task_bar = True
        now_page.window.visible = False
        now_page.update()
    _refresh_tray_menu()


def hide_from_menu(icon, _item: pystray.MenuItem) -> None:
    hide_to_tray()


def exit_app(icon, _item: pystray.MenuItem) -> None:
    icon.stop()
    if now_page:

        async def quit_app():
            if now_page is None:
                return
            now_page.window.prevent_close = False
            now_page.window.on_event = None
            await now_page.window.destroy()

        now_page.run_task(quit_app)


def show_window(icon: Icon, _item: MenuItem) -> None:
    if not _tray_only_mode:
        return
    if now_page:

        async def restore():
            global _tray_only_mode
            _tray_only_mode = False
            tray_icon.visible = True
            now_page.window.skip_task_bar = False
            now_page.window.visible = True
            await now_page.window.to_front()
            now_page.update()
            _refresh_tray_menu()

        now_page.run_task(restore)


def build_tray_menu() -> pystray.Menu:
    return pystray.Menu(
        pystray.MenuItem(_menu_title, None, enabled=False),
        pystray.MenuItem(_menu_status, None, enabled=False),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            _menu_show_label, show_window, default=True, enabled=_is_tray_only
        ),
        pystray.MenuItem(
            "  隐藏到托盘  ", hide_from_menu, visible=lambda _: not _tray_only_mode
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem(
            "  运行模式  ",
            pystray.Menu(
                pystray.MenuItem(
                    "  托盘后台  ",
                    None,
                    enabled=False,
                    checked=_is_tray_only,
                    radio=True,
                ),
                pystray.MenuItem(
                    "  窗口前台  ",
                    None,
                    enabled=False,
                    checked=lambda _: not _tray_only_mode,
                    radio=True,
                ),
            ),
        ),
        pystray.MenuItem(
            "  关于  ",
            pystray.Menu(
                pystray.MenuItem(_menu_title, None, enabled=False),
                pystray.MenuItem(
                    lambda _: f"  版本 {APP_VERSION}  ", None, enabled=False
                ),
            ),
        ),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("  退出程序  ", exit_app),
    )


def on_window_event(e: ft.WindowEvent) -> None:
    global _tray_only_mode
    if e.type == ft.WindowEventType.CLOSE:
        hide_to_tray()
    elif e.type == ft.WindowEventType.MINIMIZE:
        tray_icon.visible = True
        now_page.window.skip_task_bar = True
        now_page.update()
        _refresh_tray_menu()
    elif e.type == ft.WindowEventType.RESTORE:
        _tray_only_mode = False
        tray_icon.visible = True
        now_page.window.skip_task_bar = False
        now_page.update()
        _refresh_tray_menu()


def main(page: ft.Page) -> None:
    global now_page
    now_page = page
    page.title = "Flet counter example"
    page.vertical_alignment = ft.MainAxisAlignment.CENTER
    page.window.prevent_close = True
    page.window.on_event = on_window_event
    tray_icon.visible = True

    input = ft.TextField(value="0", text_align=ft.TextAlign.RIGHT, width=100)

    def minus_click(e):
        input.value = str(int(input.value) - 1)
        page.update()

    def plus_click(e):
        input.value = str(int(input.value) + 1)
        page.update()

    page.add(
        ft.Row(
            alignment=ft.MainAxisAlignment.CENTER,
            controls=[
                ft.IconButton(ft.Icons.REMOVE, on_click=minus_click),
                input,
                ft.IconButton(ft.Icons.ADD, on_click=plus_click),
            ],
        )
    )


_try_enable_windows_dark_context_menu()
tray_icon = pystray.Icon(
    name=APP_NAME,
    icon=Image.open(LOGO_PATH),
    title=f"{APP_NAME} — 右键打开菜单",
    menu=build_tray_menu(),
    visible=True,
)

if __name__ == "__main__":
    threading.Thread(target=tray_icon.run, daemon=True).start()
    ft.run(main)
