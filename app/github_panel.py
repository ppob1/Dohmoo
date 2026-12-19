"""Local project card. Only explicit clicks open the browser."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QApplication, QPushButton

URL='https://github.com/ppob1/Dohmoo'
def add_project(layout,qr):
    title=QLabel('哆沐已开源  ·  MIT')
    title.setStyleSheet('font-size:14px;font-weight:600;color:#edfaff;margin-top:12px')
    title.setAlignment(Qt.AlignCenter)
    layout.addWidget(title)
    image=QLabel()
    image.setPixmap(QPixmap(str(qr)).scaled(148,148,Qt.KeepAspectRatio,Qt.FastTransformation))
    image.setAlignment(Qt.AlignCenter)
    image.setAccessibleName('扫码访问哆沐 GitHub 仓库')
    layout.addWidget(image)
    link=QLabel(f'<a href="{URL}" style="color:#95e9de">github.com/ppob1/Dohmoo</a><br>欢迎下载体验，在 <a href="{URL}/issues" style="color:#95e9de">Issues</a> 提改进意见')
    link.setOpenExternalLinks(True)
    link.setAlignment(Qt.AlignCenter)
    link.setWordWrap(True)
    link.setStyleSheet('font-size:12px;color:#e4f1ff')
    layout.addWidget(link)
    copy=QPushButton('复制项目链接')
    copy.clicked.connect(lambda:QApplication.clipboard().setText(URL))
    layout.addWidget(copy)
