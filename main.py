import sys
import queue
import asyncio
import threading
from PySide6.QtWidgets import QApplication
from googletrans import Translator

# 导入第一步、第二步完成的模块
from subtitle_ui import SubtitleWindow
from audio_asr import AudioProcessor

class AsyncTranslatorWorker:
    def __init__(self, asr_queue: queue.Queue, update_callable):
        """
        专门处理网络翻译的异步消费者
        :param asr_queue: 接收 Whisper 吐出的纯英文片段
        :param update_callable: 用于更新 UI 的线程安全回调函数
        """
        self.asr_queue = asr_queue
        self.update_callable = update_callable
        self.is_running = False
        
        # 为了防阻塞，我们开辟一条独立事件循环
        self.loop = asyncio.new_event_loop()

    def start(self):
        self.is_running = True
        # 把事件循环挂到子线程上运行，以保证不仅不卡渲染，也不卡捕获！
        t = threading.Thread(target=self._run_loop, daemon=True)
        t.start()

    def _run_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._process_queue())

    async def _process_queue(self):
        print("[System] 异步翻译工作流已就绪...")
        while self.is_running:
            try:
                # 轮询获取从音频抓取识别出来的英文字幕
                # get_nowait 配合 sleep 防止 CPU 空转过高
                text = self.asr_queue.get_nowait()
                if text:
                    # 拿到文本后立刻分发一个并发任务去翻译，主循环继续监听！
                    # 这样即便是连珠炮般快速出字，翻译请求也会全速并发发出
                    asyncio.create_task(self._do_translate(text))
            except queue.Empty:
                await asyncio.sleep(0.05)
            except Exception as e:
                print(f"[Translator Exception] 接收队列错误: {e}")
                await asyncio.sleep(0.1)

    async def _do_translate(self, text: str):
        try:
            # googletrans==4.0.0-rc1 是基于 httpx 的纯异步库
            # 直接通过 await 进行高并发非阻塞请求，无需扔进线程池
            tr = Translator()
            res = await tr.translate(text, dest='zh-cn')
            zh_text = res.text
            print(f"[Network] 网络翻译结果返回: {zh_text}")
            
            # 使用 SubtitleWindow 提供的 update_text 接口
            # 会自动触发 QT 核心机制中的 Signal 并转到主线程刷新界面
            self.update_callable(text, zh_text)
            
        except Exception as e:
            print(f"[Network Error] 异步翻译过程遭遇阻塞/断网: {e}")
            self.update_callable(text, "< 网络翻译请求失败/可能被封禁 >")

    def stop(self):
        self.is_running = False
        if self.loop.is_running():
            self.loop.stop()

def main():
    # 1. 初始化图形应用
    app = QApplication(sys.argv)
    
    # 2. 创建核心通讯管道
    asr_queue = queue.Queue()
    
    # 3. 实例化 UI 
    window = SubtitleWindow()
    window.show()
    
    # 4. 启动音频处理大核心 (Silero-VAD + FasterWhisper)
    audio_processor = AudioProcessor(result_queue=asr_queue)
    audio_thread = threading.Thread(target=audio_processor.run, daemon=True)
    audio_thread.start()
    
    # 5. 启动异步并发请求机器翻译工作流
    translator_worker = AsyncTranslatorWorker(
        asr_queue=asr_queue, 
        update_callable=window.update_text
    )
    translator_worker.start()
    
    # ================= 启动欢迎提示 =================
    print("\n" + "="*50)
    print("🚀 实时翻译字幕条引擎已全速启动！")
    print("🔊 正在捕获电脑发出的系统声音 (WASAPI Loopback)。")
    print("✨ 已对 GTX 1050Ti 做好基于 INT8 的显存防护！")
    print("💡 试试在浏览器播放一段清晰的英文视频...")
    print("="*50 + "\n")
    
    # 6. 进入阻塞的 GUI 循环
    exit_code = app.exec()
    
    # 7. 回收销毁线程
    audio_processor.stop()
    translator_worker.stop()
    sys.exit(exit_code)

if __name__ == '__main__':
    main()
