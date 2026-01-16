import sys
sys.path.insert(0, 'src')
import time
from pathlib import Path

from voice_dialogue.tts import tts_config_registry
from voice_dialogue.tts.manager import tts_manager
from voice_dialogue.utils.logger import logger

# 选择一个模型进行测试
configs = tts_config_registry.get_all_configs()
test_config = None

# 优先选择罗翔老师的声音
for config in configs:
    if 'Luo Xiang' in config.character_name or '罗翔' in config.character_name:
        test_config = config
        break

# 如果没有找到罗翔，选择第一个完整的模型
if not test_config:
    for config in configs:
        if config.is_model_complete():
            test_config = config
            break

if not test_config:
    print('没有找到可用的TTS模型')
    exit(1)

print(f'使用模型: {test_config.character_name}')

# 创建TTS实例并测试
try:
    tts_instance = tts_manager.create_tts(test_config)
    print('正在加载模型...')
    tts_instance.setup()
    
    print('正在预热模型...')
    tts_instance.warmup()
    
    print('模型准备完毕！')
    
    # 测试文本
    test_texts = [
        '你好，这是一个TTS测试。',
        '人工智能技术正在快速发展。',
        '今天天气很好，适合出去散步。'
    ]
    
    output_dir = Path('tests/tts_test_output')
    output_dir.mkdir(exist_ok=True)
    
    for i, text in enumerate(test_texts, 1):
        print(f'\n正在生成第{i}个音频: "{text}"')
        
        start_time = time.time()
        audio_data, sample_rate = tts_instance.synthesize(text)
        generation_time = time.time() - start_time
        
        # 保存音频文件
        import soundfile as sf
        output_file = output_dir / f'test_audio_{i}_{test_config.character_name}.wav'
        sf.write(output_file, audio_data, sample_rate)
        
        print(f'   ✅ 生成完成 ({generation_time:.2f}s)')
        print(f'   📁 文件保存到: {output_file}')
        
    print(f'\n🎉 所有测试完成！音频文件保存在: {output_dir}')
    
except Exception as e:
    print(f'❌ 测试失败: {e}')
    import traceback
    traceback.print_exc()