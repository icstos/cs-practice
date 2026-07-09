import flet as ft
import threading
import time

import cv2
import base64

cap = cv2.VideoCapture(0)


def main(page: ft.Page):
    page.title = "fletCam"

    def update_images():
        while cap.isOpened():
            ret, frame = cap.read()
            if ret:
                jpg_img = cv2.imencode(".jpg", frame)
                b64_string = base64.b64encode(jpg_img[1]).decode("utf-8")
                image_box.src = b64_string
                image_box.update()
                page.update()
            else:
                break
            time.sleep(1 / 115)

    b64_string = None
    image_box = ft.Image(src=b64_string, width=500, height=500)
    video_container = ft.Container(
        image_box, alignment=ft.Alignment.CENTER, expand=True
    )
    page.add(ft.Row([video_container]))

    update_image_thread = threading.Thread(target=update_images)
    update_image_thread.daemon = True
    update_image_thread.start()

    page.update()


ft.app(target=main)
