import flet as ft


# def main(page: ft.Page):
#     lv = ft.ListView(expand=True, spacing=10)
#     for i in range(5000):
#         lv.controls.append(ft.Text(f"Line {i}"))
#     page.add(lv)


# 添加批处理
def main(page: ft.Page):

    # add ListView to a page first
    lv = ft.ListView(expand=1, spacing=10, item_extent=50)
    page.add(lv)

    for i in range(5100):
        lv.controls.append(ft.Text(f"Line {i}"))
        # send page to a page
        if i % 500 == 0:
            page.update()
    # send the rest to a page
    page.update()


ft.run(main, view=ft.AppView.WEB_BROWSER)
