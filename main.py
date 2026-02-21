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
        self.asr_queue = asr_queue
        self.update_callable = update_callable
        self.is_running = False
        self.loop = asyncio.new_event_loop()
        
        # 核心优化：复用同一个 Translator 实例（内含 httpx Client）。
        # 这样底层的 TCP/TLS 连接池会被保持，后续的每次翻译都不用再经历几百毫秒的三次握手！
        self.translator = Translator()

    def start(self):
        self.is_running = True
        t = threading.Thread(target=self._run_loop, daemon=True)
        t.start()

    def _run_loop(self):
        asyncio.set_event_loop(self.loop)
        self.loop.run_until_complete(self._process_queue())

    async def _process_queue(self):
        print("[System] 极速异步翻译工作流已就绪 (包含长连接维持)...")
        while self.is_running:
            try:
                text = self.asr_queue.get_nowait()
                if text:
                    asyncio.create_task(self._do_translate(text))
            except queue.Empty:
                # 极端榨取：从原本的 50ms 压低到 10ms 的极速轮询！
                # 只要 ASR 吐字，网络线程的毫秒级雷达就立刻抓住发射。
                await asyncio.sleep(0.01)
            except Exception as e:
                print(f"[Translator Exception] 接收队列错误: {e}")
                await asyncio.sleep(0.01)

    async def _do_translate(self, text: str):
        try:
            # 直接使用长效保持的 translator 连接复用池
            res = await self.translator.translate(text, dest='zh-cn')
            zh_text = res.text
            print(f"[Network] 网络翻译极速返回: {zh_text}")
            
            self.update_callable(text, zh_text)
            
        except Exception as e:
            print(f"[Network Error] 异步翻译请求阻塞或被封禁: {e}")
            self.update_callable(text, "< 翻译失败：检查网络或API >")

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
