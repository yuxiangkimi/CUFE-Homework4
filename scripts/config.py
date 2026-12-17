# -*- coding: utf-8 -*-
"""读取项目根目录 .env，不依赖第三方库。"""
import os

_ENV = {}
_env_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".env")
if os.path.exists(_env_path):
    with open(_env_path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            _ENV[k.strip()] = v.strip()


def get(key: str, default: str = "") -> str:
    return os.environ.get(key, _ENV.get(key, default))
