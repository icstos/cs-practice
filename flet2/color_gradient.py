import flet as ft
import math


def main(page: ft.Page):
    page.window.width = 300.0
    page.window.height = 1039.0
    page.window.top = 0
    page.window.left = 1627.0

    page.horizontal_alignment = ft.CrossAxisAlignment.CENTER
    page.spacing = 50

    # para dicas de gradient - hypercolor.dev | uigradients.com

    elementos = [
        ft.Container(
            expand=True,
            gradient=ft.LinearGradient(
                colors=[ft.Colors.CYAN, ft.Colors.AMBER, ft.Colors.PURPLE],
                begin=ft.Alignment.TOP_CENTER,
                end=ft.Alignment.BOTTOM_CENTER,
                stops=[0, 0.3, 1],
                rotation=math.radians(45),
            ),
        ),
        ft.Container(
            expand=True,
            gradient=ft.RadialGradient(
                colors=[
                    ft.Colors.AMBER,
                    ft.Colors.ORANGE,
                    ft.Colors.DEEP_ORANGE,
                    ft.Colors.RED,
                ],
                stops=[0, 0.4, 0.8, 1],
                center=ft.Alignment(0.5, 0.5),
                radius=1,
            ),
        ),
        ft.Container(
            expand=True,
            gradient=ft.SweepGradient(
                colors=[ft.Colors.AMBER, ft.Colors.BLACK, ft.Colors.RED],
                stops=[0, 0.5, 1],
                center=ft.Alignment(0, 0.7),
                rotation=math.radians(90),
            ),
        ),
    ]

    page.add(*elementos)


ft.app(target=main, assets_dir="assets")
