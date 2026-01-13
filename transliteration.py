#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
多语言音译模块（优化版）
使用混合方案为不同语言提供最佳的音译质量：
- 日语: pykakasi
- 希伯来语和印度语系: Aksharamukha
- 其他语言: Unidecode (通用降级方案)
"""

# ============================================================================
# 日语音译支持 (pykakasi)
# ============================================================================
try:
    from pykakasi import kakasi
    PYKAKASI_AVAILABLE = True
    _kakasi_instance = None
    
    def get_kakasi():
        """获取单例 kakasi 实例"""
        global _kakasi_instance
        if _kakasi_instance is None:
            _kakasi_instance = kakasi()
        return _kakasi_instance
except ImportError:
    PYKAKASI_AVAILABLE = False
    print("⚠️  pykakasi 未安装，日语音译功能将不可用")


# ============================================================================
# 希伯来语和印度语系音译支持 (Aksharamukha)
# ============================================================================
try:
    from aksharamukha import transliterate as aksharamukha_transliterate
    AKSHARAMUKHA_AVAILABLE = True
except ImportError:
    AKSHARAMUKHA_AVAILABLE = False
    print("⚠️  Aksharamukha 未安装，希伯来语和印度语系音译功能将不可用")


# ============================================================================
# 通用音译支持 (Unidecode)
# ============================================================================
try:
    from unidecode import unidecode
    UNIDECODE_AVAILABLE = True
except ImportError:
    UNIDECODE_AVAILABLE = False
    print("⚠️  unidecode 未安装，通用音译功能将不可用")


# ============================================================================
# 语言分类定义
# ============================================================================

# 希伯来语
HEBREW_LANGUAGES = ['he', 'heb', 'hebrew']

# 印度语系（使用天城文、婆罗米系文字等）
INDIC_LANGUAGES = [
    'hi',  # 印地语
    'sa',  # 梵文
    'bn',  # 孟加拉语
    'ta',  # 泰米尔语
    'te',  # 泰卢固语
    'kn',  # 卡纳达语
    'ml',  # 马拉雅拉姆语
    'gu',  # 古吉拉特语
    'pa',  # 旁遮普语
    'mr',  # 马拉地语
    'or',  # 奥里亚语
    'as',  # 阿萨姆语
    'ur',  # 乌尔都语
    'ne',  # 尼泊尔语
    'si',  # 僧伽罗语
]

# Aksharamukha 支持的语言（希伯来语 + 印度语系）
AKSHARAMUKHA_LANGUAGES = HEBREW_LANGUAGES + INDIC_LANGUAGES

# Aksharamukha 文字系统映射
SCRIPT_MAPPING = {
    # 希伯来语
    'he': 'Hebrew',
    'heb': 'Hebrew',
    'hebrew': 'Hebrew',
    
    # 印度语系
    'hi': 'Devanagari',  # 印地语（天城文）
    'sa': 'Devanagari',  # 梵文（天城文）
    'bn': 'Bengali',     # 孟加拉语
    'ta': 'Tamil',       # 泰米尔语
    'te': 'Telugu',      # 泰卢固语
    'kn': 'Kannada',     # 卡纳达语
    'ml': 'Malayalam',   # 马拉雅拉姆语
    'gu': 'Gujarati',    # 古吉拉特语
    'pa': 'Gurmukhi',    # 旁遮普语（古尔穆基文）
    'mr': 'Devanagari',  # 马拉地语（天城文）
    'or': 'Oriya',       # 奥里亚语
    'as': 'Bengali',     # 阿萨姆语（孟加拉文）
    'ur': 'Devanagari',  # 乌尔都语（也可用天城文表示）
    'ne': 'Devanagari',  # 尼泊尔语（天城文）
    'si': 'Sinhala',     # 僧伽罗语
}


# ============================================================================
# 核心音译函数
# ============================================================================

def transliterate_text(text: str, language: str) -> str:
    """
    根据语言将文本转换为罗马字母
    
    使用策略：
    1. 日语 → pykakasi (最高质量的日语罗马音)
    2. 希伯来语/印度语系 → Aksharamukha (专业的语音转写)
    3. 其他语言 → Unidecode (通用降级方案)
    
    参数:
        text: 原文本
        language: Whisper 识别的语言代码（如 'ja', 'he', 'hi', 'en' 等）
    
    返回:
        罗马音文本，如果无法音译则返回空字符串
    """
    if not text:
        return ""
    
    # 标准化语言代码（转小写）
    lang = language.lower() if language else ""
    
    # ========================================================================
    # 策略1: 日语 → pykakasi
    # ========================================================================
    if lang in ['ja', 'jp', 'japanese'] and PYKAKASI_AVAILABLE:
        try:
            kks = get_kakasi()
            result = kks.convert(text)
            romaji = ' '.join([item['hepburn'] for item in result])
            return romaji
        except Exception as e:
            # 日语失败，降级到 unidecode
            pass
    
    # ========================================================================
    # 策略2: 希伯来语和印度语系 → Aksharamukha
    # ========================================================================
    if lang in AKSHARAMUKHA_LANGUAGES and AKSHARAMUKHA_AVAILABLE:
        try:
            # 获取源文字系统
            source_script = SCRIPT_MAPPING.get(lang)
            
            if source_script:
                # 使用 RomanColloquial 方案（最易读）
                result = aksharamukha_transliterate.process(
                    source_script, 
                    'RomanColloquial', 
                    text
                )
                
                # 检查是否成功音译（结果不为空且与原文不同）
                if result and result != text:
                    return result
        except Exception as e:
            # Aksharamukha 失败，降级到 unidecode
            pass
    
    # ========================================================================
    # 策略3: 其他语言 → Unidecode (通用降级方案)
    # ========================================================================
    if UNIDECODE_AVAILABLE and any(ord(c) > 127 for c in text):
        try:
            result = unidecode(text)
            # 检查是否成功音译（结果不为空且与原文不同）
            if result and result != text:
                return result
        except Exception as e:
            # 静默失败
            pass
    
    # 如果所有方法都失败，或者是纯拉丁字符，返回空字符串
    return ""


def is_transliteration_available(language: str = None) -> bool:
    """
    检查指定语言的音译功能是否可用
    
    参数:
        language: 语言代码（可选）
    
    返回:
        True 表示音译功能可用
    """
    if not language:
        # 没有指定语言，检查是否有任何音译库可用
        return PYKAKASI_AVAILABLE or AKSHARAMUKHA_AVAILABLE or UNIDECODE_AVAILABLE
    
    lang = language.lower()
    
    # 日语
    if lang in ['ja', 'jp', 'japanese']:
        return PYKAKASI_AVAILABLE
    
    # 希伯来语和印度语系
    if lang in AKSHARAMUKHA_LANGUAGES:
        return AKSHARAMUKHA_AVAILABLE
    
    # 其他语言使用 unidecode
    return UNIDECODE_AVAILABLE


def get_transliteration_method(language: str) -> str:
    """
    获取指定语言使用的音译方法
    
    参数:
        language: 语言代码
    
    返回:
        使用的音译方法名称
    """
    if not language:
        return "unknown"
    
    lang = language.lower()
    
    if lang in ['ja', 'jp', 'japanese']:
        return "pykakasi" if PYKAKASI_AVAILABLE else "unidecode"
    
    if lang in AKSHARAMUKHA_LANGUAGES:
        return "aksharamukha" if AKSHARAMUKHA_AVAILABLE else "unidecode"
    
    return "unidecode" if UNIDECODE_AVAILABLE else "none"
