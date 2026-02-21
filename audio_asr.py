import queue
import time
import numpy as np
import pyaudiowpatch as pyaudio
import torch
from faster_whisper import WhisperModel

class AudioProcessor:
    def __init__(self, result_queue: queue.Queue):
        """
        初始化音频捕获与 VAD+ASR 模型
        result_queue: 识别出来的纯英文字符串将压入此队列，供主程序的翻译线程消费
        """
        self.result_queue = result_queue
        self.is_running = False
        
        # Whisper 和 Silero-VAD 均最佳匹配 16000Hz 采样率
        self.sample_rate = 16000

        # ========== 1. 初始化 Faster-Whisper 模型 ==========
        print("[System] 正在加载 Faster-Whisper 模型 (tiny) ...")
        # 核心显存与速度优化：把 base 降级为速度快了几倍的 tiny 模型。
        # 对于仅仅是日常沟通和视频翻译，tiny 模型能在1050Ti上达到微秒级的推理甚至超越原速
        self.asr_model = WhisperModel("tiny", device="cuda", compute_type="int8")
        print("[System] Faster-Whisper 初始化完成！")

        # ========== 2. 初始化 Silero VAD 模型 ==========
        print("[System] 正在加载 Silero VAD 人声检测模型...")
        # 从 PyTorch Hub 自动拉取或加载本地缓存版本
        self.vad_model, utils = torch.hub.load(
            repo_or_dir='snakers4/silero-vad',
            model='silero_vad',
            force_reload=False,
            onnx=False
        )
        self.get_speech_timestamps = utils[0]
        print("[System] Silero VAD 初始化完成！")

    def run(self):
        """核心音频流抓取与处理循环"""
        self.is_running = True
        
        # 环形/滑动数据缓存区 (存储单声道 float32 pcm 格式数据)
        audio_buffer = np.array([], dtype=np.float32)

        # 初始化 PyAudio WASAPI 实例
        p = pyaudio.PyAudio()

        try:
            # 寻找默认扬声器的 Loopback 设备
            wasapi_info = p.get_host_api_info_by_type(pyaudio.paWASAPI)
            default_speakers = p.get_device_info_by_index(wasapi_info["defaultOutputDevice"])
            
            if not default_speakers["isLoopbackDevice"]:
                for loopback in p.get_loopback_device_info_generator():
                    if default_speakers["name"] in loopback["name"]:
                        default_speakers = loopback
                        break
            
            print(f"[Audio] 成功锁定系统默认流媒体通道: {default_speakers['name']}")
        except Exception as e:
            print(f"[Error] 无法获取可用 Loopback 设备, 错误: {e}")
            return

        # 获取设备的原始参数
        device_channels = default_speakers["maxInputChannels"]
        device_rate = int(default_speakers["defaultSampleRate"])
        
        # 用于承接 PyAudio 异步回调丢过来的原始二进制切片
        raw_audio_queue = queue.Queue()

        # 定义音频流回调函数（非阻塞抓取，极大降低延迟）
        def audio_callback(in_data, frame_count, time_info, status):
            if in_data:
                # 把字节流转为 numpy (-1.0 到 1.0)
                audio_data = np.frombuffer(in_data, dtype=np.float32)
                
                # 如果是双声道，取平均值变成单声道
                if device_channels > 1:
                    audio_data = np.reshape(audio_data, (-1, device_channels))
                    audio_data = audio_data.mean(axis=1)

                raw_audio_queue.put(audio_data)
            return (in_data, pyaudio.paContinue)

        # 打开数据流 (使用底层的 WASAPI)
        stream = p.open(format=pyaudio.paFloat32,
                        channels=device_channels,
                        rate=device_rate,
                        frames_per_buffer=int(device_rate * 0.1), # 每0.1秒唤醒一次
                        input=True,
                        input_device_index=default_speakers["index"],
                        stream_callback=audio_callback)

        stream.start_stream()

        try:
            while self.is_running:
                try:
                    # 等待音频新切片
                    raw_chunk = raw_audio_queue.get(timeout=0.5)
                    
                    # =============== 重采样策略 ===============
                    # 声卡出来的大多是 44100Hz 或 48000Hz，Whisper 只需要 16000Hz
                    if device_rate != self.sample_rate:
                        num_samples = int(len(raw_chunk) * self.sample_rate / device_rate)
                        chunk = np.interp(
                            np.linspace(0.0, 1.0, num_samples, endpoint=False),
                            np.linspace(0.0, 1.0, len(raw_chunk), endpoint=False),
                            raw_chunk
                        ).astype(np.float32)
                    else:
                        chunk = raw_chunk
                        
                    # 将新捕获的音频拼接到滑动窗口缓冲区
                    audio_buffer = np.concatenate((audio_buffer, chunk))

                    # 策略：极端压缩积累池
                    # 以前是凑够0.5秒才给VAD，现在只要凑够 0.3 秒，就开始算计送交识别！！
                    if len(audio_buffer) < self.sample_rate * 0.3:
                        continue
                        
                    # 硬件除噪：检查是否有实质性声音波形（排除完全死寂的0数据）
                    if np.max(np.abs(audio_buffer)) < 0.001:
                        # 超过0.6秒是全死寂的，清空防内存堆积
                        if len(audio_buffer) > self.sample_rate * 0.6:
                            audio_buffer = np.array([], dtype=np.float32)
                        continue

                    # 转换为 Tensor 供 Silero 预测
                    tensor_audio = torch.from_numpy(audio_buffer)
                    timestamps = self.get_speech_timestamps(
                        tensor_audio, self.vad_model,
                        sampling_rate=self.sample_rate, 
                        threshold=0.3, # 较低的阈值能更快抓到呼吸微弱起伏
                        min_speech_duration_ms=200 # 极端压缩，哪怕只说了个嗯，也立刻处理
                    )

                    buffer_duration = len(audio_buffer) / self.sample_rate
                    
                    if len(timestamps) > 0:
                        last_end = timestamps[-1]['end']
                        last_end_sec = last_end / self.sample_rate
                        
                        # =============== 极速上屏切片策略 ===============
                        
                        # 断片策略 1：只要探测到音频末尾有 0.15 秒左右的静息(换气)，立刻丢给 GPU
                        if buffer_duration - last_end_sec >= 0.15:
                            speech_data = audio_buffer[:last_end]
                            self._do_transcribe(speech_data)
                            audio_buffer = audio_buffer[last_end:]
                            
                        # 断片策略 2：哪怕他不换气一直哇啦哇啦说，只要满 1.5 秒，强制切断生成字幕！
                        # 这样视觉上就是每隔 1秒多 就必然会跳一行字，绝不会等长句。
                        elif buffer_duration >= 1.5:
                            speech_data = audio_buffer[:last_end]
                            self._do_transcribe(speech_data)
                            audio_buffer = audio_buffer[last_end:]
                    else:
                        # 如果持续 0.6 秒以上都是有效判定外的声音(杂音)，则清空缓冲区
                        if buffer_duration > 0.6:
                            audio_buffer = np.array([], dtype=np.float32)
                            
                except queue.Empty:
                    pass
        finally:
            stream.stop_stream()
            stream.close()
            p.terminate()

    def _do_transcribe(self, audio_data: np.ndarray):
        """调用 Whisper 进行单次极速转录"""
        if len(audio_data) < self.sample_rate * 0.3:
            return
            
        # 极速推理
        # 移除 language="en" 强行绑定，让模型进行默认的自动语种检测 (Auto-Detection)。
        # task="translate" 会让 Whisper 激活其内部强大的零样本英译功能，
        # 将侦测到的法语、德语、韩语等任何语言，不经过原文直接输出为英语句子！
        segments, info = self.asr_model.transcribe(
            audio_data, 
            beam_size=1, 
            task="translate",
            condition_on_previous_text=False 
        )
        
        text = "".join([s.text for s in segments]).strip()
        if text:
            # 此时 text 已经被内部转换成了纯英文。
            # 我们直接丢给后端的 googletrans，将英语翻译成最终的简体中文。
            self.result_queue.put(text)
            print(f"[ASR_TO_EN({info.language.upper()})] {text}")

    def stop(self):
        """停止循环"""
        self.is_running = False

if __name__ == '__main__':
    # 【测试抓取逻辑】
    test_queue = queue.Queue()
    processor = AudioProcessor(test_queue)
    
    import threading
    t = threading.Thread(target=processor.run, daemon=True)
    t.start()
    
    print("开始监听系统声音... (随便播放一个视频)")
    try:
        while True:
            result = test_queue.get()
            print(f"✅ 截获: {result}")
    except KeyboardInterrupt:
        processor.stop()
        print("已停止。")
