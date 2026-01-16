import sys
sys.path.insert(0, 'src')
import time
from pathlib import Path

from voice_dialogue.tts import tts_config_registry
from voice_dialogue.tts.manager import tts_manager
from voice_dialogue.utils.logger import logger

# 获取所有可用的模型
configs = tts_config_registry.get_all_configs()
available_configs = [config for config in configs if config.is_model_complete()]

print(f'找到 {len(available_configs)} 个可用的语音模型：')
for i, config in enumerate(available_configs, 1):
    print(f'{i}. {config.character_name} ({config.tts_type.value})')

# 选择要测试的模型（可以修改这个列表）
test_models = ['Yang Mi', 'Zhou Jielun', 'Ma Yun', 'Doubao', 'Shen Yi']
test_text = "你好，我是人工智能语音助手，很高兴为您服务。"

output_dir = Path('tests/tts_test_output')
output_dir.mkdir(exist_ok=True)

print(f'\n🎤 测试文本: "{test_text}"')
print('=' * 60)

for model_name in test_models:
    # 找到对应的配置
    config = None
    for cfg in available_configs:
        if model_name in cfg.character_name:
            config = cfg
            break
    
    if not config:
        print(f'❌ 未找到模型: {model_name}')
        continue
    
    print(f'\n🎭 正在测试: {config.character_name}')
    
    try:
        # 创建TTS实例
        tts_instance = tts_manager.create_tts(config)
        print('   正在加载模型...')
        tts_instance.setup()
        
        print('   正在预热模型...')
        tts_instance.warmup()
        
        print('   开始生成音频...')
        start_time = time.time()
        audio_data, sample_rate = tts_instance.synthesize(test_text)
        generation_time = time.time() - start_time
        
        # 保存音频文件
        import soundfile as sf
        # 清理文件名中的特殊字符
        safe_name = config.character_name.replace(' ', '_').replace('/', '_')
        output_file = output_dir / f'{safe_name}_test.wav'
        sf.write(output_file, audio_data, sample_rate)
        
        print(f'   ✅ 生成完成 ({generation_time:.2f}s)')
        print(f'   📁 文件: {output_file}')
        
    except Exception as e:
        print(f'   ❌ 测试失败: {e}')
        continue

print(f'\n🎉 测试完成！所有音频文件保存在: {output_dir}')
print('\n可以播放这些音频文件来对比不同语音模型的效果！')