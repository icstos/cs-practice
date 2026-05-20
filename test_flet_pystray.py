import threading
from pathlib import Path

import flet as ft
import pystray
from PIL import Image

LOGO_PATH = Path(__file__).parent / "logo.ico"
now_page: ft.Page | None = None


def hide_to_tray():
    """隐藏窗口与任务栏，仅保留系统托盘。"""
    tray_icon.visible = True
    now_page.window.skip_task_bar = True
    now_page.window.visible = False
    now_page.update()


def exit_app(icon, _item):
    icon.stop()
    if now_page:

        async def quit_app():
            now_page.window.prevent_close = False
            now_page.window.on_event = None
            await now_page.window.destroy()

        now_page.run_task(quit_app)


def show_window(icon, _item):
    icon.visible = False
    if now_page:

        async def restore():
            now_page.window.skip_task_bar = False
            now_page.window.visible = True
            await now_page.window.to_front()
            now_page.update()

        now_page.run_task(restore)


tray_icon = pystray.Icon(
    name="Flet counter",
    icon=Image.open(LOGO_PATH),
    title="Flet counter",
    menu=pystray.Menu(
        pystray.MenuItem("打开窗口", show_window, default=True),
        pystray.MenuItem("退出程序", exit_app),
    ),
    visible=False,
)


def on_window_event(e: ft.WindowEvent):
    if e.type == ft.WindowEventType.CLOSE:
        hide_to_tray()
    elif e.type == ft.WindowEventType.MINIMIZE:
        tray_icon.visible = True
        now_page.window.skip_task_bar = True
        now_page.update()
    elif e.type == ft.WindowEventType.RESTORE:
        tray_icon.visible = False
        now_page.window.skip_task_bar = False
        now_page.update()


def main(page: ft.Page):
    global now_page
    now_page = page
    page.title = "Flet counter example"
    page.vertical_alignment = ft.MainAxisAlignment.CENTER
    page.window.prevent_close = True
    page.window.on_event = on_window_event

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


if __name__ == "__main__":
    threading.Thread(target=tray_icon.run, daemon=True).start()
    ft.run(main)
