import flet as ft


def main(page: ft.Page):
    page.title = "Draggable Divider example"

    def move_divider(e: ft.DragUpdateEvent):
        if e.local_delta is not None and e.local_delta.y is not None:
            c.height = c.height + e.local_delta.y
            c.update()

    c = ft.Container(
        bgcolor=ft.Colors.AMBER,
        alignment=ft.Alignment.CENTER,
        height=100,
        # expand=1,
    )

    page.add(
        ft.Column(
            [
                c,
                ft.GestureDetector(content=ft.Divider(), on_pan_update=move_divider),
                ft.Container(
                    bgcolor=ft.Colors.PINK, alignment=ft.Alignment.CENTER, expand=1
                ),
            ],
            spacing=0,
            width=400,
            height=400,
        )
    )


ft.app(target=main)
