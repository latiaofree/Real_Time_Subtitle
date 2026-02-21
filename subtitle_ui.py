import sys
from PySide6.QtWidgets import QApplication, QWidget, QVBoxLayout, QLabel, QGraphicsDropShadowEffect
from PySide6.QtCore import Qt, Signal, Slot
from PySide6.QtGui import QFont, QColor

class SubtitleWindow(QWidget):
    # 定义信号用于线程安全的 UI 更新
    # 当非主线程（如翻译线程）获取到结果时，可发射此信号
    update_signal = Signal(str, str)

    def __init__(self):
        super().__init__()
        self.init_ui()
        # 将信号连接到具体刷新 UI 的槽函数，确保跨线程安全
        self.update_signal.connect(self._update_labels)

    def init_ui(self):
        # 1. 窗口特性配置
        # FramelessWindowHint: 无边框
        # WindowStaysOnTopHint: 永远置顶
        # WindowTransparentForInput: 鼠标点击穿透
        # Tool: 不在任务栏显示独立图标 (可选)
        self.setWindowFlags(
            Qt.FramelessWindowHint |
            Qt.WindowStaysOnTopHint |
            Qt.WindowTransparentForInput |
            Qt.Tool
        )
        
        # 允许背景透明
        self.setAttribute(Qt.WA_TranslucentBackground)
        
        # 2. 窗口尺寸与定位
        screen = QApplication.primaryScreen()
        screen_rect = screen.geometry()
        w_width = int(screen_rect.width() * 0.8) # 占比 80%
        w_height = 100                           # 高度约 100px
        
        # 居中并在屏幕下方偏上一点
        x_pos = (screen_rect.width() - w_width) // 2
        y_pos = int(screen_rect.height() * 0.80) 
        
        self.setGeometry(x_pos, y_pos, w_width, w_height)
        
        # 3. 布局与背景风格 (黑色半透明，圆角)
        # 为防止穿透失效，背景色设在最外层 Widget
        self.setStyleSheet("background-color: rgba(0, 0, 0, 160); border-radius: 12px;")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(2)
        
        # 4. 外语字幕层 (上方，稍小)
        self.en_label = QLabel("Waiting to capture system audio...", self)
        self.en_label.setAlignment(Qt.AlignCenter)
        self.en_label.setStyleSheet("color: #E0E0E0; background-color: transparent;")
        
        en_font = QFont("Arial", 14, QFont.Medium)
        self.en_label.setFont(en_font)
        
        # 添加外语文字阴影
        en_shadow = QGraphicsDropShadowEffect()
        en_shadow.setBlurRadius(4)
        en_shadow.setColor(QColor(0, 0, 0, 255))
        en_shadow.setOffset(2, 2)
        self.en_label.setGraphicsEffect(en_shadow)
        
        # 5. 中文字幕层 (下方，稍大，微软雅黑)
        self.zh_label = QLabel("正在等待捕获系统音频...", self)
        self.zh_label.setAlignment(Qt.AlignCenter)
        self.zh_label.setStyleSheet("color: #FFFFFF; background-color: transparent;")
        
        zh_font = QFont("Microsoft YaHei", 22, QFont.Bold)
        self.zh_label.setFont(zh_font)
        
        # 添加中文文字阴影
        zh_shadow = QGraphicsDropShadowEffect()
        zh_shadow.setBlurRadius(5)
        zh_shadow.setColor(QColor(0, 0, 0, 255))
        zh_shadow.setOffset(2, 2)
        self.zh_label.setGraphicsEffect(zh_shadow)

        layout.addWidget(self.en_label)
        layout.addWidget(self.zh_label)

    def update_text(self, en: str, zh: str):
        """
        暴露给外部调用的接口
        由于 Qt 的控件不具备线程安全性，后台线程拿到翻译后调用此函数时，
        只能通过发出 Signal 回到主线程执行真实渲染逻辑
        """
        self.update_signal.emit(en, zh)

    @Slot(str, str)
    def _update_labels(self, en: str, zh: str):
        self.en_label.setText(en)
        self.zh_label.setText(zh)

if __name__ == '__main__':
    # 【测试代码】
    import time
    from threading import Thread

    app = QApplication(sys.argv)
    window = SubtitleWindow()
    window.show()

    def mock_data():
        time.sleep(2)
        window.update_text("Hello, this is a real-time subtitle application.", "你好，这是一款实时字幕应用。")
        time.sleep(3)
        window.update_text("The window is borderless, purely transparent, and allows mouse passthrough.", "窗口是无边框、半透明的，且支持鼠标点透。")
        time.sleep(3)
        window.update_text("We will add audio capture and whisper tasks later.", "稍后我们将加上音频捕获和 whisper 识别的业务。")

    # 模拟后台翻译线程更新字幕
    t = Thread(target=mock_data, daemon=True)
    t.start()

    sys.exit(app.exec())
