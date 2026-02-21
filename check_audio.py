import soundcard as sc
import numpy as np

print("--- 扬声器 (Loopback) 设备列表 ---")
try:
    speakers = sc.all_speakers()
    for i, sp in enumerate(speakers):
        print(f"[{i}] {sp.name}")
        
    default_sp = sc.default_speaker()
    print(f"\n默认扬声器 (将被捕获): {default_sp.name}")
    
    # 尝试录制 1 秒钟并打印最大音量，用来判断是否抓到了声音
    print("\n尝试从默认扬声器录制 2 秒钟 (请确保电脑正在播放声音)...")
    with default_sp.recorder(samplerate=16000) as mic:
        data = mic.record(numframes=16000 * 2)
        print(f"成功录制! 数据形状: {data.shape}")
        
        # 计算音量峰值
        max_vol = np.max(np.abs(data))
        print(f"2秒内捕获到的最大音量数值 (如果在播放声音且捕获成功，不应接近 0.000): {max_vol:.5f}")
        
        if max_vol < 0.001:
            print("⚠️ 警告：最大音量极低，可能抓取到了全静音。请确认扬声器设置或更换抓取设备。")
        else:
            print("✅ 成功抓取到有效音频波形！")

except Exception as e:
    print(f"❌ 运行报错: {e}")
